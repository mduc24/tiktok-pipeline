from __future__ import annotations

import asyncio
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gradio as gr

from pipeline.config import AppConfig
from pipeline.models import PipelineJob
from pipeline.runner import PipelineRunner, RunnerResult

_executor = ThreadPoolExecutor(max_workers=4)
_runner = PipelineRunner()

NICHE_CHOICES: list[str] = list(AppConfig.niches.keys())


def resolve_script(mode: str, script_text: str, script_file: str | None) -> str:
    """Return script content for manual mode.

    Priority: textarea content > uploaded file > empty string.
    Caller is responsible for raising gr.Error if returned string is empty.
    """
    if mode != "Manual":
        return ""
    stripped = script_text.strip() if script_text else ""
    if stripped:
        return stripped
    if script_file is not None:
        return Path(script_file).read_text(encoding="utf-8")
    return ""


def build_zip(slide_paths: list[Path]) -> Path:
    """Create a ZIP archive of slide PNGs in the system tempdir.

    Returns Path to the ZIP file. Uses NamedTemporaryFile(delete=False) so Gradio
    can serve the path after the function returns. File lands in tempfile.gettempdir()
    which Gradio serves without additional allowed_paths configuration.
    """
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in slide_paths:
            zf.write(p, arcname=p.name)
    return Path(tmp.name)
