from app.services.timeline import align_to_frame, create_timeline_plan, estimate_bpm, normalize_cues


def test_estimate_bpm_normalizes_short_video_hits() -> None:
    cues = normalize_cues(
        [
            {"timestamp_ms": 0, "label": "intro", "weight": 2},
            {"timestamp_ms": 500, "label": "cut", "weight": 3},
            {"timestamp_ms": 1000, "label": "cut", "weight": 3},
            {"timestamp_ms": 1500, "label": "drop", "weight": 5},
        ]
    )

    assert estimate_bpm(cues) == 120


def test_create_timeline_plan_keeps_frame_alignment_metadata() -> None:
    plan = create_timeline_plan(
        [
            {"timestamp_ms": 5000, "label": "first_hit", "weight": 4},
            {"timestamp_ms": 12000, "label": "drop", "weight": 5},
        ],
        total_duration_ms=30_000,
        frame_rate=30,
    )

    assert plan["tempo_bpm"] > 70
    assert len(plan["sections"]) == 3
    assert plan["sections"][1]["transition"] == "drop"
    assert plan["hit_events"][0]["frame"] == 150


def test_align_to_frame_reports_small_error() -> None:
    aligned = align_to_frame(1001, 30)

    assert aligned["frame"] == 30
    assert abs(aligned["error_ms"]) <= 2
