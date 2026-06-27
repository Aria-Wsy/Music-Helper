from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Any


@dataclass(frozen=True)
class Cue:
    timestamp_ms: int
    label: str = "hit"
    weight: int = 3


def normalize_cues(raw_cues: list[dict[str, Any]] | list[Cue]) -> list[Cue]:
    cues: list[Cue] = []
    for raw in raw_cues:
        if isinstance(raw, Cue):
            cue = raw
        else:
            cue = Cue(
                timestamp_ms=max(0, int(raw.get("timestamp_ms", 0))),
                label=str(raw.get("label") or "hit")[:80],
                weight=max(1, min(5, int(raw.get("weight", 3)))),
            )
        cues.append(cue)
    return sorted(cues, key=lambda cue: cue.timestamp_ms)


def estimate_bpm(cues: list[Cue], default_bpm: float = 120.0) -> float:
    if len(cues) < 2:
        return default_bpm

    deltas = [
        cues[index].timestamp_ms - cues[index - 1].timestamp_ms
        for index in range(1, len(cues))
        if cues[index].timestamp_ms > cues[index - 1].timestamp_ms
    ]
    if not deltas:
        return default_bpm

    beat_ms = median(deltas)
    if beat_ms <= 0:
        return default_bpm

    bpm = 60_000 / beat_ms
    while bpm < 70:
        bpm *= 2
    while bpm > 180:
        bpm /= 2
    return round(bpm, 2)


def ms_to_frame(timestamp_ms: int, frame_rate: float) -> int:
    return round(timestamp_ms / 1000 * frame_rate)


def align_to_frame(timestamp_ms: int, frame_rate: float = 30.0) -> dict[str, Any]:
    frame = ms_to_frame(timestamp_ms, frame_rate)
    aligned_ms = round(frame / frame_rate * 1000)
    return {
        "timestamp_ms": timestamp_ms,
        "frame": frame,
        "aligned_ms": aligned_ms,
        "error_ms": aligned_ms - timestamp_ms,
    }


def build_hit_events(cues: list[Cue], frame_rate: float = 30.0) -> list[dict[str, Any]]:
    return [
        {
            **align_to_frame(cue.timestamp_ms, frame_rate),
            "label": cue.label,
            "weight": cue.weight,
            "sound": "impact" if cue.weight >= 4 else "accent",
        }
        for cue in cues
    ]


def build_sections(
    cues: list[Cue],
    total_duration_ms: int,
    bpm: float,
    frame_rate: float = 30.0,
) -> list[dict[str, Any]]:
    if total_duration_ms <= 0:
        total_duration_ms = max((cue.timestamp_ms for cue in cues), default=30_000)

    boundaries = [0]
    boundaries.extend(cue.timestamp_ms for cue in cues if 0 < cue.timestamp_ms < total_duration_ms)
    boundaries.append(total_duration_ms)
    boundaries = sorted(set(boundaries))

    sections: list[dict[str, Any]] = []
    beat_ms = 60_000 / bpm if bpm else 500
    for index in range(1, len(boundaries)):
        start_ms = boundaries[index - 1]
        end_ms = boundaries[index]
        duration_ms = max(0, end_ms - start_ms)
        nearby_cue = next((cue for cue in cues if cue.timestamp_ms == end_ms), None)
        beats = max(1, round(duration_ms / beat_ms))
        sections.append(
            {
                "name": nearby_cue.label if nearby_cue else f"section_{index}",
                "order": index,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "duration_ms": duration_ms,
                "beats": beats,
                "bpm": bpm,
                "frame_start": ms_to_frame(start_ms, frame_rate),
                "frame_end": ms_to_frame(end_ms, frame_rate),
                "intensity": _intensity_for_weight(nearby_cue.weight if nearby_cue else 2),
                "transition": "drop" if nearby_cue and nearby_cue.weight >= 4 else "cut",
            }
        )
    return sections


def create_timeline_plan(
    raw_cues: list[dict[str, Any]] | list[Cue],
    total_duration_ms: int,
    frame_rate: float = 30.0,
) -> dict[str, Any]:
    cues = normalize_cues(raw_cues)
    bpm = estimate_bpm(cues)
    return {
        "tempo_bpm": bpm,
        "frame_rate": frame_rate,
        "sections": build_sections(cues, total_duration_ms, bpm, frame_rate),
        "hit_events": build_hit_events(cues, frame_rate),
    }


def _intensity_for_weight(weight: int) -> str:
    if weight >= 5:
        return "peak"
    if weight >= 4:
        return "high"
    if weight >= 3:
        return "medium"
    return "low"
