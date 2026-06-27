from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.storage import sanitize_filename
from app.schemas import AutoTuneResponse, ReferenceTuneResponse
from app.services.reference_tuning import autotune_to_scale, tune_to_reference


router = APIRouter(prefix="/tuning", tags=["tuning"])


@router.post("/reference", response_model=ReferenceTuneResponse)
def tune_reference_audio(
    reference: UploadFile = File(...),
    source: UploadFile = File(...),
    pitch_shift_semitones: float | None = Form(default=None),
) -> ReferenceTuneResponse:
    settings = get_settings()
    root = settings.storage_dir / "reference_tuning"
    upload_dir = root / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    reference_path = upload_dir / f"reference_{sanitize_filename(reference.filename or 'reference.m4a')}"
    source_path = upload_dir / f"source_{sanitize_filename(source.filename or 'source.m4a')}"
    reference_path.write_bytes(reference.file.read())
    source_path.write_bytes(source.file.read())

    try:
        result = tune_to_reference(
            reference_path=reference_path,
            source_path=source_path,
            output_root=root,
            manual_pitch_shift_semitones=pitch_shift_semitones,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Reference tuning failed: {exc}") from exc

    return ReferenceTuneResponse(
        run_id=result.run_id,
        reference_filename=reference.filename or reference_path.name,
        source_filename=source.filename or source_path.name,
        tuned_wav_url=f"/tuning/results/{result.run_id}/tuned.wav",
        tuned_m4a_url=f"/tuning/results/{result.run_id}/tuned.m4a",
        output_duration_seconds=result.output_duration_seconds,
        tempo_factor=result.tempo_factor,
        pitch_shift_semitones=result.pitch_shift_semitones,
        pitch_factor=result.pitch_factor,
        metrics={key: _strip_large_metrics(value) for key, value in result.metrics.items()},
        notes=result.notes,
    )


@router.post("/autotune", response_model=AutoTuneResponse)
def autotune_audio(
    source: UploadFile = File(...),
    key: str = Form(default="C"),
    scale: str = Form(default="minor"),
    style: str = Form(default="hard"),
    strength: float | None = Form(default=None),
) -> AutoTuneResponse:
    settings = get_settings()
    root = settings.storage_dir / "reference_tuning"
    upload_dir = root / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    source_path = upload_dir / f"autotune_{sanitize_filename(source.filename or 'source.m4a')}"
    source_path.write_bytes(source.file.read())

    try:
        result = autotune_to_scale(
            source_path=source_path,
            output_root=root,
            key=key,
            scale=scale,
            style=style,
            strength=strength,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Auto-Tune failed: {exc}") from exc

    return AutoTuneResponse(
        run_id=result.run_id,
        source_filename=source.filename or source_path.name,
        tuned_wav_url=f"/tuning/results/{result.run_id}/tuned.wav",
        tuned_m4a_url=f"/tuning/results/{result.run_id}/tuned.m4a",
        output_duration_seconds=result.output_duration_seconds,
        key=result.key,
        scale=result.scale,
        style=result.style,
        strength=result.strength,
        metrics={key: _strip_large_metrics(value) for key, value in result.metrics.items()},
        notes=result.notes,
    )


@router.get("/results/{run_id}/{filename}")
def download_tuning_result(run_id: str, filename: str) -> FileResponse:
    if filename not in {"tuned.wav", "tuned.m4a", "analysis.json"}:
        raise HTTPException(status_code=404, detail="Result file not found")
    path = get_settings().storage_dir / "reference_tuning" / run_id / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Result file not found")
    return FileResponse(path)


def _strip_large_metrics(value):
    if isinstance(value, dict) and "paired_cents" in value:
        compact = dict(value)
        compact["paired_cents_sample"] = compact.pop("paired_cents")[:32]
        return compact
    return value
