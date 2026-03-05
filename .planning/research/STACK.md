# Stack Research

**Domain:** Automated short-form video pipeline (Python, Vietnamese TTS, FFmpeg, Gradio)
**Researched:** 2026-03-05
**Confidence:** HIGH (all versions verified against PyPI JSON API; network access confirmed)

---

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.12.x | Runtime | Installed on the target system; asyncio, concurrent.futures, and all required libraries support 3.12. Do not downgrade. |
| FFmpeg (system) | 6.1.2 | Video/audio composition | Already installed on the target system. Invoked via `subprocess.run` — do NOT use the unmaintained `ffmpeg-python` PyPI wrapper (last release 2019). |
| `google-genai` | 1.66.0 | Gemini API script generation | The **new, unified Google GenAI SDK** (released 2026-03-04). Replaces `google-generativeai` which is now explicitly marked deprecated in its own description. Requires Python >=3.10. |
| `edge-tts` | 7.2.7 | Vietnamese voiceover (vi-VN-HoaiMyNeural, vi-VN-NamMinhNeural) | Free, no API key, actively maintained (last release 2025-12-12). Built on asyncio — callers must use `asyncio.run()` or `await`. Produces MP3/OGG that FFmpeg ingests directly. |
| `gradio` | 6.8.0 | Web UI with progress tracking, file upload, download | Current major series (6.x), released 2026-02-27. Requires Python >=3.10. Use `gr.Progress` for real-time progress and `gr.File` for MP4/ZIP download. Queue must be enabled for long-running jobs. |
| `watchdog` | 6.0.0 | Watched-folder batch mode | Industry standard for filesystem event monitoring in Python. Use `Observer` + `FileSystemEventHandler`. Stable; released 2025. |
| `httpx` | 0.28.1 | HTTP client for Pexels API and Pollinations.ai | Async-native (`httpx.AsyncClient`), supports connection pooling. Replacement for `requests` in async contexts. Use for all external API calls — Pexels, Pollinations.ai. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `Pillow` | 12.1.1 | Image manipulation — resize to 1080x1920, overlay text | Every slide. Already installed on the system. Used before handing image to FFmpeg. |
| `aiofiles` | 25.1.0 | Async file I/O | Writing audio/image files inside async pipeline steps without blocking the event loop. |
| `pydantic` | 2.12.5 | Config and job model validation | Validate niche config, slide data structures, and pipeline job inputs. V2 API only — do not use V1 patterns. |
| `python-dotenv` | 1.2.2 | Environment variable management | Load `PEXELS_API_KEY` and `GEMINI_API_KEY` from `.env` file. |
| `loguru` | 0.7.3 | Structured logging | Drop-in replacement for stdlib `logging`. Essential for tracing 20+ concurrent jobs — use `logger.bind(job_id=...)` to tag per-video log lines. |
| `diskcache` | 5.6.3 | Persistent disk-backed cache | Cache Pexels image URLs and Pollinations image bytes by prompt hash. Avoids re-fetching on retry. Thread-safe. Alternative to `functools.lru_cache` for multi-process/restart persistence. |
| `tqdm` | 4.67.3 | CLI progress bars | Used in `--cli` mode only. Do not import in Gradio path — use `gr.Progress` there. |
| `python-ffmpeg` | 2.0.12 | **OPTIONAL**: structured FFmpeg subprocess API | Provides both sync and async wrappers over FFmpeg subprocess. Only adopt if raw `subprocess.run` becomes unwieldy for complex filter graphs. Not required for initial build. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `pytest` + `pytest-asyncio` | Unit and async tests | `edge-tts` and `httpx.AsyncClient` calls need `pytest-asyncio` with `asyncio_mode = "auto"` |
| `black` | Code formatter | Default settings; run before commit |
| `ruff` | Linter | Faster than flake8; catches async anti-patterns |

---

## Installation

```bash
# Create venv (recommended — system has no pip-managed packages yet)
python3 -m venv .venv
source .venv/bin/activate

# Core pipeline
pip install \
  google-genai==1.66.0 \
  edge-tts==7.2.7 \
  gradio==6.8.0 \
  httpx==0.28.1 \
  watchdog==6.0.0 \
  Pillow==12.1.1 \
  aiofiles==25.1.0 \
  pydantic==2.12.5 \
  python-dotenv==1.2.2 \
  loguru==0.7.3 \
  diskcache==5.6.3 \
  tqdm==4.67.3

# Dev dependencies
pip install pytest pytest-asyncio black ruff
```

FFmpeg is already installed at the system level (`ffmpeg 6.1.2`). Do not install any `ffmpeg-*` PyPI wrapper as the primary FFmpeg interface.

---

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| `subprocess.run` (direct FFmpeg) | `ffmpeg-python` (0.2.0) | Never. Last release was 2019-07-06. Unmaintained. |
| `subprocess.run` (direct FFmpeg) | `python-ffmpeg` (2.0.12) | Adopt only if filter graph complexity grows beyond 50+ argument strings. Last release 2024-04-15; maintained but adds a dependency for moderate gain. |
| `subprocess.run` (direct FFmpeg) | `moviepy` (2.2.1) | Never for this pipeline. MoviePy 2.x abstracts away FFmpeg control that you need (precise codec flags, stream mapping, audio mix). Use direct subprocess. |
| `google-genai` | `google-generativeai` | Never. Explicitly deprecated as of December 2025. PyPI description reads "Deprecated." |
| `httpx.AsyncClient` | `aiohttp` | `aiohttp` is fine, but `httpx` has a cleaner API, drop-in sync/async symmetry, and no separate session management ceremony. Choose one; do not mix both. |
| `diskcache` | `joblib.Memory` | `joblib` works if the pipeline is purely synchronous. `diskcache` is preferred because it is process-safe and survives restarts — better for a batch pipeline running overnight. |
| `watchdog` | polling (`os.scandir` loop with `time.sleep`) | Polling is acceptable for very simple watched-folder needs, but `watchdog` uses OS-level inotify on Linux (zero CPU when idle) and is already the standard tool for this. |
| Pexels via `httpx` (direct REST) | `pexels-api` PyPI package | `pexels-api` (last release 2019-08-04) is abandoned. Hit the Pexels v1 REST API directly with `httpx`. |
| Pollinations.ai via `httpx` | `pollinations` PyPI (4.5.1) | The `pollinations` package depends on `pyee` (event emitter) and wraps a simple HTTP endpoint. The overhead is not justified; a one-line `httpx.get()` is clearer and has no extra deps. |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `ffmpeg-python` | Last release July 2019. Unmaintained for 6+ years. Will break on modern FFmpeg filter syntax. | `subprocess.run(["ffmpeg", ...], check=True)` directly |
| `google-generativeai` | Explicitly deprecated by Google as of December 2025. Its own PyPI description says "Deprecated." | `google-genai` (1.66.0) |
| `moviepy` | Version 2.x is actively developed but abstracts the FFmpeg flags you need to control codec, bitrate, stream mapping, and audio mixing for TikTok-spec output. Debug cost is high when it fights you. | Direct FFmpeg subprocess |
| `aiohttp` | Nothing wrong with it, but mixing `aiohttp` and `httpx` in the same codebase creates inconsistency. Choose `httpx` and stay with it. | `httpx.AsyncClient` |
| `pexels-api` | Abandoned in 2019; uses `requests` (sync). Does not support async. | `httpx.AsyncClient` against `https://api.pexels.com/v1/search` |
| `requests` | Sync-only. Fine as a one-off, but the pipeline is async. Using `requests` inside an async function blocks the event loop. | `httpx` (supports both sync and async APIs) |
| Gradio `demo.launch(share=True)` | Exposes the UI publicly via Gradio's relay server — a security and reliability concern for internal production tooling. | `demo.launch(server_name="0.0.0.0", server_port=7860)` on the local network |

---

## Stack Patterns by Variant

**FFmpeg invocation pattern — use this:**
```python
import subprocess, shlex

def run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y"] + args
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{result.stderr}")
```
Build argument lists programmatically. Log the full command at DEBUG level before every call. Never use `shell=True`.

**edge-tts async pattern — the only correct way:**
```python
import edge_tts, asyncio

async def generate_voice(text: str, voice: str, output_path: str) -> None:
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)

# In sync context:
asyncio.run(generate_voice(text, "vi-VN-HoaiMyNeural", "/tmp/slide_01.mp3"))
```
`edge-tts` is async-only. If called from inside Gradio's event handler (which itself may be async), `await` directly — do not nest `asyncio.run()` inside a running loop.

**Gradio progress + long-running job pattern:**
```python
import gradio as gr

def build_video(niche: str, topic: str, progress=gr.Progress(track_tqdm=True)):
    progress(0, desc="Generating script...")
    # ... pipeline steps ...
    progress(0.5, desc="Composing video...")
    return output_path

demo = gr.Interface(fn=build_video, ...)
demo.queue()  # REQUIRED for progress tracking
demo.launch(server_name="0.0.0.0", server_port=7860)
```
`demo.queue()` must be called before `launch()` — without it, `gr.Progress` silently does nothing and long jobs time out.

**If the pipeline runs > 60 slides concurrently (future scale):**
- Use `concurrent.futures.ThreadPoolExecutor` for FFmpeg subprocess calls (CPU-bound via the system process, not the GIL)
- Use `asyncio.gather()` for TTS and image fetch calls (I/O-bound)
- Do NOT use `asyncio.gather()` for FFmpeg — it spawns OS processes; threads handle that better

---

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| `gradio 6.8.0` | Python >=3.10 | Confirmed. Python 3.12.7 on the system satisfies this. |
| `google-genai 1.66.0` | Python >=3.10 | Confirmed. Uses `asyncio` natively; sync wrappers available. |
| `edge-tts 7.2.7` | Python >=3.7 | Async (`asyncio`). Compatible with 3.12. |
| `pydantic 2.12.5` | Python >=3.8 | V2 API only. Do not use `pydantic.BaseModel` V1 patterns (`@validator`, `class Config`). Use `@field_validator` and `model_config`. |
| `Pillow 12.1.1` | Python >=3.9 | Already installed. Works with 3.12. |
| `httpx 0.28.1` | Python >=3.8 | Async client requires `async with httpx.AsyncClient() as client`. Do not instantiate client at module level without a context manager. |
| `watchdog 6.0.0` | Python >=3.9 | Uses `inotify` on Linux — zero-overhead when idle. |
| `diskcache 5.6.3` | Python >=3 | Thread and multiprocess safe. Store cache dir inside project root: `./cache/`. |

---

## Pollinations.ai Specifics (No Official SDK)

Pollinations.ai provides a free, keyless image generation endpoint. The API is HTTP GET only:

```
https://image.pollinations.ai/prompt/{url_encoded_prompt}?width=1080&height=1920&model=flux&nologo=true
```

No authentication, no rate-limit headers are documented. Community-reported behavior: the endpoint is rate-limited loosely — bursting 10+ requests simultaneously causes 503 errors. Safe pattern: generate images sequentially per-job, not in parallel batches. Cache aggressively (by prompt hash) using `diskcache` so reruns never re-request the same image.

---

## Sources

- PyPI JSON API (`https://pypi.org/pypi/{package}/json`) — version and upload-date data for all packages listed. Accessed 2026-03-05. **HIGH confidence.**
- System environment (`python3 --version`, `ffmpeg -version`) — confirmed Python 3.12.7 and FFmpeg 6.1.2 installed. **HIGH confidence.**
- `google-generativeai` deprecation notice — confirmed from its own PyPI description field: "With Gemini 2.0, we took the chance to create a single unified SDK…[Deprecated]." **HIGH confidence.**
- Pollinations.ai rate limit behavior — **LOW confidence** (no official documentation found; based on community-reported patterns and endpoint structure). Validate during Phase 1 implementation.
- Gradio queue requirement for `gr.Progress` — **MEDIUM confidence** (from training data and Gradio changelog patterns; official docs not directly accessible). Validate during Phase 2 Gradio implementation.

---

*Stack research for: TikTok/Reels automated video pipeline (Vietnamese content)*
*Researched: 2026-03-05*
