from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MidiNote:
    start_ms: int
    end_ms: int
    note: int
    velocity: int
    channel: int


def parse_midi_notes(path: str | Path, tempo_bpm: float = 120.0) -> list[MidiNote]:
    try:
        import mido
    except ImportError:
        return []

    midi_path = Path(path)
    if not midi_path.exists():
        return []

    mid = mido.MidiFile(midi_path)
    ticks_per_beat = mid.ticks_per_beat or 480
    tempo = mido.bpm2tempo(tempo_bpm)
    active: dict[tuple[int, int], tuple[int, int]] = {}
    notes: list[MidiNote] = []

    elapsed_ticks = 0
    for message in mido.merge_tracks(mid.tracks):
        elapsed_ticks += message.time
        if message.type == "set_tempo":
            tempo = message.tempo
            continue

        current_ms = round(mido.tick2second(elapsed_ticks, ticks_per_beat, tempo) * 1000)
        channel = getattr(message, "channel", 0)
        key = (channel, getattr(message, "note", -1))

        if message.type == "note_on" and message.velocity > 0:
            active[key] = (current_ms, message.velocity)
        elif message.type in {"note_off", "note_on"} and key in active:
            start_ms, velocity = active.pop(key)
            if current_ms > start_ms:
                notes.append(
                    MidiNote(
                        start_ms=start_ms,
                        end_ms=current_ms,
                        note=key[1],
                        velocity=velocity,
                        channel=channel,
                    )
                )

    return sorted(notes, key=lambda note: (note.start_ms, note.note))


def build_pitch_envelope(
    notes: list[MidiNote],
    correction_style: str = "natural",
) -> dict[str, Any]:
    style = correction_style if correction_style in {"natural", "polished", "hard_tune"} else "natural"
    style_settings = {
        "natural": {"retune_ms": 90, "humanize": 0.75, "preserve_vibrato": True},
        "polished": {"retune_ms": 45, "humanize": 0.45, "preserve_vibrato": True},
        "hard_tune": {"retune_ms": 8, "humanize": 0.05, "preserve_vibrato": False},
    }[style]

    return {
        "style": style,
        "settings": style_settings,
        "events": [
            {
                "start_ms": note.start_ms,
                "end_ms": note.end_ms,
                "target_midi_note": note.note,
                "velocity": note.velocity,
                "channel": note.channel,
            }
            for note in notes
        ],
        "engine": {
            "preferred": "superpowered",
            "fallback": "zplane_or_local_pitch_shifter",
            "status": "requires_commercial_sdk",
        },
    }
