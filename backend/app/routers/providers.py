from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas import ProviderHealthOut


router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("/health", response_model=list[ProviderHealthOut])
def provider_health() -> list[ProviderHealthOut]:
    settings = get_settings()
    return [
        ProviderHealthOut(
            provider="deepseek",
            configured=bool(settings.deepseek_api_key),
            role="agent routing and planning",
            recommendation="Required for production multi-agent orchestration.",
        ),
        ProviderHealthOut(
            provider="elevenlabs",
            configured=bool(settings.elevenlabs_api_key),
            role="music generation, video-to-music, composition plans, stems",
            recommendation="Primary commercial-safe music provider for MVP.",
        ),
        ProviderHealthOut(
            provider="aimi",
            configured=bool(settings.aimi_api_token),
            role="video-synchronized music plans",
            recommendation="Buy for stronger beat-sync and editable plan control.",
        ),
        ProviderHealthOut(
            provider="audioshake",
            configured=bool(settings.audioshake_api_key),
            role="stem separation and vocal extraction",
            recommendation="Buy for production-quality vocal/instrument separation.",
        ),
        ProviderHealthOut(
            provider="mureka",
            configured=bool(settings.mureka_api_key),
            role="Chinese-market music and instrumental generation",
            recommendation="Good domestic provider for short-video BGM and instrumental generation.",
        ),
        ProviderHealthOut(
            provider="mubert",
            configured=bool(settings.mubert_customer_id and settings.mubert_access_token),
            role="longer background music and lower-cost fallback",
            recommendation="Useful fallback for fast commercial-safe BGM.",
        ),
        ProviderHealthOut(
            provider="stability",
            configured=bool(settings.stability_api_key),
            role="Stable Audio experiments and future self-hosting route",
            recommendation="Optional for higher-quality trials and enterprise path.",
        ),
        ProviderHealthOut(
            provider="cyanite",
            configured=bool(settings.cyanite_api_key),
            role="BPM, key, mood, genre, and music intelligence",
            recommendation="Optional QA and catalog intelligence layer.",
        ),
    ]
