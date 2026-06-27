from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


MUREKA_COMPLETED = {"complete", "completed", "finish", "finished", "success", "succeeded"}
MUREKA_FAILED = {"cancelled", "canceled", "error", "expired", "failed", "timeout", "timed_out"}
MUREKA_RUNNING = {"generating", "processing", "running", "streaming"}
MUREKA_QUEUED = {"created", "pending", "preparing", "queued", "waiting"}


class MurekaClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = self.settings.mureka_base_url.rstrip("/")

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.mureka_api_key)

    async def create_instrumental(
        self,
        prompt: str,
        duration_seconds: int,
        timeline: dict[str, Any],
        n: int = 1,
    ) -> ProviderResult:
        endpoint = "/v1/instrumental/generate"
        payload = {
            "model": self.settings.mureka_model,
            "prompt": self._compose_prompt(prompt, duration_seconds, timeline),
            "n": max(1, min(3, n)),
        }
        if not self.is_configured:
            return ProviderResult(
                provider="mureka",
                endpoint=endpoint,
                status="mock",
                payload={
                    **payload,
                    "note": "Set MUREKA_API_KEY to create real Mureka instrumental tasks.",
                },
                cost_units=payload["n"],
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}{endpoint}",
                headers={
                    "Authorization": f"Bearer {self.settings.mureka_api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            return ProviderResult(
                provider="mureka",
                endpoint=endpoint,
                status="queued",
                payload=response.json(),
                cost_units=payload["n"],
            )

    async def query_instrumental(self, task_id: str) -> ProviderResult:
        endpoint = f"/v1/instrumental/query/{task_id}"
        if not self.is_configured:
            return ProviderResult(
                provider="mureka",
                endpoint=endpoint,
                status="mock",
                payload={"id": task_id, "status": "mock"},
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.get(
                f"{self.base_url}{endpoint}",
                headers={
                    "Authorization": f"Bearer {self.settings.mureka_api_key}",
                    "Accept": "application/json",
                },
            )
            response.raise_for_status()
            return ProviderResult(
                provider="mureka",
                endpoint=endpoint,
                status="completed",
                payload=response.json(),
            )

    async def billing(self) -> ProviderResult:
        endpoint = "/v1/account/billing"
        if not self.is_configured:
            return ProviderResult(
                provider="mureka",
                endpoint=endpoint,
                status="mock",
                payload={"configured": False},
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.get(
                f"{self.base_url}{endpoint}",
                headers={
                    "Authorization": f"Bearer {self.settings.mureka_api_key}",
                    "Accept": "application/json",
                },
            )
            response.raise_for_status()
            return ProviderResult(
                provider="mureka",
                endpoint=endpoint,
                status="completed",
                payload=response.json(),
            )

    def _compose_prompt(
        self,
        prompt: str,
        duration_seconds: int,
        timeline: dict[str, Any],
    ) -> str:
        cue_summary = "; ".join(
            (
                f"{int(event.get('timestamp_ms', 0)) / 1000:.3f}s "
                f"{event.get('label', 'hit')} weight {event.get('weight', 3)}"
            )
            for event in timeline.get("hit_events", [])[:10]
        )
        section_summary = "; ".join(
            (
                f"{section.get('name', 'section')} "
                f"{int(section.get('start_ms', 0)) / 1000:.2f}-"
                f"{int(section.get('end_ms', 0)) / 1000:.2f}s "
                f"{section.get('intensity', 'medium')}"
            )
            for section in timeline.get("sections", [])[:8]
        )
        bpm = timeline.get("tempo_bpm", 120)
        parts = [
            prompt.strip() or "commercial-safe instrumental background music",
            "Instrumental only, no vocals.",
            f"Create music for a {duration_seconds}-second short-video timeline.",
            f"Tempo around {bpm} BPM with strong percussion and clean edit points.",
        ]
        if section_summary:
            parts.append(f"Timeline sections: {section_summary}.")
        if cue_summary:
            parts.append(
                "Place clear drum hits, impacts, risers, or drops as close as possible to these exact "
                f"cue points: {cue_summary}."
            )
        parts.append("Avoid imitating any copyrighted artist or existing song.")
        return " ".join(parts)[:1024]


def extract_mureka_task_id(payload: dict[str, Any]) -> str | None:
    for key in ("id", "task_id", "taskId"):
        value = payload.get(key)
        if isinstance(value, str | int) and str(value).strip():
            return str(value)

    for key in ("data", "result", "task", "last_query"):
        value = payload.get(key)
        if isinstance(value, dict):
            task_id = extract_mureka_task_id(value)
            if task_id:
                return task_id

    return None


def normalize_mureka_task_status(payload: dict[str, Any]) -> str:
    raw_status = _find_status(payload)
    if not raw_status:
        return "queued"

    status = raw_status.lower()
    if status in MUREKA_COMPLETED:
        return "completed"
    if status in MUREKA_FAILED:
        return "failed"
    if status in MUREKA_RUNNING:
        return "running"
    if status in MUREKA_QUEUED:
        return "queued"
    return "queued"


def extract_mureka_audio_urls(payload: dict[str, Any]) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def visit(value: Any, key_hint: str = "") -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                visit(nested, key)
            return

        if isinstance(value, list):
            for item in value:
                visit(item, key_hint)
            return

        if not isinstance(value, str) or not value.startswith(("http://", "https://")):
            return

        key = key_hint.lower()
        if not _looks_like_audio_url(key, value):
            return
        if value in seen:
            return

        seen.add(value)
        found.append({"format": _guess_audio_format(key, value), "url": value})

    visit(payload)
    return found


def _find_status(payload: dict[str, Any]) -> str | None:
    for key in ("status", "task_status", "taskStatus", "state"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    for key in ("data", "result", "task", "last_query"):
        value = payload.get(key)
        if isinstance(value, dict):
            status = _find_status(value)
            if status:
                return status

    return None


def _looks_like_audio_url(key: str, url: str) -> bool:
    if key in {"url", "audio_url", "mp3_url", "wav_url", "flac_url", "stream_url"}:
        return True
    if any(token in key for token in ("audio", "music", "mp3", "wav", "flac", "stream")):
        return True
    return any(url.lower().split("?", 1)[0].endswith(f".{suffix}") for suffix in ("mp3", "wav", "flac", "m4a"))


def _guess_audio_format(key: str, url: str) -> str:
    key = key.lower()
    if "wav" in key or ".wav" in url.lower():
        return "wav"
    if "flac" in key or ".flac" in url.lower():
        return "flac"
    if "m4a" in key or ".m4a" in url.lower():
        return "m4a"
    return "mp3"
