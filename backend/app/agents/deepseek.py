from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import Settings, get_settings


AGENT_ROLES = [
    "router",
    "music_director",
    "vocal_engineer",
    "sync_editor",
    "mix_master",
    "rights_qc",
]


class DeepSeekOrchestrator:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def configured(self) -> bool:
        return bool(self.settings.deepseek_api_key)

    async def route(self, summary: dict[str, Any]) -> dict[str, Any]:
        safe_summary = self._safe_summary(summary)
        if not self.configured:
            return self._offline_route(safe_summary)

        messages = [
            {
                "role": "system",
                "content": (
                    "You route AI short-video scoring and MIDI-guided vocal tuning jobs. "
                    "Never request raw media. Return strict JSON with keys: intent, agents, "
                    "provider_strategy, privacy_notes, risks, acceptance_checks."
                ),
            },
            {"role": "user", "content": json.dumps(safe_summary, ensure_ascii=True)},
        ]
        payload = {
            "model": self.settings.deepseek_router_model,
            "messages": messages,
            "response_format": {"type": "json_object"},
        }
        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(
                f"{self.settings.deepseek_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.deepseek_api_key}"},
                json=payload,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return json.loads(content)

    def _safe_summary(self, summary: dict[str, Any]) -> dict[str, Any]:
        allowed_keys = {
            "project_id",
            "brief",
            "target_duration_sec",
            "music_prompt",
            "correction_style",
            "preferred_music_provider",
            "force_instrumental",
            "cue_points",
            "asset_summary",
        }
        safe = {key: value for key, value in summary.items() if key in allowed_keys}
        safe["privacy_policy"] = "raw media stays in storage and provider-specific workers"
        return safe

    def _offline_route(self, summary: dict[str, Any]) -> dict[str, Any]:
        provider = summary.get("preferred_music_provider") or "elevenlabs"
        has_midi = any(asset.get("kind") == "midi" for asset in summary.get("asset_summary", []))
        has_vocal = any(asset.get("kind") == "vocal" for asset in summary.get("asset_summary", []))
        return {
            "intent": "short_video_scoring_with_vocal_tuning",
            "agents": [
                {"name": "music_director", "task": "Turn brief and cues into a composition plan."},
                {"name": "sync_editor", "task": "Create deterministic cue-aligned timeline events."},
                {
                    "name": "vocal_engineer",
                    "task": "Build MIDI pitch envelope." if has_midi and has_vocal else "Wait for vocal and MIDI assets.",
                },
                {"name": "mix_master", "task": "Prepare ducking, loudness, and export manifest."},
                {"name": "rights_qc", "task": "Prefer licensed commercial providers and log usage."},
            ],
            "provider_strategy": {
                "music_primary": provider,
                "music_fallbacks": ["aimi", "mubert", "stability"],
                "stem_separation": "audioshake",
                "vocal_pitch_engine": "superpowered_or_zplane_internal_service",
            },
            "privacy_notes": [
                "DeepSeek receives metadata only.",
                "Raw media is sent only to selected media providers after user action.",
            ],
            "risks": [
                "MIDI-guided vocal tuning requires a licensed DSP SDK before production rendering.",
                "Exact beat sync is enforced by local timeline and mix render layers.",
            ],
            "acceptance_checks": [
                "Key hit points align within one frame.",
                "Section transition error remains under 80 ms.",
                "Provider and license metadata are recorded for every render.",
            ],
            "mode": "offline_mock",
        }
