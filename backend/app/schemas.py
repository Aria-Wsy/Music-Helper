from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.db.models import AssetKind, JobStatus, ProjectStatus


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    brief: str = ""
    target_duration_sec: float | None = Field(default=None, gt=0, le=600)


class ProjectOut(BaseModel):
    id: str
    title: str
    brief: str
    target_duration_sec: float | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CuePointIn(BaseModel):
    timestamp_ms: int = Field(ge=0)
    label: str = Field(default="hit", max_length=80)
    weight: int = Field(default=3, ge=1, le=5)


class CuePointOut(CuePointIn):
    id: str
    project_id: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AssetOut(BaseModel):
    id: str
    project_id: str
    kind: AssetKind
    filename: str
    content_type: str | None
    storage_path: str
    duration_seconds: float | None
    metadata_json: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkflowRequest(BaseModel):
    brief: str = ""
    music_prompt: str = ""
    correction_style: Literal["natural", "polished", "hard_tune"] = "natural"
    preferred_music_provider: Literal["elevenlabs", "aimi", "mureka", "mubert", "stability"] = (
        "elevenlabs"
    )
    vocal_asset_id: str | None = None
    midi_asset_id: str | None = None
    cue_points: list[CuePointIn] = Field(default_factory=list)
    force_instrumental: bool = True


class WorkflowResponse(BaseModel):
    project_id: str
    agent_run_id: str
    music_plan_id: str
    vocal_tune_job_id: str | None
    render_version_id: str
    status: JobStatus
    orchestration: dict[str, Any]


class TimelineOut(BaseModel):
    tempo_bpm: float
    frame_rate: float
    sections: list[dict[str, Any]]
    hit_events: list[dict[str, Any]]


class JobsOut(BaseModel):
    music_plans: list[dict[str, Any]]
    vocal_tune_jobs: list[dict[str, Any]]
    render_versions: list[dict[str, Any]]
    agent_runs: list[dict[str, Any]]


class ProviderHealthOut(BaseModel):
    provider: str
    configured: bool
    role: str
    recommendation: str


class ReferenceTuneResponse(BaseModel):
    run_id: str
    reference_filename: str
    source_filename: str
    tuned_wav_url: str
    tuned_m4a_url: str
    output_duration_seconds: float
    tempo_factor: float
    pitch_shift_semitones: float
    pitch_factor: float
    metrics: dict[str, Any]
    notes: list[str]


class AutoTuneResponse(BaseModel):
    run_id: str
    source_filename: str
    tuned_wav_url: str
    tuned_m4a_url: str
    output_duration_seconds: float
    key: str
    scale: str
    style: str
    strength: float
    metrics: dict[str, Any]
    notes: list[str]
