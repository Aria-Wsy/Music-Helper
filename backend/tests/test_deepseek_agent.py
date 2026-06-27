import asyncio

from app.agents.deepseek import DeepSeekOrchestrator


def test_offline_deepseek_route_never_needs_raw_media() -> None:
    agent = DeepSeekOrchestrator()
    agent.settings.deepseek_api_key = None

    result = asyncio.run(
        agent.route(
            {
                "project_id": "project-1",
                "brief": "sync to cuts",
                "asset_summary": [
                    {"id": "a1", "kind": "vocal"},
                    {"id": "a2", "kind": "midi"},
                ],
                "cue_points": [{"timestamp_ms": 1000, "label": "hit", "weight": 4}],
            }
        )
    )

    assert result["mode"] == "offline_mock"
    assert "Raw media" in result["privacy_notes"][1]
