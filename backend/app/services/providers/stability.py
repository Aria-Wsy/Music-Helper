from __future__ import annotations

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


class StabilityAudioClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.stability_api_key)

    async def generation_manifest(self, prompt: str, duration_seconds: int) -> ProviderResult:
        return ProviderResult(
            provider="stability",
            endpoint="stable-audio-3",
            status="queued" if self.is_configured else "mock",
            payload={
                "prompt": prompt,
                "duration_seconds": duration_seconds,
                "model": "stable-audio-3-large",
                "note": "Production API endpoint can be wired once commercial access is active.",
            },
            cost_units=duration_seconds / 60,
        )
