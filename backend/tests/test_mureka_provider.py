from app.services.providers.mureka import (
    extract_mureka_audio_urls,
    extract_mureka_task_id,
    normalize_mureka_task_status,
)


def test_extract_mureka_task_id_prefers_task_fields() -> None:
    assert extract_mureka_task_id({"trace_id": "trace", "id": "task-123"}) == "task-123"
    assert extract_mureka_task_id({"data": {"task_id": 456}}) == "456"


def test_normalize_mureka_task_status_handles_common_provider_states() -> None:
    assert normalize_mureka_task_status({"status": "preparing"}) == "queued"
    assert normalize_mureka_task_status({"status": "running"}) == "running"
    assert normalize_mureka_task_status({"status": "succeeded"}) == "completed"
    assert normalize_mureka_task_status({"status": "failed"}) == "failed"


def test_extract_mureka_audio_urls_deduplicates_audio_links() -> None:
    payload = {
        "status": "succeeded",
        "choices": [
            {
                "url": "https://cdn.example.com/song.mp3",
                "wav_url": "https://cdn.example.com/song.wav",
                "cover_url": "https://cdn.example.com/cover.jpg",
            },
            {"audio_url": "https://cdn.example.com/song.mp3"},
        ],
    }

    assert extract_mureka_audio_urls(payload) == [
        {"format": "mp3", "url": "https://cdn.example.com/song.mp3"},
        {"format": "wav", "url": "https://cdn.example.com/song.wav"},
    ]
