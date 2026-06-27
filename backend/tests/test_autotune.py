from app.services.reference_tuning import NOTE_TO_PC, SCALE_INTERVALS, nearest_scale_midi


def test_nearest_scale_midi_snaps_to_minor_scale() -> None:
    root = NOTE_TO_PC["c"]
    scale = SCALE_INTERVALS["minor"]

    assert nearest_scale_midi(61.1, root, scale) == 62
    assert nearest_scale_midi(63.2, root, scale) == 63
    assert nearest_scale_midi(66.8, root, scale) == 67


def test_nearest_scale_midi_keeps_chromatic_pitch_class() -> None:
    root = NOTE_TO_PC["c"]
    scale = SCALE_INTERVALS["chromatic"]

    assert nearest_scale_midi(61.1, root, scale) == 61
