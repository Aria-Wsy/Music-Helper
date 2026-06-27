from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


class AudioShakeClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = "https://api.audioshake.ai"

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.audioshake_api_key)

    async def separate_vocals_from_url(self, media_url: str) -> ProviderResult:
        endpoint = "/tasks"
        targets = [
            {"model": "vocals", "formats": ["wav"]},
            {"model": "instrumental", "formats": ["wav"]},
        ]
        if not self.is_configured:
            return ProviderResult(
                provider="audioshake",
                endpoint=endpoint,
                status="mock",
                payload={
                    "url": media_url,
                    "targets": targets,
                    "note": "Set AUDIOSHAKE_API_KEY to run production stem separation.",
                },
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}{endpoint}",
                headers={
                    "x-api-key": self.settings.audioshake_api_key or "",
                    "Content-Type": "application/json",
                },
                json={"url": media_url, "targets": targets},
            )
            response.raise_for_status()
            return ProviderResult(
                provider="audioshake",
                endpoint=endpoint,
                status="queued",
                payload=response.json(),
            )

    def local_stem_manifest(self, asset_id: str | None) -> dict[str, Any]:
        return {
            "source_asset_id": asset_id,
            "targets": ["vocals", "instrumental"],
            "provider": "audioshake",
            "status": "requires_upload_url" if self.is_configured else "mock",
        }
