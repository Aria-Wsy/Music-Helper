from __future__ import annotations

import math
import random
import subprocess
import wave
from pathlib import Path
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.storage import project_storage_dir, sanitize_filename


async def render_synced_music(
    project_id: str,
    music_plan_id: str,
    task_id: str,
    source_url: str,
    timeline: dict[str, Any],
) -> dict[str, Any]:
    settings = get_settings()
    render_dir = project_storage_dir(project_id) / "renders" / music_plan_id
    render_dir.mkdir(parents=True, exist_ok=True)

    source_path = render_dir / f"mureka_source_{sanitize_filename(task_id)}.mp3"
    if not source_path.exists():
        await _download_file(source_url, source_path)

    duration_seconds = _timeline_duration_seconds(timeline)
    hit_paths = _write_hit_files(render_dir, timeline)
    output_path = render_dir / f"synced_mureka_{sanitize_filename(task_id)}.m4a"
    _render_mix(source_path, hit_paths, output_path, duration_seconds, settings.render_sample_rate)

    return {
        "path": str(output_path),
        "filename": output_path.name,
        "duration_seconds": duration_seconds,
        "hit_count": len(hit_paths),
        "cue_points": [
            {
                "timestamp_ms": int(event.get("timestamp_ms", 0)),
                "label": event.get("label", "hit"),
                "weight": event.get("weight", 3),
            }
            for event in timeline.get("hit_events", [])
        ],
        "render_note": "Mureka source was locally trimmed and overlaid with deterministic hit accents.",
    }


async def _download_file(url: str, output_path: Path) -> None:
    async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
    output_path.write_bytes(response.content)


def _timeline_duration_seconds(timeline: dict[str, Any]) -> float:
    sections = timeline.get("sections", [])
    if sections:
        end_ms = max(int(section.get("end_ms", 0)) for section in sections)
    else:
        end_ms = max(
            [int(event.get("timestamp_ms", 0)) for event in timeline.get("hit_events", [])] or [30_000]
        )
    return max(1.0, end_ms / 1000)


def _write_hit_files(render_dir: Path, timeline: dict[str, Any]) -> list[tuple[Path, int, float]]:
    hit_paths: list[tuple[Path, int, float]] = []
    for index, event in enumerate(timeline.get("hit_events", [])):
        timestamp_ms = int(event.get("timestamp_ms", 0))
        weight = int(event.get("weight", 3))
        path = render_dir / f"hit_{index}_{timestamp_ms}.wav"
        if not path.exists():
            _write_hit_wav(path, weight)
        volume = 0.24 + min(5, max(1, weight)) * 0.09
        hit_paths.append((path, timestamp_ms, volume))
    return hit_paths


def _write_hit_wav(path: Path, weight: int, sample_rate: int = 48_000) -> None:
    duration = 0.16 + min(5, max(1, weight)) * 0.035
    total_samples = round(duration * sample_rate)
    rng = random.Random(weight)

    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        frames = bytearray()
        for sample_index in range(total_samples):
            t = sample_index / sample_rate
            envelope = math.exp(-12.0 * t)
            sweep = math.sin(2 * math.pi * (118 - 68 * min(1.0, t / duration)) * t)
            click = math.sin(2 * math.pi * 1800 * t) * math.exp(-80.0 * t)
            noise = (rng.random() * 2 - 1) * math.exp(-26.0 * t)
            value = (0.72 * sweep + 0.22 * click + 0.18 * noise) * envelope
            packed = max(-32767, min(32767, round(value * 32767)))
            frames.extend(int(packed).to_bytes(2, byteorder="little", signed=True))
        handle.writeframes(bytes(frames))


def _render_mix(
    source_path: Path,
    hit_paths: list[tuple[Path, int, float]],
    output_path: Path,
    duration_seconds: float,
    sample_rate: int,
) -> None:
    inputs = ["-i", str(source_path)]
    for path, _, _ in hit_paths:
        inputs.extend(["-i", str(path)])

    filter_parts = [
        (
            f"[0:a]atrim=0:{duration_seconds:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d=0.03,afade=t=out:st={max(0, duration_seconds - 0.35):.3f}:d=0.35,"
            "volume=0.86[base]"
        )
    ]
    mix_labels = ["[base]"]
    for index, (_, timestamp_ms, volume) in enumerate(hit_paths, start=1):
        label = f"h{index}"
        filter_parts.append(
            f"[{index}:a]adelay={timestamp_ms}:all=1,volume={volume:.3f}[{label}]"
        )
        mix_labels.append(f"[{label}]")

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:normalize=0,"
        f"atrim=0:{duration_seconds:.3f},alimiter=limit=0.95[a]"
    )

    command = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        "[a]",
        "-ar",
        str(sample_rate),
        "-ac",
        "2",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    subprocess.run(command, capture_output=True, text=True, check=True)
