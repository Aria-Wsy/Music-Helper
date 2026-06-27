from app.services.midi import MidiNote, build_pitch_envelope


def test_build_pitch_envelope_uses_style_settings() -> None:
    envelope = build_pitch_envelope(
        [MidiNote(start_ms=0, end_ms=500, note=64, velocity=100, channel=0)],
        correction_style="hard_tune",
    )

    assert envelope["style"] == "hard_tune"
    assert envelope["settings"]["retune_ms"] == 8
    assert envelope["events"][0]["target_midi_note"] == 64
