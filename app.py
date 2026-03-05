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
            if p.exists():
                zf.write(p, arcname=p.name)
    return Path(tmp.name)


async def generate(
    niche: str,
    mode: str,
    topic: str,
    script_text: str,
    script_file: str | None,
    progress=gr.Progress(),
):
    """Async generator: drives the full pipeline and yields UI updates.

    Yields 5-tuple: (status_box, output_col, gallery, mp4_out, zip_out)

    First yield always resets outputs (hides output_col, clears status).
    Final yield on success reveals output_col and populates gallery/downloads.
    Raises gr.Error on full pipeline failure; calls gr.Warning on partial failure.
    """
    # --- Reset: hide output section, clear status ---
    yield gr.update(value=""), gr.update(visible=False), None, None, None

    # --- Resolve script for manual mode ---
    script = resolve_script(mode, script_text, script_file)

    if mode == "Manual":
        if not script:
            raise gr.Error(
                "Manual mode requires a script in the textarea or an uploaded .txt file."
            )
        job = PipelineJob(niche=niche, script=script)
    else:
        stripped_topic = topic.strip() if topic else ""
        if not stripped_topic:
            raise gr.Error("Auto mode requires a topic.")
        job = PipelineJob(niche=niche, topic=stripped_topic)

    # --- Async/thread bridge: run sync pipeline in worker thread ---
    # PipelineRunner.run() calls asyncio.run() internally.
    # run_in_executor gives it a clean OS thread with no running event loop,
    # avoiding "RuntimeError: This event loop is already running".
    status_queue: asyncio.Queue[str] = asyncio.Queue()
    loop = asyncio.get_event_loop()

    def on_progress(slide_index: int, total: int, stage: str) -> None:
        if slide_index >= 0 and stage == "fetching_assets":
            msg = f"Fetching slide {slide_index + 1}/{total} assets..."
            loop.call_soon_threadsafe(status_queue.put_nowait, msg)
        elif slide_index == -1 and stage == "compositing":
            loop.call_soon_threadsafe(status_queue.put_nowait, "Compositing video...")
        elif slide_index == -1 and stage == "complete":
            loop.call_soon_threadsafe(status_queue.put_nowait, "__DONE__")

    future = loop.run_in_executor(_executor, _runner.run, job, on_progress)

    # --- Drain status queue while pipeline runs ---
    while not future.done():
        try:
            msg = status_queue.get_nowait()
            if msg != "__DONE__":
                yield gr.update(value=msg), gr.update(visible=False), None, None, None
        except asyncio.QueueEmpty:
            await asyncio.sleep(0.1)

    result: RunnerResult = await future

    pr = result.pipeline_result

    # --- Full pipeline failure ---
    if not pr.success:
        raise gr.Error(f"Pipeline failed: {pr.error_message or 'unknown error'}")

    # --- Partial failure warning ---
    failed = result.slides_attempted - result.slides_succeeded
    if failed > 0:
        gr.Warning(
            f"{failed} slides failed — {result.slides_succeeded} slides included in output."
        )
        status_text = f"Done with warnings: {failed} slides failed"
    else:
        status_text = "Generation complete!"

    # --- Build outputs ---
    gallery_images = [str(p) for p in pr.slide_paths]
    mp4_path = str(pr.video_path) if pr.video_path else None
    zip_path = str(build_zip(pr.slide_paths)) if pr.slide_paths else None

    yield (
        gr.update(value=status_text),
        gr.update(visible=True),
        gallery_images,
        mp4_path,
        zip_path,
    )


# ---------------------------------------------------------------------------
# Gradio Blocks layout
# ---------------------------------------------------------------------------

with gr.Blocks() as demo:
    gr.Markdown("# TikTok/Reels Video Generator")

    with gr.Row():
        niche_dd = gr.Dropdown(
            choices=NICHE_CHOICES,
            value=NICHE_CHOICES[0] if NICHE_CHOICES else None,
            label="Niche",
        )

    mode_radio = gr.Radio(["Auto", "Manual"], value="Auto", label="Mode")

    with gr.Column(visible=True) as auto_col:
        topic_box = gr.Textbox(label="Topic", placeholder="e.g. tu duy tang truong")

    with gr.Column(visible=False) as manual_col:
        script_box = gr.Textbox(
            label="Script", lines=10, placeholder="Paste Vietnamese script here..."
        )
        script_upload = gr.File(file_types=[".txt"], label="Or upload .txt")

    def switch_mode(m: str):
        return gr.update(visible=m == "Auto"), gr.update(visible=m == "Manual")

    mode_radio.change(switch_mode, inputs=mode_radio, outputs=[auto_col, manual_col])

    generate_btn = gr.Button("Generate", variant="primary")
    status_box = gr.Textbox(label="Status", interactive=False)

    with gr.Column(visible=False) as output_col:
        gallery = gr.Gallery(label="Slide Preview", type="filepath", columns=3)
        with gr.Row():
            mp4_out = gr.File(label="Download MP4", interactive=False)
            zip_out = gr.File(label="Download ZIP", interactive=False)

    generate_btn.click(
        fn=generate,
        inputs=[niche_dd, mode_radio, topic_box, script_box, script_upload],
        outputs=[status_box, output_col, gallery, mp4_out, zip_out],
    )

demo.queue()

if __name__ == "__main__":
    demo.launch(allowed_paths=[str(AppConfig.outputs_dir)])
