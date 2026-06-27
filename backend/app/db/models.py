import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uuid_str() -> str:
    return str(uuid.uuid4())


class ProjectStatus(str, enum.Enum):
    draft = "draft"
    processing = "processing"
    ready = "ready"
    failed = "failed"


class AssetKind(str, enum.Enum):
    video = "video"
    vocal = "vocal"
    midi = "midi"
    generated_music = "generated_music"
    tuned_vocal = "tuned_vocal"
    final_mix = "final_mix"
    stem = "stem"


class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    mock = "mock"


class ProviderName(str, enum.Enum):
    deepseek = "deepseek"
    elevenlabs = "elevenlabs"
    aimi = "aimi"
    audioshake = "audioshake"
    mureka = "mureka"
    mubert = "mubert"
    stability = "stability"
    cyanite = "cyanite"
    local = "local"


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    title: Mapped[str] = mapped_column(String(160))
    brief: Mapped[str] = mapped_column(Text, default="")
    target_duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[ProjectStatus] = mapped_column(
        Enum(ProjectStatus), default=ProjectStatus.draft, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    assets: Mapped[list["Asset"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    cue_points: Mapped[list["CuePoint"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="CuePoint.timestamp_ms"
    )
    music_plans: Mapped[list["MusicPlan"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    vocal_tune_jobs: Mapped[list["VocalTuneJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    render_versions: Mapped[list["RenderVersion"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    api_usage: Mapped[list["ApiUsage"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[AssetKind] = mapped_column(Enum(AssetKind), nullable=False)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    storage_path: Mapped[str] = mapped_column(String(600))
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="assets")


class CuePoint(Base):
    __tablename__ = "cue_points"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    timestamp_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(80), default="hit")
    weight: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="cue_points")


class MusicPlan(Base):
    __tablename__ = "music_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    provider_preference: Mapped[str] = mapped_column(String(80), default="elevenlabs")
    prompt: Mapped[str] = mapped_column(Text, default="")
    tempo_bpm: Mapped[float] = mapped_column(Float, default=120.0)
    key: Mapped[str] = mapped_column(String(16), default="C minor")
    structure_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    provider_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="music_plans")


class VocalTuneJob(Base):
    __tablename__ = "vocal_tune_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    vocal_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    midi_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    correction_style: Mapped[str] = mapped_column(String(60), default="natural")
    pitch_envelope_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    provider_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    output_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="vocal_tune_jobs")


class RenderVersion(Base):
    __tablename__ = "render_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    music_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tuned_vocal_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    output_asset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    loudness_lufs: Mapped[float] = mapped_column(Float, default=-14.0)
    notes_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="render_versions")


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    agent_name: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(100))
    input_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    output_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project | None] = relationship(back_populates="agent_runs")


class ApiUsage(Base):
    __tablename__ = "api_usage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    provider: Mapped[ProviderName] = mapped_column(Enum(ProviderName), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(160))
    request_units: Mapped[float] = mapped_column(Float, default=0.0)
    response_units: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.queued)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project | None] = relationship(back_populates="api_usage")
