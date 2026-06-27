from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


class ElevenLabsMusicClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = "https://api.elevenlabs.io/v1"

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.elevenlabs_api_key)

    async def create_composition_plan(
        self,
        prompt: str,
        music_length_ms: int,
    ) -> ProviderResult:
        endpoint = "/music/plan"
        if not self.is_configured:
            return ProviderResult(
                provider="elevenlabs",
                endpoint=endpoint,
                status="mock",
                payload=_mock_composition_plan(prompt, music_length_ms),
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}{endpoint}",
                headers={"xi-api-key": self.settings.elevenlabs_api_key or ""},
                json={"prompt": prompt, "music_length_ms": music_length_ms, "model_id": "music_v1"},
            )
            response.raise_for_status()
            return ProviderResult(
                provider="elevenlabs",
                endpoint=endpoint,
                status="completed",
                payload=response.json(),
                cost_units=music_length_ms / 60_000,
            )

    async def video_to_music_manifest(
        self,
        description: str,
        tags: list[str],
    ) -> ProviderResult:
        endpoint = "/music/video-to-music"
        if not self.is_configured:
            return ProviderResult(
                provider="elevenlabs",
                endpoint=endpoint,
                status="mock",
                payload={
                    "description": description,
                    "tags": tags,
                    "note": "Upload and render are disabled until ELEVENLABS_API_KEY is set.",
                },
            )
        return ProviderResult(
            provider="elevenlabs",
            endpoint=endpoint,
            status="queued",
            payload={"description": description, "tags": tags, "requires_multipart_video": True},
        )


def _mock_composition_plan(prompt: str, music_length_ms: int) -> dict[str, Any]:
    return {
        "positive_global_styles": ["cinematic", "clear rhythm", "short video"],
        "negative_global_styles": ["copyrighted artist imitation", "muddy mix"],
        "sections": [
            {
                "section_name": "Intro",
                "positive_local_styles": ["lean arrangement"],
                "negative_local_styles": ["busy vocals"],
                "duration_ms": min(8_000, music_length_ms),
                "lines": [],
            },
            {
                "section_name": "Main",
                "positive_local_styles": ["driving beat", "accented hits"],
                "negative_local_styles": ["loose timing"],
                "duration_ms": max(3_000, music_length_ms - 8_000),
                "lines": [],
            },
        ],
        "prompt": prompt,
    }
