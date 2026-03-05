"""Unit tests for pipeline.models — Slide, SlideAssets, PipelineJob, PipelineResult."""
import pytest
from pathlib import Path

from pipeline.models import Slide, SlideAssets, PipelineJob, PipelineResult


def test_slide_instantiates_with_defaults():
    """Slide(index=0, text='hello') instantiates; slide.image_path is None."""
    slide = Slide(index=0, text="hello")
    assert slide.image_path is None


def test_slide_assets_instantiates():
    """SlideAssets instantiates with all required fields."""
    assets = SlideAssets(
        slide_index=0,
        image_path=Path("a.jpg"),
        audio_path=Path("a.mp3"),
        duration_seconds=3.5,
    )
    assert assets.slide_index == 0


def test_pipeline_job_instantiates_with_topic():
    """PipelineJob(niche='selfhelp', topic='health') instantiates; job_id is UUID string; slides is []."""
    job = PipelineJob(niche="selfhelp", topic="health")
    assert job.job_id  # non-empty
    assert isinstance(job.job_id, str)
    assert len(job.job_id) > 0
    assert job.slides == []


def test_pipeline_job_raises_without_topic_or_script():
    """PipelineJob(niche='selfhelp') raises ValueError when neither topic nor script is provided."""
    with pytest.raises(ValueError):
        PipelineJob(niche="selfhelp")


def test_pipeline_job_model_dump_json_serializable():
    """PipelineJob.model_dump(mode='json') returns a JSON-serializable dict (no Path objects)."""
    import json
    job = PipelineJob(niche="selfhelp", topic="t")
    data = job.model_dump(mode="json")
    # Should not raise — all values must be JSON-serializable
    serialized = json.dumps(data)
    assert isinstance(serialized, str)


def test_pipeline_result_instantiates():
    """PipelineResult(job_id='x', output_dir=Path('out'), success=True) instantiates; slide_paths is []."""
    result = PipelineResult(job_id="x", output_dir=Path("out"), success=True)
    assert result.slide_paths == []
