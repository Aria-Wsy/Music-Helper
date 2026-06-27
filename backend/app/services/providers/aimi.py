from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.providers.base import ProviderResult, configured


class AimiSyncClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = "https://api.sync.aimi.fm"

    @property
    def is_configured(self) -> bool:
        return configured(self.settings.aimi_api_token)

    async def generate_plan(
        self,
        task_id: str,
        timeline: dict[str, Any],
        genre: str | None = None,
    ) -> ProviderResult:
        endpoint = "/sync_generate"
        payload = {
            "taskid": task_id,
            "with_vocals": False,
            "with_voiceover": False,
            "with_instrument": True,
            "genre": genre or "deep",
        }
        if not self.is_configured:
            return ProviderResult(
                provider="aimi",
                endpoint=endpoint,
                status="mock",
                payload={"plan": _mock_aimi_plan(timeline, payload)},
            )

        async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}{endpoint}",
                headers={"Authorization": f"Bearer {self.settings.aimi_api_token}"},
                data={"payload": payload},
            )
            response.raise_for_status()
            return ProviderResult(
                provider="aimi",
                endpoint=endpoint,
                status="completed",
                payload=response.json(),
            )


def _mock_aimi_plan(timeline: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": payload["taskid"],
        "withDucking": True,
        "withMultitrack": True,
        "sections": [
            {
                "order": section["order"],
                "name": section["name"],
                "duration": round(section["duration_ms"] / 1000, 3),
                "beats": section["beats"],
                "bpm": section["bpm"],
                "key": "Cm",
                "instruments": [
                    {"role": "Rhythm", "soundset": "electronic_clean", "volume": 1},
                    {"role": "Bass", "soundset": "electronic_clean", "volume": 0.85},
                ],
            }
            for section in timeline.get("sections", [])
        ],
    }
