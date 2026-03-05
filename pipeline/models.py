"""Pydantic v2 data models for the TikTok/Reels video pipeline."""
from __future__ import annotations

import datetime
import uuid
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class Slide(BaseModel):
    index: int
    text: str
    image_path: Optional[Path] = None
    audio_path: Optional[Path] = None
    duration_seconds: Optional[float] = None


class SlideAssets(BaseModel):
    slide_index: int
    image_path: Path
    audio_path: Path
    duration_seconds: float


class PipelineJob(BaseModel):
    job_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    niche: str
    topic: Optional[str] = None
    script: Optional[str] = None
    slides: list[Slide] = Field(default_factory=list)
    created_at: datetime.datetime = Field(
        default_factory=datetime.datetime.utcnow
    )

    @model_validator(mode="after")
    def require_topic_or_script(self) -> "PipelineJob":
        if not self.topic and not self.script:
            raise ValueError("Either topic or script must be provided")
        return self


class PipelineResult(BaseModel):
    job_id: str
    output_dir: Path
    video_path: Optional[Path] = None
    slide_paths: list[Path] = Field(default_factory=list)
    success: bool
    error_message: Optional[str] = None
    slides_attempted: int = 0
    slides_succeeded: int = 0
