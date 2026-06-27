from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.storage import save_upload
from app.db.models import Asset, AssetKind, CuePoint, JobStatus, Project
from app.db.session import get_db
from app.schemas import (
    AssetOut,
    CuePointIn,
    CuePointOut,
    JobsOut,
    ProjectCreate,
    ProjectOut,
    TimelineOut,
    WorkflowRequest,
    WorkflowResponse,
)
from app.services.audio import ffprobe_duration_seconds
from app.services.beat_sync import render_synced_music
from app.services.orchestrator import WorkflowOrchestrator
from app.services.providers.mureka import (
    MurekaClient,
    extract_mureka_audio_urls,
    extract_mureka_task_id,
    normalize_mureka_task_status,
)
from app.services.timeline import create_timeline_plan


router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    project = Project(
        title=payload.title,
        brief=payload.brief,
        target_duration_sec=payload.target_duration_sec,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[Project]:
    return db.query(Project).order_by(Project.created_at.desc()).limit(50).all()


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)) -> Project:
    return _get_project(db, project_id)


@router.post("/{project_id}/cue-points", response_model=list[CuePointOut])
def replace_cue_points(
    project_id: str,
    payload: list[CuePointIn],
    db: Session = Depends(get_db),
) -> list[CuePoint]:
    project = _get_project(db, project_id)
    project.cue_points.clear()
    db.flush()
    for item in payload:
        db.add(
            CuePoint(
                project_id=project.id,
                timestamp_ms=item.timestamp_ms,
                label=item.label,
                weight=item.weight,
            )
        )
    db.commit()
    db.refresh(project)
    return project.cue_points


@router.get("/{project_id}/cue-points", response_model=list[CuePointOut])
def list_cue_points(project_id: str, db: Session = Depends(get_db)) -> list[CuePoint]:
    project = _get_project(db, project_id)
    return project.cue_points


@router.post("/{project_id}/assets", response_model=AssetOut)
def upload_asset(
    project_id: str,
    kind: AssetKind = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Asset:
    project = _get_project(db, project_id)
    path = save_upload(project.id, file, kind.value)
    duration = ffprobe_duration_seconds(path) if kind in {AssetKind.video, AssetKind.vocal} else None
    asset = Asset(
        project_id=project.id,
        kind=kind,
        filename=file.filename or path.name,
        content_type=file.content_type,
        storage_path=str(path),
        duration_seconds=duration,
        metadata_json={"original_filename": file.filename, "detected_duration": duration},
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/{project_id}/assets", response_model=list[AssetOut])
def list_assets(project_id: str, db: Session = Depends(get_db)) -> list[Asset]:
    project = _get_project(db, project_id)
    return project.assets


@router.get("/{project_id}/timeline", response_model=TimelineOut)
def get_timeline(project_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = _get_project(db, project_id)
    cue_payload = [
        {"timestamp_ms": cue.timestamp_ms, "label": cue.label, "weight": cue.weight}
        for cue in project.cue_points
    ]
    total_duration_ms = _project_duration_ms(project, cue_payload)
    return create_timeline_plan(cue_payload, total_duration_ms)


@router.post("/{project_id}/workflow", response_model=WorkflowResponse)
async def run_workflow(
    project_id: str,
    payload: WorkflowRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = _get_project(db, project_id)
    result = await WorkflowOrchestrator(db).run(project, payload)
    return result


@router.post("/{project_id}/music-plans/{music_plan_id}/refresh")
async def refresh_music_plan(
    project_id: str,
    music_plan_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = _get_project(db, project_id)
    music_plan = next((plan for plan in project.music_plans if plan.id == music_plan_id), None)
    if not music_plan:
        raise HTTPException(status_code=404, detail="Music plan not found")

    if music_plan.provider_preference != "mureka":
        return _serialize_job(music_plan)

    task_id = extract_mureka_task_id(music_plan.provider_payload_json or {})
    if not task_id:
        raise HTTPException(status_code=400, detail="Mureka task id is missing from this music plan")

    provider_result = await MurekaClient().query_instrumental(task_id)
    query_payload = provider_result.payload
    audio_outputs = extract_mureka_audio_urls(query_payload)
    merged_payload = {
        **(music_plan.provider_payload_json or {}),
        "last_query": query_payload,
        "audio_outputs": audio_outputs,
    }
    music_plan.provider_payload_json = merged_payload
    music_plan.status = JobStatus(normalize_mureka_task_status(query_payload))

    if music_plan.status == JobStatus.completed and audio_outputs:
        _ensure_generated_music_asset(db, project, music_plan.id, task_id, audio_outputs[0])
        synced = await render_synced_music(
            project.id,
            music_plan.id,
            task_id,
            audio_outputs[0]["url"],
            music_plan.structure_json or {},
        )
        _ensure_synced_music_asset(db, project, music_plan.id, task_id, synced)

    db.commit()
    db.refresh(music_plan)
    return _serialize_job(music_plan)


@router.get("/{project_id}/jobs", response_model=JobsOut)
def get_jobs(project_id: str, db: Session = Depends(get_db)) -> dict[str, list[dict[str, Any]]]:
    project = _get_project(db, project_id)
    return {
        "music_plans": [_serialize_job(plan) for plan in project.music_plans],
        "vocal_tune_jobs": [_serialize_job(job) for job in project.vocal_tune_jobs],
        "render_versions": [_serialize_job(render) for render in project.render_versions],
        "agent_runs": [_serialize_job(run) for run in project.agent_runs],
    }


@router.get("/{project_id}/assets/{asset_id}/download")
def download_asset(project_id: str, asset_id: str, db: Session = Depends(get_db)):
    project = _get_project(db, project_id)
    asset = next((item for item in project.assets if item.id == asset_id), None)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    if asset.storage_path.startswith(("http://", "https://")):
        return RedirectResponse(asset.storage_path)

    path = Path(asset.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Asset file is missing")
    return FileResponse(path, filename=asset.filename, media_type=asset.content_type)


@router.get("/{project_id}/api-usage")
def get_api_usage(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    project = _get_project(db, project_id)
    return [
        {
            "id": usage.id,
            "provider": usage.provider.value,
            "endpoint": usage.endpoint,
            "request_units": usage.request_units,
            "estimated_cost_usd": usage.estimated_cost_usd,
            "status": usage.status.value,
            "created_at": usage.created_at,
        }
        for usage in project.api_usage
    ]


def _get_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _project_duration_ms(project: Project, cue_payload: list[dict[str, Any]]) -> int:
    if project.target_duration_sec:
        return round(project.target_duration_sec * 1000)
    video = next((asset for asset in project.assets if asset.kind == AssetKind.video), None)
    if video and video.duration_seconds:
        return round(video.duration_seconds * 1000)
    if cue_payload:
        return max(cue["timestamp_ms"] for cue in cue_payload) + 3_000
    return 30_000


def _serialize_job(job: Any) -> dict[str, Any]:
    payload = {
        "id": job.id,
        "status": job.status.value if isinstance(job.status, JobStatus) else str(job.status),
        "created_at": job.created_at,
    }
    for attr in (
        "provider_preference",
        "prompt",
        "tempo_bpm",
        "structure_json",
        "provider_payload_json",
        "pitch_envelope_json",
        "notes_json",
        "agent_name",
        "model",
        "output_json",
    ):
        if hasattr(job, attr):
            payload[attr] = getattr(job, attr)
    return payload


def _ensure_generated_music_asset(
    db: Session,
    project: Project,
    music_plan_id: str,
    task_id: str,
    output: dict[str, str],
) -> None:
    url = output.get("url")
    if not url:
        return

    existing = next(
        (
            asset
            for asset in project.assets
            if asset.kind == AssetKind.generated_music
            and (asset.metadata_json or {}).get("music_plan_id") == music_plan_id
        ),
        None,
    )
    if existing:
        return

    audio_format = output.get("format") or "mp3"
    db.add(
        Asset(
            project_id=project.id,
            kind=AssetKind.generated_music,
            filename=f"mureka_{task_id}.{audio_format}",
            content_type=f"audio/{audio_format}",
            storage_path=url,
            duration_seconds=None,
            metadata_json={
                "provider": "mureka",
                "provider_task_id": task_id,
                "music_plan_id": music_plan_id,
                "source_url": url,
            },
        )
    )


def _ensure_synced_music_asset(
    db: Session,
    project: Project,
    music_plan_id: str,
    task_id: str,
    render_result: dict[str, Any],
) -> None:
    existing = next(
        (
            asset
            for asset in project.assets
            if asset.kind == AssetKind.final_mix
            and (asset.metadata_json or {}).get("music_plan_id") == music_plan_id
        ),
        None,
    )
    if existing:
        return

    db.add(
        Asset(
            project_id=project.id,
            kind=AssetKind.final_mix,
            filename=render_result["filename"],
            content_type="audio/mp4",
            storage_path=render_result["path"],
            duration_seconds=render_result["duration_seconds"],
            metadata_json={
                "provider": "local_timeline_engine",
                "source_provider": "mureka",
                "provider_task_id": task_id,
                "music_plan_id": music_plan_id,
                "hit_count": render_result["hit_count"],
                "cue_points": render_result["cue_points"],
                "render_note": render_result["render_note"],
            },
        )
    )
