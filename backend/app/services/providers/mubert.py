from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


class MubertClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = "https://music-api.mubert.com/api/v3/public"

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.mubert_customer_id) and configured(
            self.settings.mubert_access_token
        )

    async def create_track(
        self,
        duration_seconds: int,
        intensity: str = "medium",
        mode: str = "track",
    ) -> ProviderResult:
        endpoint = "/tracks"
        payload: dict[str, Any] = {
            "duration": duration_seconds,
            "bitrate": 320,
            "format": "wav",
            "intensity": intensity,
            "mode": mode,
        }
        if not self.is_configured:
            return ProviderResult(
                provider="mubert",
                endpoint=endpoint,
                status="mock",
                payload={**payload, "note": "Set MUBERT_CUSTOMER_ID and MUBERT_ACCESS_TOKEN."},
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}{endpoint}",
                headers={
                    "customer-id": self.settings.mubert_customer_id or "",
                    "access-token": self.settings.mubert_access_token or "",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            return ProviderResult(
                provider="mubert",
                endpoint=endpoint,
                status="queued",
                payload=response.json(),
                cost_units=duration_seconds / 60,
            )
