from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agents.deepseek import DeepSeekOrchestrator
from app.db.models import (
    AgentRun,
    ApiUsage,
    AssetKind,
    JobStatus,
    MusicPlan,
    Project,
    ProjectStatus,
    ProviderName,
    RenderVersion,
    VocalTuneJob,
)
from app.schemas import WorkflowRequest
from app.services.audio import build_mix_manifest
from app.services.midi import build_pitch_envelope, parse_midi_notes
from app.services.providers.aimi import AimiSyncClient
from app.services.providers.elevenlabs import ElevenLabsMusicClient
from app.services.providers.mureka import MurekaClient
from app.services.providers.mubert import MubertClient
from app.services.providers.stability import StabilityAudioClient
from app.services.timeline import create_timeline_plan


class WorkflowOrchestrator:
    def __init__(self, db: Session) -> None:
        self.db = db

    async def run(self, project: Project, request: WorkflowRequest) -> dict[str, Any]:
        project.status = ProjectStatus.processing
        if request.brief:
            project.brief = request.brief

        cues_payload = [cue.model_dump() for cue in request.cue_points] or [
            {
                "timestamp_ms": cue.timestamp_ms,
                "label": cue.label,
                "weight": cue.weight,
            }
            for cue in project.cue_points
        ]
        total_duration_ms = self._target_duration_ms(project, cues_payload)
        asset_summary = [
            {
                "id": asset.id,
                "kind": asset.kind.value,
                "duration_seconds": asset.duration_seconds,
                "metadata": asset.metadata_json,
            }
            for asset in project.assets
        ]

        deepseek = DeepSeekOrchestrator()
        route_summary = {
            "project_id": project.id,
            "brief": request.brief or project.brief,
            "target_duration_sec": project.target_duration_sec,
            "music_prompt": request.music_prompt,
            "correction_style": request.correction_style,
            "preferred_music_provider": request.preferred_music_provider,
            "force_instrumental": request.force_instrumental,
            "cue_points": cues_payload,
            "asset_summary": asset_summary,
        }
        orchestration = await deepseek.route(route_summary)
        agent_run = AgentRun(
            project_id=project.id,
            agent_name="router",
            model=deepseek.settings.deepseek_router_model,
            input_summary_json=route_summary,
            output_json=orchestration,
            status=JobStatus.completed if deepseek.configured else JobStatus.mock,
        )
        self.db.add(agent_run)

        timeline = create_timeline_plan(cues_payload, total_duration_ms)
        music_provider_result = await self._create_music_provider_payload(
            request.preferred_music_provider,
            request.music_prompt or project.brief or "commercial-safe rhythmic short video music",
            total_duration_ms,
            timeline,
        )
        music_plan = MusicPlan(
            project_id=project.id,
            provider_preference=request.preferred_music_provider,
            prompt=request.music_prompt or project.brief,
            tempo_bpm=timeline["tempo_bpm"],
            key="C minor",
            structure_json=timeline,
            provider_payload_json=music_provider_result.payload,
            status=JobStatus.mock if music_provider_result.status == "mock" else JobStatus.queued,
        )
        self.db.add(music_plan)
        self.db.add(
            ApiUsage(
                project_id=project.id,
                provider=ProviderName(music_provider_result.provider),
                endpoint=music_provider_result.endpoint,
                request_units=music_provider_result.cost_units,
                estimated_cost_usd=music_provider_result.estimated_cost_usd,
                status=JobStatus.mock if music_provider_result.status == "mock" else JobStatus.queued,
            )
        )

        vocal_job = self._create_vocal_tune_job(project, request)
        if vocal_job:
            self.db.add(vocal_job)

        self.db.flush()
        render = RenderVersion(
            project_id=project.id,
            notes_json=build_mix_manifest(
                music_plan_id=music_plan.id,
                vocal_tune_job_id=vocal_job.id if vocal_job else None,
            ),
            status=JobStatus.queued,
        )
        self.db.add(render)
        project.status = ProjectStatus.ready
        self.db.commit()
        self.db.refresh(agent_run)
        self.db.refresh(music_plan)
        if vocal_job:
            self.db.refresh(vocal_job)
        self.db.refresh(render)

        return {
            "project_id": project.id,
            "agent_run_id": agent_run.id,
            "music_plan_id": music_plan.id,
            "vocal_tune_job_id": vocal_job.id if vocal_job else None,
            "render_version_id": render.id,
            "status": render.status,
            "orchestration": orchestration,
        }

    def _target_duration_ms(self, project: Project, cues: list[dict[str, Any]]) -> int:
        if project.target_duration_sec:
            return round(project.target_duration_sec * 1000)
        if cues:
            return max(cue["timestamp_ms"] for cue in cues) + 3_000
        video_assets = [asset for asset in project.assets if asset.kind == AssetKind.video]
        for asset in video_assets:
            if asset.duration_seconds:
                return round(asset.duration_seconds * 1000)
        return 30_000

    async def _create_music_provider_payload(
        self,
        provider: str,
        prompt: str,
        duration_ms: int,
        timeline: dict[str, Any],
    ):
        if provider == "aimi":
            return await AimiSyncClient().generate_plan("mock-task", timeline)
        if provider == "mureka":
            return await MurekaClient().create_instrumental(
                prompt,
                max(15, round(duration_ms / 1000)),
                timeline,
            )
        if provider == "mubert":
            return await MubertClient().create_track(max(15, round(duration_ms / 1000)))
        if provider == "stability":
            return await StabilityAudioClient().generation_manifest(prompt, round(duration_ms / 1000))
        return await ElevenLabsMusicClient().create_composition_plan(prompt, duration_ms)

    def _create_vocal_tune_job(
        self,
        project: Project,
        request: WorkflowRequest,
    ) -> VocalTuneJob | None:
        vocal_asset = self._find_asset(project, request.vocal_asset_id, AssetKind.vocal)
        midi_asset = self._find_asset(project, request.midi_asset_id, AssetKind.midi)
        if not vocal_asset or not midi_asset:
            return None

        midi_notes = parse_midi_notes(midi_asset.storage_path)
        envelope = build_pitch_envelope(midi_notes, request.correction_style)
        return VocalTuneJob(
            project_id=project.id,
            vocal_asset_id=vocal_asset.id,
            midi_asset_id=midi_asset.id,
            correction_style=request.correction_style,
            pitch_envelope_json=envelope,
            provider_payload_json={
                "engine": "superpowered_or_zplane_internal_service",
                "render_status": "not_rendered_until_sdk_is_configured",
            },
            status=JobStatus.queued,
        )

    def _find_asset(self, project: Project, asset_id: str | None, kind: AssetKind):
        if asset_id:
            return next((asset for asset in project.assets if asset.id == asset_id and asset.kind == kind), None)
        return next((asset for asset in project.assets if asset.kind == kind), None)
