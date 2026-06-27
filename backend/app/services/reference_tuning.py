from __future__ import annotations

import json
import math
import subprocess
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import correlate

from app.services.audio import ffprobe_duration_seconds


@dataclass(frozen=True)
class ReferenceTuneResult:
    run_id: str
    tuned_wav_path: Path
    tuned_m4a_path: Path
    output_duration_seconds: float
    tempo_factor: float
    pitch_shift_semitones: float
    pitch_factor: float
    metrics: dict[str, Any]
    notes: list[str]


@dataclass(frozen=True)
class AutoTuneResult:
    run_id: str
    tuned_wav_path: Path
    tuned_m4a_path: Path
    output_duration_seconds: float
    key: str
    scale: str
    style: str
    strength: float
    metrics: dict[str, Any]
    notes: list[str]


SCALE_INTERVALS = {
    "chromatic": tuple(range(12)),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "major_pentatonic": (0, 2, 4, 7, 9),
    "minor_pentatonic": (0, 3, 5, 7, 10),
}

NOTE_TO_PC = {
    "c": 0,
    "b#": 0,
    "c#": 1,
    "db": 1,
    "d": 2,
    "d#": 3,
    "eb": 3,
    "e": 4,
    "fb": 4,
    "e#": 5,
    "f": 5,
    "f#": 6,
    "gb": 6,
    "g": 7,
    "g#": 8,
    "ab": 8,
    "a": 9,
    "a#": 10,
    "bb": 10,
    "b": 11,
    "cb": 11,
}


def tune_to_reference(
    reference_path: str | Path,
    source_path: str | Path,
    output_root: str | Path,
    manual_pitch_shift_semitones: float | None = None,
) -> ReferenceTuneResult:
    reference = Path(reference_path)
    source = Path(source_path)
    run_id = str(uuid.uuid4())
    output_dir = Path(output_root) / run_id
    output_dir.mkdir(parents=True, exist_ok=True)

    ref_wav = output_dir / "reference.wav"
    src_wav = output_dir / "source.wav"
    tempo_wav = output_dir / "tempo_matched.wav"
    tuned_wav = output_dir / "tuned.wav"
    tuned_m4a = output_dir / "tuned.m4a"

    _decode_to_wav(reference, ref_wav)
    _decode_to_wav(source, src_wav)

    ref_duration = ffprobe_duration_seconds(ref_wav) or 0
    src_duration = ffprobe_duration_seconds(src_wav) or 0
    if ref_duration <= 0 or src_duration <= 0:
        raise ValueError("Reference and source audio must both have a valid duration.")

    tempo_factor = src_duration / ref_duration
    if manual_pitch_shift_semitones is None:
        pitch_shift, before_metrics = estimate_global_pitch_shift(ref_wav, src_wav)
    else:
        pitch_shift = manual_pitch_shift_semitones
        before_metrics = compare_pitch_tracks(ref_wav, src_wav, time_ratio=ref_duration / src_duration)

    _rubberband_tempo(src_wav, tempo_wav, tempo_factor, ref_duration)
    segment_shifts = estimate_segment_pitch_shifts(
        ref_wav,
        tempo_wav,
        fallback_shift_semitones=pitch_shift,
    )
    _render_pitchmap_tune(tempo_wav, tuned_wav, segment_shifts, ref_duration)
    _encode_m4a(tuned_wav, tuned_m4a)
    after_metrics = compare_pitch_tracks(ref_wav, tuned_wav, time_ratio=1)

    pitch_factor = 2 ** (pitch_shift / 12)
    metrics = {
        "before": before_metrics,
        "after": after_metrics,
        "segment_pitch_shifts": segment_shifts[:48],
        "reference_duration_seconds": ref_duration,
        "source_duration_seconds": src_duration,
    }
    notes = [
        "Tempo is matched to the reference duration with ffmpeg rubberband.",
        "Pitch is adjusted in short reference-aligned segments, using frame-level autocorrelation.",
        "This is a stronger segmented correction pass, not per-note Melodyne-style editing.",
    ]
    (output_dir / "analysis.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "tempo_factor": tempo_factor,
                "pitch_shift_semitones": pitch_shift,
                "pitch_factor": pitch_factor,
                "metrics": metrics,
                "notes": notes,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return ReferenceTuneResult(
        run_id=run_id,
        tuned_wav_path=tuned_wav,
        tuned_m4a_path=tuned_m4a,
        output_duration_seconds=ref_duration,
        tempo_factor=tempo_factor,
        pitch_shift_semitones=pitch_shift,
        pitch_factor=pitch_factor,
        metrics=metrics,
        notes=notes,
    )


def autotune_to_scale(
    source_path: str | Path,
    output_root: str | Path,
    key: str = "C",
    scale: str = "minor",
    style: str = "hard",
    strength: float | None = None,
) -> AutoTuneResult:
    source = Path(source_path)
    run_id = str(uuid.uuid4())
    output_dir = Path(output_root) / run_id
    output_dir.mkdir(parents=True, exist_ok=True)

    src_wav = output_dir / "source.wav"
    tuned_wav = output_dir / "tuned.wav"
    tuned_m4a = output_dir / "tuned.m4a"

    _decode_to_wav(source, src_wav)
    duration = ffprobe_duration_seconds(src_wav) or 0
    if duration <= 0:
        raise ValueError("Source audio must have a valid duration.")

    normalized_key = _normalize_key(key)
    normalized_scale = scale.strip().lower() or "minor"
    if normalized_scale not in SCALE_INTERVALS:
        raise ValueError(f"Unsupported scale: {scale}")
    normalized_style = style.strip().lower() or "hard"
    correction_strength = _style_strength(normalized_style) if strength is None else strength
    correction_strength = max(0.0, min(1.25, float(correction_strength)))

    pitchmap, before_metrics = build_autotune_pitchmap(
        src_wav,
        key=normalized_key,
        scale=normalized_scale,
        style=normalized_style,
        strength=correction_strength,
    )
    _render_autotune_pitchmap(src_wav, tuned_wav, pitchmap, duration)
    _encode_m4a(tuned_wav, tuned_m4a)
    after_metrics = compare_to_scale(tuned_wav, key=normalized_key, scale=normalized_scale)

    metrics = {
        "before": before_metrics,
        "after": after_metrics,
        "pitchmap_sample": pitchmap[:80],
        "source_duration_seconds": duration,
    }
    notes = [
        "Auto-Tune mode snaps detected vocal pitch to the selected musical scale.",
        "Hard style uses fast pitch attraction for an audible tuned effect.",
        "This is a local Rubber Band pitch-map implementation, not the Antares Auto-Tune SDK.",
    ]
    (output_dir / "analysis.json").write_text(
        json.dumps(
            {
                "run_id": run_id,
                "key": normalized_key,
                "scale": normalized_scale,
                "style": normalized_style,
                "strength": correction_strength,
                "metrics": metrics,
                "notes": notes,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return AutoTuneResult(
        run_id=run_id,
        tuned_wav_path=tuned_wav,
        tuned_m4a_path=tuned_m4a,
        output_duration_seconds=duration,
        key=normalized_key,
        scale=normalized_scale,
        style=normalized_style,
        strength=correction_strength,
        metrics=metrics,
        notes=notes,
    )


def estimate_global_pitch_shift(reference_wav: Path, source_wav: Path) -> tuple[float, dict[str, Any]]:
    ref_sr, ref = _read_wav(reference_wav)
    src_sr, src = _read_wav(source_wav)
    if ref_sr != src_sr:
        raise ValueError("Reference and source WAV files must have the same sample rate.")

    time_ratio = len(ref) / len(src)
    metrics = compare_pitch_tracks(reference_wav, source_wav, time_ratio=time_ratio)
    cents = metrics.get("paired_cents") or []
    if not cents:
        return 0.0, metrics
    shift = float(np.median(np.array(cents) / 100))
    metrics["estimated_shift_semitones"] = shift
    return shift, metrics


def build_autotune_pitchmap(
    source_wav: Path,
    key: str,
    scale: str,
    style: str,
    strength: float,
) -> tuple[list[dict[str, float]], dict[str, Any]]:
    sample_rate, audio = _read_wav(source_wav)
    times, f0_values, confidences = _estimate_f0_track(
        audio,
        sample_rate,
        frame_ms=55,
        hop_ms=12,
        fmin=70,
        fmax=900,
    )
    root_pc = NOTE_TO_PC[key.lower()]
    intervals = SCALE_INTERVALS[scale]
    smoothing = {"hard": 0.12, "medium": 0.32, "soft": 0.56}.get(style, 0.12)
    max_shift = {"hard": 6.0, "medium": 3.5, "soft": 2.0}.get(style, 6.0)
    deadband = {"hard": 0.0, "medium": 0.08, "soft": 0.18}.get(style, 0.0)

    pitchmap: list[dict[str, float]] = []
    raw_distances: list[float] = []
    corrected_distances: list[float] = []
    previous_shift = 0.0
    for time_value, f0, confidence in zip(times, f0_values, confidences, strict=True):
        if not np.isfinite(f0) or confidence < 0.32:
            target_shift = previous_shift * 0.82
        else:
            midi = 69 + 12 * math.log2(float(f0) / 440)
            target_midi = nearest_scale_midi(midi, root_pc, intervals)
            distance = target_midi - midi
            raw_distances.append(distance * 100)
            if abs(distance) < deadband:
                distance = 0.0
            target_shift = max(-max_shift, min(max_shift, distance * strength))
            corrected_midi = midi + target_shift
            corrected_target = nearest_scale_midi(corrected_midi, root_pc, intervals)
            corrected_distances.append((corrected_target - corrected_midi) * 100)

        if style == "hard" and np.isfinite(f0) and confidence >= 0.32:
            smoothed = target_shift
        else:
            smoothed = smoothing * previous_shift + (1 - smoothing) * target_shift
        previous_shift = smoothed
        pitchmap.append(
            {
                "time": round(float(time_value), 5),
                "shift_semitones": round(float(smoothed), 4),
                "confidence": round(float(confidence), 4),
            }
        )

    metrics = {
        "voiced_frames": len(raw_distances),
        "median_abs_cents_to_scale": _median_abs(raw_distances),
        "p90_abs_cents_to_scale": _percentile_abs(raw_distances, 90),
        "estimated_after_median_abs_cents_to_scale": _median_abs(corrected_distances),
        "estimated_after_p90_abs_cents_to_scale": _percentile_abs(corrected_distances, 90),
    }
    return pitchmap, metrics


def compare_to_scale(wav_path: Path, key: str, scale: str) -> dict[str, Any]:
    sample_rate, audio = _read_wav(wav_path)
    _, f0_values, confidences = _estimate_f0_track(
        audio,
        sample_rate,
        frame_ms=55,
        hop_ms=12,
        fmin=70,
        fmax=900,
    )
    root_pc = NOTE_TO_PC[key.lower()]
    intervals = SCALE_INTERVALS[scale]
    cents: list[float] = []
    for f0, confidence in zip(f0_values, confidences, strict=True):
        if not np.isfinite(f0) or confidence < 0.32:
            continue
        midi = 69 + 12 * math.log2(float(f0) / 440)
        cents.append((nearest_scale_midi(midi, root_pc, intervals) - midi) * 100)
    return {
        "voiced_frames": len(cents),
        "median_abs_cents_to_scale": _median_abs(cents),
        "p90_abs_cents_to_scale": _percentile_abs(cents, 90),
    }


def nearest_scale_midi(midi: float, root_pc: int, intervals: tuple[int, ...]) -> float:
    pitch_classes = [root_pc + interval for interval in intervals]
    candidates: list[int] = []
    base_octave = math.floor(midi / 12) * 12
    for octave_offset in (-12, 0, 12):
        candidates.extend(base_octave + octave_offset + pitch_class for pitch_class in pitch_classes)
    return float(min(candidates, key=lambda candidate: abs(candidate - midi)))


def estimate_segment_pitch_shifts(
    reference_wav: Path,
    candidate_wav: Path,
    fallback_shift_semitones: float,
    segment_seconds: float = 1.0,
    correction_strength: float = 0.82,
    max_deviation_from_global: float = 2.0,
) -> list[dict[str, float]]:
    ref_sr, ref = _read_wav(reference_wav)
    cand_sr, cand = _read_wav(candidate_wav)
    if ref_sr != cand_sr:
        raise ValueError("Reference and candidate WAV files must have the same sample rate.")

    ref_t, ref_f0, ref_conf = _estimate_f0_track(ref, ref_sr)
    cand_t, cand_f0, cand_conf = _estimate_f0_track(cand, cand_sr)
    ref_mask = np.isfinite(ref_f0) & (ref_conf > 0.32)
    cand_mask = np.isfinite(cand_f0) & (cand_conf > 0.32)
    duration = max(len(ref), len(cand)) / ref_sr
    if ref_mask.sum() < 2 or cand_mask.sum() < 2:
        return [
            {
                "start": 0.0,
                "end": duration,
                "shift_semitones": round(float(fallback_shift_semitones), 4),
            }
        ]

    segments: list[dict[str, float]] = []
    previous_shift = float(fallback_shift_semitones)
    for start in np.arange(0, duration, segment_seconds):
        end = min(duration, float(start + segment_seconds))
        segment_ref = ref_mask & (ref_t >= start) & (ref_t < end)
        if segment_ref.sum() >= 4:
            mapped_candidate = np.interp(
                ref_t[segment_ref],
                cand_t[cand_mask],
                cand_f0[cand_mask],
                left=np.nan,
                right=np.nan,
            )
            valid = np.isfinite(mapped_candidate) & (mapped_candidate > 0)
            if valid.sum() >= 4:
                cents = 1200 * np.log2(ref_f0[segment_ref][valid] / mapped_candidate[valid])
                cents = cents[np.abs(cents) < 900]
                raw_shift = float(np.median(cents) / 100) if cents.size else previous_shift
            else:
                raw_shift = previous_shift
        else:
            raw_shift = previous_shift

        raw_shift = max(
            fallback_shift_semitones - max_deviation_from_global,
            min(fallback_shift_semitones + max_deviation_from_global, raw_shift),
        )
        strengthened = fallback_shift_semitones + (
            raw_shift - fallback_shift_semitones
        ) * correction_strength
        smoothed = 0.55 * strengthened + 0.45 * previous_shift
        clipped = max(-3.0, min(3.0, smoothed))
        segments.append(
            {
                "start": round(float(start), 4),
                "end": round(float(end), 4),
                "shift_semitones": round(float(clipped), 4),
            }
        )
        previous_shift = clipped

    return segments


def compare_pitch_tracks(
    reference_wav: Path,
    candidate_wav: Path,
    time_ratio: float,
) -> dict[str, Any]:
    ref_sr, ref = _read_wav(reference_wav)
    cand_sr, cand = _read_wav(candidate_wav)
    if ref_sr != cand_sr:
        raise ValueError("Reference and candidate WAV files must have the same sample rate.")

    ref_t, ref_f0, ref_conf = _estimate_f0_track(ref, ref_sr)
    cand_t, cand_f0, cand_conf = _estimate_f0_track(cand, cand_sr)
    ref_mask = np.isfinite(ref_f0) & (ref_conf > 0.32)
    cand_mask = np.isfinite(cand_f0) & (cand_conf > 0.32)
    if cand_mask.sum() < 2 or ref_mask.sum() < 2:
        return {
            "paired_frames": 0,
            "median_abs_cents": None,
            "median_cents_reference_over_candidate": None,
            "paired_cents": [],
        }

    mapped_candidate = np.interp(
        ref_t / time_ratio,
        cand_t[cand_mask],
        cand_f0[cand_mask],
        left=np.nan,
        right=np.nan,
    )
    paired = ref_mask & np.isfinite(mapped_candidate)
    if paired.sum() == 0:
        return {
            "paired_frames": 0,
            "median_abs_cents": None,
            "median_cents_reference_over_candidate": None,
            "paired_cents": [],
        }

    cents = 1200 * np.log2(ref_f0[paired] / mapped_candidate[paired])
    compact_cents = [round(float(value), 3) for value in cents]
    return {
        "paired_frames": int(paired.sum()),
        "median_abs_cents": float(np.median(np.abs(cents))),
        "median_cents_reference_over_candidate": float(np.median(cents)),
        "p10_cents": float(np.percentile(cents, 10)),
        "p90_cents": float(np.percentile(cents, 90)),
        "paired_cents": compact_cents,
    }


def _decode_to_wav(input_path: Path, output_path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(input_path),
            "-ac",
            "1",
            "-ar",
            "48000",
            str(output_path),
        ],
        check=True,
    )


def _rubberband_tempo(
    source_wav: Path,
    output_wav: Path,
    tempo_factor: float,
    target_duration_seconds: float,
) -> None:
    tempo = max(0.25, min(4.0, tempo_factor))
    filter_graph = (
        f"rubberband=tempo={tempo}:pitch=1:pitchq=quality:formant=preserved,"
        f"atrim=0:{target_duration_seconds},apad=pad_dur={target_duration_seconds}"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source_wav),
            "-af",
            filter_graph,
            "-t",
            str(target_duration_seconds),
            "-ar",
            "48000",
            "-ac",
            "1",
            str(output_wav),
        ],
        check=True,
    )


def _render_pitchmap_tune(
    source_wav: Path,
    output_wav: Path,
    segment_shifts: list[dict[str, float]],
    target_duration_seconds: float,
) -> None:
    if not segment_shifts:
        _rubberband_tempo(source_wav, output_wav, 1, target_duration_seconds)
        return

    pitchmap_path = output_wav.with_suffix(".pitchmap.txt")
    _write_pitchmap(pitchmap_path, segment_shifts, sample_rate=48_000)
    subprocess.run(
        [
            "rubberband",
            "-q",
            "-3",
            "-F",
            "-D",
            str(target_duration_seconds),
            "--pitchmap",
            str(pitchmap_path),
            str(source_wav),
            str(output_wav),
        ],
        check=True,
    )


def _render_autotune_pitchmap(
    source_wav: Path,
    output_wav: Path,
    pitchmap: list[dict[str, float]],
    target_duration_seconds: float,
) -> None:
    pitchmap_path = output_wav.with_suffix(".autotune.pitchmap.txt")
    _write_autotune_pitchmap(pitchmap_path, pitchmap, sample_rate=48_000)
    subprocess.run(
        [
            "rubberband",
            "-q",
            "-3",
            "-F",
            "-D",
            str(target_duration_seconds),
            "--pitchmap",
            str(pitchmap_path),
            str(source_wav),
            str(output_wav),
        ],
        check=True,
    )


def _write_pitchmap(path: Path, segment_shifts: list[dict[str, float]], sample_rate: int) -> None:
    lines: list[str] = []
    previous_shift = float(segment_shifts[0]["shift_semitones"])
    lines.append(f"0 {previous_shift:.4f}")
    for segment in segment_shifts:
        start_frame = max(0, round(float(segment["start"]) * sample_rate))
        end_frame = max(start_frame + 1, round(float(segment["end"]) * sample_rate))
        shift = float(segment["shift_semitones"])
        ramp_frames = min(round(0.12 * sample_rate), max(1, (end_frame - start_frame) // 3))
        if start_frame > 0:
            lines.append(f"{max(0, start_frame - ramp_frames)} {previous_shift:.4f}")
        lines.append(f"{start_frame} {shift:.4f}")
        lines.append(f"{end_frame} {shift:.4f}")
        previous_shift = shift

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_autotune_pitchmap(
    path: Path,
    pitchmap: list[dict[str, float]],
    sample_rate: int,
) -> None:
    if not pitchmap:
        path.write_text("0 0\n", encoding="utf-8")
        return
    lines = [
        f"{max(0, round(float(item['time']) * sample_rate))} {float(item['shift_semitones']):.4f}"
        for item in pitchmap
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _normalize_key(key: str) -> str:
    clean = key.strip().replace("♯", "#").replace("♭", "b")
    if clean.lower() not in NOTE_TO_PC:
        raise ValueError(f"Unsupported key: {key}")
    return clean[0].upper() + clean[1:]


def _style_strength(style: str) -> float:
    return {"hard": 1.0, "medium": 0.82, "soft": 0.58}.get(style, 1.0)


def _median_abs(values: list[float]) -> float | None:
    if not values:
        return None
    return float(np.median(np.abs(np.array(values))))


def _percentile_abs(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    return float(np.percentile(np.abs(np.array(values)), percentile))


def _encode_m4a(input_wav: Path, output_m4a: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(input_wav),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_m4a),
        ],
        check=True,
    )


def _read_wav(path: Path) -> tuple[int, np.ndarray]:
    with wave.open(str(path), "rb") as wav:
        sample_rate = wav.getframerate()
        samples = wav.getnframes()
        data = wav.readframes(samples)
    audio = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768
    return sample_rate, audio


def _estimate_f0_track(
    audio: np.ndarray,
    sample_rate: int,
    frame_ms: int = 80,
    hop_ms: int = 20,
    fmin: int = 70,
    fmax: int = 800,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    frame_size = int(sample_rate * frame_ms / 1000)
    hop_size = int(sample_rate * hop_ms / 1000)
    min_lag = int(sample_rate / fmax)
    max_lag = int(sample_rate / fmin)
    window = np.hanning(frame_size).astype(np.float32)

    times: list[float] = []
    f0_values: list[float] = []
    confidences: list[float] = []
    for start in range(0, len(audio) - frame_size, hop_size):
        frame = audio[start : start + frame_size]
        rms = math.sqrt(float(np.mean(frame * frame)))
        center_time = (start + frame_size / 2) / sample_rate
        if rms < 0.012:
            times.append(center_time)
            f0_values.append(float("nan"))
            confidences.append(0)
            continue

        centered = (frame - float(frame.mean())) * window
        autocorr = correlate(centered, centered, mode="full", method="fft")[len(centered) - 1 :]
        if autocorr[0] <= 1e-8:
            times.append(center_time)
            f0_values.append(float("nan"))
            confidences.append(0)
            continue

        best_lag = int(np.argmax(autocorr[min_lag:max_lag])) + min_lag
        confidence = float(autocorr[best_lag] / autocorr[0])
        if confidence < 0.28:
            pitch = float("nan")
        else:
            refined_lag = float(best_lag)
            if 1 <= best_lag < len(autocorr) - 1:
                denominator = (
                    autocorr[best_lag - 1] - 2 * autocorr[best_lag] + autocorr[best_lag + 1]
                )
                if abs(float(denominator)) > 1e-12:
                    refined_lag = best_lag + 0.5 * (
                        autocorr[best_lag - 1] - autocorr[best_lag + 1]
                    ) / denominator
            pitch = sample_rate / refined_lag

        times.append(center_time)
        f0_values.append(float(pitch))
        confidences.append(confidence)

    return np.array(times), np.array(f0_values), np.array(confidences)
