from __future__ import annotations

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


class CyaniteClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.cyanite_api_key)

    async def analysis_manifest(self, asset_id: str) -> ProviderResult:
        return ProviderResult(
            provider="cyanite",
            endpoint="audio-analysis-v6",
            status="queued" if self.is_configured else "mock",
            payload={
                "asset_id": asset_id,
                "features": ["bpm", "key", "mood", "genre", "movement", "character"],
                "note": "Use for library intelligence and QA, not required for first render.",
            },
        )
