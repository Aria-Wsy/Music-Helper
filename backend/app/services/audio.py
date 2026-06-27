from __future__ import annotations

import json
import subprocess
from pathlib import Path


def ffprobe_duration_seconds(path: str | Path) -> float | None:
    media_path = Path(path)
    if not media_path.exists():
        return None

    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(media_path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None

    try:
        payload = json.loads(result.stdout)
        return float(payload["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def build_mix_manifest(
    music_plan_id: str,
    vocal_tune_job_id: str | None,
    loudness_lufs: float = -14.0,
) -> dict[str, object]:
    return {
        "music_plan_id": music_plan_id,
        "vocal_tune_job_id": vocal_tune_job_id,
        "sample_rate": 48_000,
        "loudness_lufs": loudness_lufs,
        "ducking": {
            "enabled": True,
            "sidechain_source": "vocal" if vocal_tune_job_id else "original_audio",
            "depth_db": -6,
            "attack_ms": 20,
            "release_ms": 240,
        },
        "export_targets": ["mp4", "wav", "stems_zip"],
    }
