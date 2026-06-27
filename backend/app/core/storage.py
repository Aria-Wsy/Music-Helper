from pathlib import Path
from shutil import copyfileobj

from fastapi import UploadFile

from app.core.config import get_settings


def project_storage_dir(project_id: str) -> Path:
    settings = get_settings()
    path = settings.storage_dir / project_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def sanitize_filename(filename: str) -> str:
    clean = "".join(ch if ch.isalnum() or ch in {".", "_", "-"} else "_" for ch in filename)
    return clean.strip("._") or "upload.bin"


def save_upload(project_id: str, upload: UploadFile, prefix: str) -> Path:
    directory = project_storage_dir(project_id)
    filename = f"{prefix}_{sanitize_filename(upload.filename or 'upload.bin')}"
    path = directory / filename
    with path.open("wb") as handle:
        copyfileobj(upload.file, handle)
    return path
