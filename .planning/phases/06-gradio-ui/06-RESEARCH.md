# Phase 6: Gradio UI - Research

**Researched:** 2026-03-05
**Domain:** Gradio 6.8.0 Blocks UI, async/sync event loop bridging, file downloads, progress tracking
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- Radio buttons ("Auto / Manual") above the input area — not tabs, not all-fields-visible
- Auto mode shows: topic text input only
- Manual mode shows: script textarea + file upload button (both visible simultaneously)
- File upload populates nothing automatically — textarea content takes priority over uploaded file if both are present
- Niche dropdown uses raw keys: tien_hiep, ngon_tinh, selfhelp (no friendly display name)
- No client-side validation before Generate — backend error surfaces via Gradio's error mechanism
- gr.Progress bar + a status text area (gr.Textbox or gr.Markdown) below it
- Status text updates: "Fetching slide N/M assets...", "Compositing video...", "Generation complete!", "Done with warnings: N slides failed"
- Status text and progress bar reset (cleared) when Generate is clicked
- demo.queue() handles concurrency — no manual button disabling
- Gallery appears all at once when PipelineRunner.run() returns — not streaming slide-by-slide
- Layout order: gallery first, then download buttons below
- Output section hidden on page load — visible only after a run completes
- Output cleared when user clicks Generate again — always shows latest run only
- Partial success: gr.Warning() banner — "N slides failed — M slides included in output."
- Full pipeline failure: gr.Error() raised — Gradio red error modal, no gallery or downloads shown
- Status text: "Generation complete!" (all ok) vs "Done with warnings: N slides failed" (partial)

### Claude's Discretion

- Concurrency bridge: how to call PipelineRunner.run() (which uses asyncio.run() internally) from inside a Gradio async callback — use ThreadPoolExecutor or run_in_executor to avoid event loop conflicts
- Exact gr.* component choices (gr.Radio, gr.Dropdown, gr.Textbox, gr.Gallery, gr.File, etc.)
- app.py internal structure (single demo block, or helper functions)
- Whether app.py uses gr.Blocks or gr.Interface

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| SCRP-02 | User can paste a pre-written script directly into the Gradio UI (manual mode) | gr.Textbox(lines=10, label="Script") in manual mode; textarea content takes priority over uploaded file |
| SCRP-03 | User can upload a .txt script file via Gradio UI (manual mode) | gr.File(file_types=[".txt"]) in manual mode; read file content as str, fall back if textarea is non-empty |
| UI-01 | Niche selector dropdown (tien_hiep, ngon_tinh, selfhelp) | gr.Dropdown(choices=list(AppConfig.niches.keys())) — raw keys, no labels |
| UI-02 | Topic text input field for auto mode | gr.Textbox(label="Topic") visible only in Auto mode via gr.Column(visible=...) |
| UI-03 | Script text area and .txt file upload for manual mode | gr.Textbox(lines=10) + gr.File(file_types=[".txt"]) in manual mode column |
| UI-04 | Generate button with real-time progress bar showing per-slide status | gr.Button + gr.Progress() parameter + gr.Textbox status — requires generator-style callback with yield |
| UI-05 | Slide image gallery preview visible before downloading | gr.Gallery(type="filepath") populated from RunnerResult.pipeline_result.slide_paths |
| UI-06 | Download button for the final MP4 file | gr.File(value=video_path, interactive=False) after run completes |
| UI-07 | Download button for ZIP archive of all slide PNGs | gr.File(value=zip_path, interactive=False) — ZIP built in-process with zipfile module |
</phase_requirements>

## Summary

Gradio 6.8.0 is the current release (confirmed via PyPI as of 2026-03-05). The core APIs for this phase — `gr.Progress`, `demo.queue()`, `gr.Gallery`, `gr.File`, `gr.Blocks`, and visibility toggling — are all stable in this version with no breaking changes from the 5.x to 6.x transition that affect the planned feature set. The Gallery component received a bug fix in 6.4.0 (Gallery upload after population) and 6.6.0 (Gallery fullscreen/preview bugs), confirming it is actively maintained.

The most critical discovery for this phase is the **asyncio conflict**: Gradio runs sync callback functions via `anyio.to_thread.run_sync()` internally. This means when a Gradio event listener (sync or async) invokes `PipelineRunner.run()`, which calls `asyncio.run()` internally, a `RuntimeError: This event loop is already running` will be raised — because anyio has already established an event loop in the calling context. The confirmed solution is to define the Gradio callback as an `async def`, then invoke `PipelineRunner.run()` via `asyncio.get_event_loop().run_in_executor(None, runner.run, job, cb)` or equivalently with `concurrent.futures.ThreadPoolExecutor`. This runs the runner in a worker thread with its own clean asyncio context, bypassing the conflict. The `gr.Progress` callback also works correctly when called from inside such a worker thread because it uses `LocalContext` (thread-local storage) to locate the queue.

The progress-plus-yield pattern requires the Gradio callback to be a generator (`yield` instead of `return`). Gradio 6.x handles both sync generators and async generators; either works with `demo.queue()`. The gallery + downloads output section should use `gr.Column(visible=False)` initially, then be revealed via `gr.Column(visible=True)` in the same generator yield that returns final output values.

**Primary recommendation:** Use `gr.Blocks` with a single `with gr.Blocks() as demo:` block. Implement the Generate callback as an `async def` generator that yields progress updates, delegates `PipelineRunner.run()` to a `ThreadPoolExecutor` worker, then yields final output. Use `demo.queue()` (no extra args needed) for concurrency.

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| gradio | 6.8.0 | Web UI framework | Project requirement; current latest release |
| zipfile | stdlib | ZIP archive creation | No install needed; handles slide PNG packaging |
| concurrent.futures | stdlib | ThreadPoolExecutor for sync/async bridge | Python stdlib; clean thread isolation |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncio | stdlib | Event loop management | Wrapping run_in_executor call in async callback |
| pathlib | stdlib | Path manipulation | Building file paths returned to gr.File |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ThreadPoolExecutor + run_in_executor | nest_asyncio | nest_asyncio patches the event loop globally — fragile for production; executor pattern is clean and thread-safe |
| gr.Blocks | gr.Interface | gr.Interface lacks conditional visibility and fine layout control required by the spec |
| gr.File (download) | gr.DownloadButton | gr.File with interactive=False renders as a download link; gr.DownloadButton also works but less widely documented for dynamic paths |

**Installation:**
```bash
uv add gradio
# or equivalently (uv is the project package manager):
uv pip install "gradio>=6.8,<7"
```

## Architecture Patterns

### Recommended Project Structure
```
tiktok-pipeline/
├── app.py                  # Gradio entry point (new, project root)
├── pipeline/               # Existing pipeline code — untouched
│   ├── runner.py           # PipelineRunner.run() — called from app.py
│   ├── models.py           # PipelineJob — constructed per Generate click
│   └── config.py           # AppConfig.niches — populates dropdown
└── tests/
    └── unit/
        └── test_app.py     # New: unit tests for app.py helper functions
```

### Pattern 1: gr.Blocks with Conditional Visibility

**What:** Components placed in `gr.Column(visible=False)` are hidden until toggled via `gr.update(visible=True)` or by returning a new `gr.Column(visible=True)` from an event handler.
**When to use:** Mode switching (Auto/Manual input columns), hiding output section until generation completes.

```python
# Source: https://www.gradio.app/docs/gradio/column (visible parameter)
with gr.Blocks() as demo:
    with gr.Column(visible=True) as auto_col:
        topic = gr.Textbox(label="Topic")
    with gr.Column(visible=False) as manual_col:
        script_text = gr.Textbox(label="Script", lines=10)
        script_file = gr.File(file_types=[".txt"], label="Upload .txt")

    def switch_mode(mode):
        return gr.update(visible=mode == "Auto"), gr.update(visible=mode == "Manual")

    mode = gr.Radio(["Auto", "Manual"], value="Auto", label="Mode")
    mode.change(switch_mode, inputs=mode, outputs=[auto_col, manual_col])
```

### Pattern 2: Generator Callback with gr.Progress for Real-Time Updates

**What:** A generator function (using `yield`) sends intermediate values back to the frontend on each yield. `gr.Progress()` added as a default parameter gives access to the progress bar.
**When to use:** Per-slide progress updates during the pipeline run.

```python
# Source: https://raw.githubusercontent.com/gradio-app/gradio/main/guides/04_additional-features/05_progress-bars.md
import gradio as gr

async def generate(niche, mode, topic, script_text, script_file, progress=gr.Progress()):
    # Reset outputs at start
    yield gr.update(value=""), gr.update(visible=False), None, None, None

    progress(0, desc="Starting...")

    # ... build job, set up callback ...
    loop = asyncio.get_event_loop()
    # Run sync pipeline in thread — avoids asyncio.run() conflict
    future = loop.run_in_executor(None, runner.run, job, on_progress_cb)

    # Poll for progress updates while pipeline runs
    result = await future

    # Yield final outputs
    yield status_text, gr.update(visible=True), gallery_images, mp4_file, zip_file
```

### Pattern 3: asyncio Event Loop Bridge (Sync Pipeline in Async Callback)

**What:** Gradio runs sync event handlers via `anyio.to_thread.run_sync()` internally. `PipelineRunner.run()` calls `asyncio.run()`, which raises `RuntimeError` if an event loop is already running. Running the pipeline in a `ThreadPoolExecutor` gives it its own OS thread with no pre-existing event loop.
**When to use:** Any Gradio callback that wraps `PipelineRunner.run()`.

```python
# Source: Verified via Gradio blocks.py source — anyio.to_thread.run_sync() is used for sync fns
import asyncio
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(max_workers=4)

async def generate_callback(...):
    loop = asyncio.get_event_loop()
    # runner.run() is sync and calls asyncio.run() internally.
    # run_in_executor gives it a clean thread with no running event loop.
    result: RunnerResult = await loop.run_in_executor(
        _executor, runner.run, job, on_progress
    )
```

**Key constraint:** The `on_progress` callback passed to `runner.run()` will be called from the worker thread. It must only call `gr.Progress()` methods (which use thread-local context via `LocalContext`) — not yield or touch Gradio outputs directly. Status text updates must happen via a separate mechanism (e.g., a `threading.Event` + queue, or `asyncio.Queue` fed from the worker and drained in the async generator).

### Pattern 4: gr.Error and gr.Warning for Failure Feedback

```python
# Source: https://raw.githubusercontent.com/gradio-app/gradio/main/guides/04_additional-features/04_alerts.md
import gradio as gr

# Full failure — halts execution, shows red modal
raise gr.Error("Pipeline failed: compositor crashed")

# Partial failure — shows warning banner, execution continues
gr.Warning(f"{failed_count} slides failed — {succeeded_count} slides included in output.")
```

### Pattern 5: ZIP Creation from slide_paths

```python
# Source: Python stdlib zipfile documentation
import zipfile
import tempfile
from pathlib import Path

def build_zip(slide_paths: list[Path]) -> Path:
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in slide_paths:
            zf.write(path, arcname=path.name)
    return Path(tmp.name)
```

**Note:** The returned ZIP path must be in the current working directory, `allowed_paths`, or `tempfile.gettempdir()` for Gradio to serve it. Using `tempfile.NamedTemporaryFile` satisfies the `gettempdir()` requirement automatically.

### Anti-Patterns to Avoid

- **Calling asyncio.run() from a Gradio callback directly:** Raises `RuntimeError: This event loop is already running`. Gradio runs sync functions via `anyio.to_thread.run_sync()` which creates an event loop context. Always bridge via `run_in_executor`.
- **Module-level mutable state for job outputs:** Two concurrent users will overwrite each other. All output variables must be local to each callback invocation.
- **Calling gr.Progress() from the ThreadPoolExecutor thread as the sole update mechanism:** `gr.Progress` uses `LocalContext` (thread-local), which IS set correctly when Gradio calls your async function. When you spawn a sub-thread via `run_in_executor`, the `LocalContext` is inherited by the worker thread (anyio propagates context vars). However, verify this behavior by testing — if LocalContext is NOT propagated, pass the progress bar calls through a queue instead.
- **Returning a list for a single-output component:** Gradio raises an error. Single-output event handlers must return the value directly, not as a one-element list.
- **Using gr.Interface instead of gr.Blocks:** `gr.Interface` does not support conditional component visibility or fine-grained layout control.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| File serving to browser | Custom HTTP endpoint | gr.File(value=path, interactive=False) | Gradio handles file caching, URL generation, and security automatically |
| Image grid display | HTML table with img tags | gr.Gallery(type="filepath") | Handles preview, fullscreen, download buttons natively |
| Progress percentage display | Custom JS polling | gr.Progress() parameter + generator yield | Built into Gradio queue — no polling needed |
| Error modal display | Custom HTML/JS alert | raise gr.Error("msg") | Gradio renders standard red modal; gr.Warning for non-fatal |
| Concurrent request queuing | asyncio.Queue / threading.Semaphore | demo.queue() | Gradio's built-in queue handles fairness, backpressure, and SSE |
| ZIP file HTTP response | FastAPI route | zipfile stdlib + gr.File | Gradio serves any file path returned from a function |

**Key insight:** Gradio's component model handles all file serving security — files outside allowed paths are blocked automatically. Use `tempfile.gettempdir()` for ZIP output to ensure it lands in a Gradio-accessible location without extra configuration.

## Common Pitfalls

### Pitfall 1: asyncio.run() inside Gradio Callback Raises RuntimeError
**What goes wrong:** `PipelineRunner.run()` calls `asyncio.run()` internally. When invoked from a Gradio event listener, Gradio has already established an event loop (via anyio/uvicorn). `asyncio.run()` raises `RuntimeError: This event loop is already running`.
**Why it happens:** Verified in Gradio 6.x source: sync functions are dispatched via `anyio.to_thread.run_sync()`, which runs inside the event loop. `asyncio.run()` cannot create a new loop when one is already running.
**How to avoid:** Make the Gradio callback `async def`. Await `loop.run_in_executor(executor, runner.run, job, cb)` — this gives the runner a thread with no running loop.
**Warning signs:** `RuntimeError: This event loop is already running` in the Gradio server log. Alternatively, `RuntimeError: Cannot run the event loop while another loop is running`.

### Pitfall 2: LocalContext Not Propagated to Worker Thread
**What goes wrong:** `gr.Progress()` callback, called from the `ThreadPoolExecutor` worker thread, silently does nothing because `LocalContext.blocks` is `None` in the worker thread.
**Why it happens:** Python `contextvars.ContextVar` values are inherited by threads only when using `asyncio.get_event_loop().run_in_executor()` in Python 3.7+ (context is copied automatically). However, the `on_progress` callback passed to `runner.run()` is a plain function — verify LocalContext is available in it.
**How to avoid:** Do not pass `gr.Progress` instance directly into the worker thread. Instead, maintain a separate status mechanism: use an `asyncio.Queue` fed by the worker thread's `on_progress` callback (via `loop.call_soon_threadsafe`), and drain the queue in the async generator between yields.
**Warning signs:** Progress bar never updates during generation, though generation eventually completes.

### Pitfall 3: gr.File Path Security Rejection
**What goes wrong:** Returning a `Path` object for a video or ZIP file that lives in `outputs/YYYY-MM-DD/<niche>/<job-id>/` — Gradio rejects it with a security error unless the path is in the CWD, `allowed_paths`, or `tempfile.gettempdir()`.
**Why it happens:** Gradio's file security policy (documented in file-access guide) only serves files from the CWD, tempdir, or explicitly allowed paths.
**How to avoid:** Either (a) launch with `allowed_paths=[str(AppConfig.outputs_dir)]`, or (b) copy outputs to tempdir before returning. Option (a) is simpler and keeps the output path intact.
**Warning signs:** `gr.Error` about file access, or browser shows a broken download link.

### Pitfall 4: Output Section Flicker on Repeated Runs
**What goes wrong:** Gallery from a previous run briefly appears before being cleared when the user clicks Generate again.
**Why it happens:** Generator callbacks yield values sequentially — if the first yield doesn't clear the gallery and hide the output column, old values persist until the new run finishes.
**How to avoid:** First `yield` in the generator must reset: clear status text, hide output column, and reset gallery/file components to `None`.
**Warning signs:** During a second run, gallery shows stale slide images from the first run.

### Pitfall 5: Textarea vs File Upload Priority Logic
**What goes wrong:** User fills in textarea AND uploads a file; the file content is used instead of the textarea.
**Why it happens:** Developer checks file path first, ignoring the textarea.
**How to avoid:** In the callback, check `script_text.strip()` first; only fall back to reading `script_file` if textarea is empty.
**Warning signs:** Unexpected script content in output when both fields are populated.

## Code Examples

### Complete app.py Skeleton

```python
# Source: Verified against Gradio 6.8.0 source and official guides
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

NICHE_CHOICES = list(AppConfig.niches.keys())


def _build_zip(slide_paths: list[Path]) -> Path:
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in slide_paths:
            zf.write(p, arcname=p.name)
    return Path(tmp.name)


async def generate(
    niche: str,
    mode: str,
    topic: str,
    script_text: str,
    script_file,
    progress=gr.Progress(),
):
    # Reset outputs — hide output section, clear status
    yield (
        gr.update(value="Starting..."),  # status
        gr.update(visible=False),        # output_col
        None,                            # gallery
        None,                            # mp4_file
        None,                            # zip_file
    )

    # Resolve script content
    if mode == "Manual":
        content = script_text.strip()
        if not content and script_file is not None:
            content = Path(script_file).read_text(encoding="utf-8")
        if not content:
            raise gr.Error("Manual mode requires a script in the textarea or an uploaded .txt file.")
        job = PipelineJob(niche=niche, script=content)
    else:
        if not topic.strip():
            raise gr.Error("Auto mode requires a topic.")
        job = PipelineJob(niche=niche, topic=topic.strip())

    # Shared state for progress updates from worker thread
    status_queue: asyncio.Queue[str] = asyncio.Queue()
    loop = asyncio.get_event_loop()
    total_slides = [0]  # mutable container for closure

    def on_progress(slide_index: int, total: int, stage: str) -> None:
        total_slides[0] = total
        if slide_index == -1:
            if stage == "compositing":
                loop.call_soon_threadsafe(status_queue.put_nowait, "Compositing video...")
            elif stage == "complete":
                loop.call_soon_threadsafe(status_queue.put_nowait, "__DONE__")
        elif stage == "fetching_assets":
            msg = f"Fetching slide {slide_index + 1}/{total} assets..."
            loop.call_soon_threadsafe(status_queue.put_nowait, msg)
            loop.call_soon_threadsafe(
                lambda: progress((slide_index + 1, total), desc=msg)
            )

    future = loop.run_in_executor(_executor, _runner.run, job, on_progress)

    # Drain status updates while pipeline runs
    while not future.done():
        try:
            msg = status_queue.get_nowait()
            if msg != "__DONE__":
                yield (gr.update(value=msg), gr.update(visible=False), None, None, None)
        except asyncio.QueueEmpty:
            await asyncio.sleep(0.1)

    result: RunnerResult = await future

    pr = result.pipeline_result
    if not pr.success:
        raise gr.Error(f"Pipeline failed: {pr.error_message or 'unknown error'}")

    failed = result.slides_attempted - result.slides_succeeded
    if failed > 0:
        gr.Warning(f"{failed} slides failed — {result.slides_succeeded} slides included in output.")
        status_text = f"Done with warnings: {failed} slides failed"
    else:
        status_text = "Generation complete!"

    gallery_images = [str(p) for p in pr.slide_paths]
    mp4_path = str(pr.video_path) if pr.video_path else None
    zip_path = str(_build_zip(pr.slide_paths)) if pr.slide_paths else None

    yield (
        gr.update(value=status_text),
        gr.update(visible=True),
        gallery_images,
        mp4_path,
        zip_path,
    )


with gr.Blocks() as demo:
    gr.Markdown("# TikTok/Reels Video Generator")

    with gr.Row():
        niche_dd = gr.Dropdown(choices=NICHE_CHOICES, value=NICHE_CHOICES[0], label="Niche")

    mode_radio = gr.Radio(["Auto", "Manual"], value="Auto", label="Mode")

    with gr.Column(visible=True) as auto_col:
        topic_box = gr.Textbox(label="Topic", placeholder="e.g. tu duy tang truong")

    with gr.Column(visible=False) as manual_col:
        script_box = gr.Textbox(label="Script", lines=10, placeholder="Paste Vietnamese script here...")
        script_upload = gr.File(file_types=[".txt"], label="Or upload .txt")

    def switch_mode(m):
        return gr.update(visible=m == "Auto"), gr.update(visible=m == "Manual")

    mode_radio.change(switch_mode, inputs=mode_radio, outputs=[auto_col, manual_col])

    generate_btn = gr.Button("Generate", variant="primary")

    status_box = gr.Textbox(label="Status", interactive=False)
    progress_bar = gr.Progress()  # attached via function signature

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
```

### gr.Progress Direct Call Pattern

```python
# Source: gradio/helpers.py Progress class + progress-bars guide
# progress(float) — 0.0 to 1.0
progress(0, desc="Starting...")
progress(0.5, desc="Halfway...")
progress(1.0, desc="Done")

# progress(tuple[int, int]) — (current, total)
progress((slide_index + 1, total_slides), desc=f"Slide {slide_index + 1}/{total_slides}")
```

### Hiding/Showing Output Section

```python
# Source: https://www.gradio.app/guides/controlling-layout (Visibility section)
# In a generator callback, yield gr.update() for the Column:
yield ..., gr.update(visible=False), ...   # hide on start
yield ..., gr.update(visible=True), ...    # show on completion
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `demo.queue()` required explicit call to enable queuing | `demo.queue()` still required but now has sane defaults | Gradio 4.x+ | Call `demo.queue()` before `demo.launch()` — no args needed for basic concurrency |
| `concurrency_count` on `demo.queue()` | `concurrency_limit` on individual `.click()` handlers | Gradio 4.0 | Set `concurrency_limit=None` on `generate_btn.click()` for unlimited parallel jobs (queue is per-fn now) |
| `gr.update(visible=...)` returns | Direct component constructor in return | Both supported | Both styles work; `gr.update()` is lighter |
| Sync generator functions | Async generator functions | Gradio 3.x+ | Both work; async is required here due to `await run_in_executor` |

**Deprecated/outdated:**
- `concurrency_count` on `Blocks.queue()`: replaced by per-listener `concurrency_limit` parameter on `.click()` et al.
- `gr.Interface` for complex layouts: use `gr.Blocks` for any UI with conditional visibility.

## Open Questions

1. **LocalContext propagation into ThreadPoolExecutor workers**
   - What we know: Python `contextvars` are copied to threads spawned by `asyncio.run_in_executor`. Gradio's `LocalContext` uses `contextvars.ContextVar`. So `gr.Progress` SHOULD work from the worker thread.
   - What's unclear: Whether anyio's event loop copies `ContextVar` state the same way as `asyncio`. The `on_progress` callback calling `progress(...)` directly from the thread might work, but has not been empirically tested on this version.
   - Recommendation: In Wave 0, add a smoke test that verifies `gr.Progress` updates are received when called from a `ThreadPoolExecutor` worker. If they fail, use the `asyncio.Queue` + `loop.call_soon_threadsafe` pattern shown in the skeleton above for all status updates.

2. **ZipFile temp path cleanup**
   - What we know: `tempfile.NamedTemporaryFile(delete=False)` leaves files on disk. Gradio's `delete_cache` parameter on `Blocks()` can auto-delete served files.
   - What's unclear: Whether Gradio will serve the tempfile ZIP path without extra `allowed_paths` configuration, given the file is in `tempfile.gettempdir()`.
   - Recommendation: Verify in Wave 0 test — confirm `gr.File` can serve a path from `tempfile.gettempdir()`. If not, add `tempfile.gettempdir()` to `allowed_paths` in `demo.launch()`.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 7.4+ with pytest-asyncio |
| Config file | `pytest.ini` (exists — `asyncio_mode = auto`) |
| Quick run command | `.venv/bin/python3 -m pytest tests/unit/test_app.py -x -q` |
| Full suite command | `.venv/bin/python3 -m pytest tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SCRP-02 | Textarea content used as script when non-empty | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_script_from_textarea -x` | Wave 0 |
| SCRP-03 | File content read when textarea is empty | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_script_from_file -x` | Wave 0 |
| SCRP-03 | Textarea content takes priority over file | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_textarea_priority_over_file -x` | Wave 0 |
| UI-01 | Niche dropdown choices match AppConfig.niches keys | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_niche_choices -x` | Wave 0 |
| UI-04 | Generate callback yields progress updates | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_generate_progress -x` | Wave 0 |
| UI-05 | Gallery receives slide_paths after success | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_gallery_populated -x` | Wave 0 |
| UI-06 | MP4 path returned after success | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_mp4_download -x` | Wave 0 |
| UI-07 | ZIP file created from slide_paths | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_zip_created -x` | Wave 0 |
| UI-04 | Two simultaneous calls don't share state | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_concurrent_isolation -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python3 -m pytest tests/unit/test_app.py -x -q`
- **Per wave merge:** `.venv/bin/python3 -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/unit/test_app.py` — covers all UI-* and SCRP-02/03 requirements listed above
- [ ] Add `gradio>=6.8,<7` to `requirements.txt`

## Sources

### Primary (HIGH confidence)
- Gradio 6.8.0 PyPI — version confirmed via `curl https://pypi.org/pypi/gradio/json`
- `gradio/blocks.py` source — `anyio.to_thread.run_sync()` for sync callbacks; `iscoroutinefunction` check; `run_in_executor` pattern
- `gradio/helpers.py` source — `Progress` class implementation, `LocalContext` usage, thread-local callback mechanism
- `gradio/queueing.py` source — `demo.queue()` behavior, progress update polling interval
- Official Gradio guide: `guides/04_additional-features/05_progress-bars.md` — `gr.Progress()` parameter pattern
- Official Gradio guide: `guides/04_additional-features/01_queuing.md` — `concurrency_limit` per listener
- Official Gradio guide: `guides/04_additional-features/04_alerts.md` — `gr.Error()`, `gr.Warning()`
- Official Gradio guide: `guides/04_additional-features/08_file-access.md` — file serving security, `allowed_paths`, tempdir
- Official Gradio guide: `guides/04_additional-features/02_streaming-outputs.md` — generator/yield pattern
- Official Gradio guide: `guides/03_building-with-blocks/02_controlling-layout.md` — `visible` parameter, `gr.update(visible=...)`
- Gradio CHANGELOG — verified 6.4.0–6.8.0 for Gallery and File component fixes

### Secondary (MEDIUM confidence)
- `gradio/gallery.py` source — `Gallery.__init__` parameter list, `type="filepath"` support
- `gradio/components/file.py` source — `File.__init__` parameter list, `interactive=False` behavior

### Tertiary (LOW confidence)
- None

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — version confirmed via PyPI; library usage confirmed via official guides and source
- Architecture: HIGH — async/sync bridge pattern verified in Gradio blocks.py source code
- Pitfalls: HIGH (asyncio conflict) / MEDIUM (LocalContext propagation) — asyncio conflict confirmed via source; LocalContext propagation needs empirical validation
- Validation: HIGH — pytest infrastructure already exists; test names are speculative but patterns established from prior phases

**Research date:** 2026-03-05
**Valid until:** 2026-04-05 (Gradio releases frequently; recheck version before starting if >2 weeks elapsed)
