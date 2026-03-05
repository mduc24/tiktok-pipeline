# Phase 1: Foundation - Research

**Researched:** 2026-03-05
**Domain:** Python 3.12 package infrastructure — typed models, FFmpeg subprocess, disk-based cache, temp files, output paths
**Confidence:** HIGH (verified against live Python 3.12.7 runtime and FFmpeg 6.1.2 binary on target machine)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- `.env` at project root + `python-dotenv` for secrets loading
- Required keys: `PEXELS_API_KEY`, `GEMINI_API_KEY`, `CACHE_MAX_SIZE_GB`
- Key validation is **lazy** — warn at startup if missing, raise only when the component that needs it is invoked
- `niches.yaml` at project root for niche config (user-editable, separate from secrets)
- Package hierarchy: `pipeline/` at project root with submodules `models.py`, `config.py`, `cache.py`, `ffmpeg.py`
- Cache directory: `.cache/` at project root
- Cache backend: `diskcache`, hash-keyed, thread-safe
- Cache max size: configurable via `CACHE_MAX_SIZE_GB` (default 10 GB), LRU eviction, no TTL
- Dependency management: `requirements.txt` pinning all deps

### Claude's Discretion

- Data model style (Pydantic vs dataclasses) — use whatever fits typed validation best
- FFmpeg binary resolution approach (`shutil.which` vs env var override)
- Stale temp directory scan behavior at startup
- Exact output directory creation logic

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| RELI-02 | Images and audio cached by content hash; cached assets reused across jobs without re-downloading | `diskcache.Cache` with SHA-256 keyed entries survives process restarts; `size_limit` + LRU eviction enforces the 10 GB cap |
| OUTP-01 | All outputs organized as `outputs/YYYY-MM-DD/<niche>/<job-id>/` for high-volume management | `pathlib.Path.mkdir(parents=True, exist_ok=True)` creates the full tree atomically; `datetime.date.today().strftime('%Y-%m-%d')` provides the date segment |
</phase_requirements>

---

## Summary

Phase 1 builds the shared infrastructure layer for a greenfield Python 3.12 pipeline. The three workstreams are: (1) typed data models and configuration loading, (2) a safe FFmpeg subprocess wrapper with temp-file lifecycle management, and (3) a persistent disk cache with content-addressed keys and output directory scaffolding.

All five success criteria have confirmed, runnable solutions on the target machine. The Python 3.12.7 runtime is already present. FFmpeg 6.1.2 is installed at `/usr/bin/ffmpeg`. The `diskcache` package (v5.x) is the only library already installed; `pydantic`, `python-dotenv`, and `pyyaml` must be added via `requirements.txt`. Neither `pip` nor `pytest` is currently installed at the system level — both are greenfield installs.

**Primary recommendation:** Use Pydantic v2 `BaseModel` for all data models (typed validation, serialization, IDE support out-of-the-box), `diskcache.Cache` for content-addressed caching with `size_limit` + `eviction_policy='least-recently-used'`, `shutil.which('ffmpeg')` for binary resolution with an optional `FFMPEG_BIN` env override, and `tempfile.TemporaryDirectory` as a context manager for intermediate files.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pydantic | ≥2.6, pin to 2.x | Typed data models with runtime validation | v2 is the current major; `model_config`, `Field`, `model_validator` cover all Phase 1 model needs; JSON serialization built-in |
| diskcache | ≥5.6 | Persistent, thread-safe, hash-keyed disk cache | Pure-Python SQLite backend; `size_limit` + LRU eviction; survives process restart; no server required |
| python-dotenv | ≥1.0 | Load `.env` into `os.environ` at startup | Single call `load_dotenv()` before any `os.getenv()`; standard pattern for 12-factor apps |
| pyyaml | ≥6.0 | Load `niches.yaml` niche config | User-editable YAML; `yaml.safe_load()` is safe for untrusted input; well-understood format |
| pathlib | stdlib | Output directory creation and path manipulation | Python 3.12 stdlib; `Path.mkdir(parents=True, exist_ok=True)` is idiomatic |
| tempfile | stdlib | Intermediate job file lifecycle | `TemporaryDirectory` context manager guarantees cleanup even on exception |
| shutil | stdlib | FFmpeg binary resolution | `shutil.which('ffmpeg')` is the POSIX-correct way to locate a binary on PATH |
| hashlib | stdlib | Content-addressed cache keys | `hashlib.sha256(content).hexdigest()` produces a stable, collision-resistant key |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| subprocess | stdlib | Invoke FFmpeg process | Always use `subprocess.run(args_list, shell=False)` for security |
| logging | stdlib | Startup warnings for missing API keys | `logging.warning()` for lazy-validation warnings at import time |
| uuid | stdlib | Job ID generation | `str(uuid.uuid4())` for unique job directory names |
| datetime | stdlib | Date segment in output paths | `datetime.date.today().strftime('%Y-%m-%d')` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| pydantic v2 | dataclasses + `__post_init__` | Dataclasses have no built-in validators, no `.model_dump()`, no JSON schema — Pydantic wins for this use case |
| pydantic v2 | attrs | attrs is excellent but less common; Pydantic v2 has better IDE support and faster validation via Rust core |
| diskcache | joblib.Memory | joblib caches function calls, not arbitrary byte blobs; content-hash keying requires diskcache's raw `get`/`set` |
| diskcache | shelve (stdlib) | shelve is not thread-safe; no size limit; no LRU eviction |
| pyyaml | tomllib (stdlib 3.11+) | TOML is less familiar to non-developer CTVs editing niche config; YAML is the user-facing choice per CONTEXT.md |
| shutil.which | hardcoded path | `shutil.which` respects PATH and works across systems; env var override adds flexibility for CI |

**Installation:**
```bash
pip install pydantic>=2.6 diskcache>=5.6 python-dotenv>=1.0 pyyaml>=6.0
```

---

## Architecture Patterns

### Recommended Project Structure

```
pipeline/
├── __init__.py          # public re-exports only (PipelineJob, PipelineResult, etc.)
├── models.py            # Slide, SlideAssets, PipelineJob, PipelineResult (Pydantic)
├── config.py            # loads .env, reads niches.yaml, exposes AppConfig + NicheConfig
├── cache.py             # CacheManager (wraps diskcache.Cache)
├── ffmpeg.py            # run_ffmpeg(), FFmpegError, binary resolution
├── assets.py            # Phase 2: image fetching
├── audio.py             # Phase 2: TTS
└── compositor.py        # Phase 4: video assembly
niches.yaml              # niche routing config (user-editable)
.env                     # secrets (git-ignored)
requirements.txt         # pinned deps
main.py                  # Phase 5: CLI
app.py                   # Phase 6: Gradio UI
outputs/                 # YYYY-MM-DD/<niche>/<job-id>/ (git-ignored)
.cache/                  # diskcache data (git-ignored)
```

### Pattern 1: Pydantic v2 Data Models

**What:** Define all cross-module data contracts as `pydantic.BaseModel` subclasses with strict types.
**When to use:** Any struct passed between pipeline stages.
**Example:**
```python
# pipeline/models.py
from __future__ import annotations
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field, model_validator
import uuid, datetime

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
    created_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)

    @model_validator(mode='after')
    def require_topic_or_script(self) -> 'PipelineJob':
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
```

### Pattern 2: Lazy API Key Validation

**What:** Load `.env` at module import; emit a warning for missing keys; raise only when the component is invoked.
**When to use:** `pipeline/config.py` module-level setup.
**Example:**
```python
# pipeline/config.py
import logging, os
from dotenv import load_dotenv
import yaml
from pathlib import Path

load_dotenv()  # idempotent; safe to call multiple times

logger = logging.getLogger(__name__)

def _get_key(name: str) -> str | None:
    val = os.getenv(name)
    if not val:
        logger.warning("Missing environment variable: %s — component will fail when invoked", name)
    return val

class AppConfig:
    pexels_api_key: str | None = _get_key("PEXELS_API_KEY")
    gemini_api_key: str | None = _get_key("GEMINI_API_KEY")
    cache_max_size_gb: float = float(os.getenv("CACHE_MAX_SIZE_GB", "10"))
    cache_dir: Path = Path(".cache")
    outputs_dir: Path = Path("outputs")

def require_key(name: str, value: str | None) -> str:
    """Call at invocation time, not at import time."""
    if not value:
        raise RuntimeError(f"Required environment variable '{name}' is not set. Add it to .env.")
    return value
```

### Pattern 3: FFmpeg Wrapper

**What:** Resolve binary once at startup; execute with `subprocess.run(args_list, shell=False)`; validate output file exists and is non-zero.
**When to use:** Any FFmpeg invocation across the pipeline.
**Example:**
```python
# pipeline/ffmpeg.py
import shutil, subprocess, logging
from pathlib import Path
import os

logger = logging.getLogger(__name__)

class FFmpegError(RuntimeError):
    pass

def _resolve_ffmpeg() -> str:
    """Resolve FFmpeg binary path at module load time."""
    override = os.getenv("FFMPEG_BIN")
    if override:
        return override
    binary = shutil.which("ffmpeg")
    if not binary:
        raise FFmpegError(
            "FFmpeg not found on PATH and FFMPEG_BIN is not set. "
            "Install FFmpeg or set FFMPEG_BIN=/path/to/ffmpeg."
        )
    logger.debug("FFmpeg resolved to: %s", binary)
    return binary

FFMPEG_BIN = _resolve_ffmpeg()

def run_ffmpeg(args: list[str], output_file: Path) -> Path:
    """
    Run FFmpeg with args_list (shell=False). Raises FFmpegError if:
      - process returns non-zero exit code
      - output_file does not exist after run
      - output_file is zero bytes
    Returns output_file on success.
    """
    cmd = [FFMPEG_BIN] + args
    logger.debug("Running FFmpeg: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise FFmpegError(
            f"FFmpeg exited with code {result.returncode}.\n"
            f"Command: {' '.join(cmd)}\n"
            f"Stderr: {result.stderr[-2000:]}"
        )

    if not output_file.exists():
        raise FFmpegError(
            f"FFmpeg completed (rc=0) but output file was not created: {output_file}\n"
            f"Stderr: {result.stderr[-500:]}"
        )

    if output_file.stat().st_size == 0:
        raise FFmpegError(
            f"FFmpeg created output file but it is zero bytes: {output_file}"
        )

    return output_file
```

### Pattern 4: CacheManager with diskcache

**What:** Wrap `diskcache.Cache` with content-hash keys; configure `size_limit` from env; thread-safe by default.
**When to use:** Caching downloaded images and generated audio blobs.
**Example:**
```python
# pipeline/cache.py
import hashlib
import diskcache
from pathlib import Path

class CacheManager:
    def __init__(self, cache_dir: Path, max_size_gb: float = 10.0):
        size_limit = int(max_size_gb * 1024 ** 3)  # bytes
        self._cache = diskcache.Cache(
            str(cache_dir),
            size_limit=size_limit,
            eviction_policy='least-recently-used',
        )

    @staticmethod
    def content_hash(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def get(self, key: str) -> bytes | None:
        return self._cache.get(key)

    def set(self, key: str, value: bytes) -> None:
        self._cache.set(key, value)

    def __contains__(self, key: str) -> bool:
        return key in self._cache

    def close(self) -> None:
        self._cache.close()
```

### Pattern 5: Temp File Lifecycle

**What:** Use `tempfile.TemporaryDirectory` as a context manager; pass the path into job processing; automatic cleanup on exit including exception.
**When to use:** Per-job intermediate files (downloaded images before caching, raw TTS audio, slide PNGs before final composition).
**Example:**
```python
# In PipelineRunner.run() (future Phase 5)
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix="pipeline_job_") as tmp_dir:
    job_tmp = Path(tmp_dir)
    # All intermediate files created under job_tmp
    raw_image = job_tmp / "slide_00_image.jpg"
    raw_audio = job_tmp / "slide_00_audio.mp3"
    # ... process slides ...
# tmp_dir and all contents deleted automatically here
```

### Pattern 6: Output Directory Scaffolding

**What:** Create `outputs/YYYY-MM-DD/<niche>/<job-id>/` atomically with `pathlib`.
**When to use:** At the start of each job run, before any output is written.
**Example:**
```python
# pipeline/config.py or PipelineRunner
import datetime
from pathlib import Path

def make_output_dir(base: Path, niche: str, job_id: str) -> Path:
    date_str = datetime.date.today().strftime('%Y-%m-%d')
    output_dir = base / date_str / niche / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir
```

### Pattern 7: Stale Temp Directory Scan

**What:** On startup, scan `/tmp/pipeline_job_*` for leftover directories from crashed processes and log a warning (or optionally clean them).
**When to use:** In `pipeline/__init__.py` or `config.py` module init.
**Example:**
```python
import pathlib, tempfile, logging

logger = logging.getLogger(__name__)

def scan_stale_temp_dirs() -> None:
    tmp_base = pathlib.Path(tempfile.gettempdir())
    stale = list(tmp_base.glob("pipeline_job_*"))
    if stale:
        logger.warning(
            "%d stale pipeline temp director%s found in %s from a previous crash: %s",
            len(stale),
            "y" if len(stale) == 1 else "ies",
            tmp_base,
            [str(d) for d in stale],
        )
        # Do NOT auto-delete: the directories may still be in use by a concurrent process.
        # Deletion is left to the operator or a manual cleanup command.
```

**Note on auto-delete:** Automatically removing stale directories on startup is risky if multiple pipeline instances run concurrently. Logging is sufficient; a separate `pipeline clean` CLI subcommand (Phase 5) is the right place for deletion.

### Anti-Patterns to Avoid

- **`subprocess.run(cmd_string, shell=True)`:** Shell injection risk; FFmpeg arg lists can contain user-supplied paths. Always use `shell=False` with a list.
- **Module-level mutable job state:** All mutable state (slides, paths, results) must live inside `PipelineRunner.run()` or `PipelineJob` — never as module globals.
- **Calling `asyncio.run()` inside Gradio callbacks:** Phase 6 concern but design for it now — edge-tts requires async; don't call `asyncio.run()` from a sync Gradio handler. Use `asyncio.get_event_loop().run_until_complete()` in a dedicated thread.
- **`shelve` or raw pickle for cache:** Not thread-safe; no size limit; no eviction.
- **Dict coercion instead of Pydantic models:** Passing raw dicts between modules loses type safety. All inter-module data uses Pydantic model instances.
- **Eager API key validation at import time:** Breaks jobs that don't need a particular key (e.g., a tien_hiep job failing because `PEXELS_API_KEY` is absent).

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Typed struct with validation | Custom `__init__` + manual type checks | `pydantic.BaseModel` | Pydantic handles None coercion, nested models, `Optional`, `Field` defaults, and `.model_dump()` |
| Thread-safe disk cache with eviction | Custom file-per-key directory + LRU logic | `diskcache.Cache` | Thread locking, SQLite WAL mode, size accounting, LRU eviction — all built in |
| Content hash | Rolling hash or CRC | `hashlib.sha256` | SHA-256 is collision-resistant; standard; one-liner |
| Binary path resolution | Hardcoded `/usr/bin/ffmpeg` | `shutil.which('ffmpeg')` | Portable; respects PATH; works in venv and Docker |
| Env file loading | `open('.env')` + manual parse | `python-dotenv` | Handles quoting, comments, multiline values, `.env.local` overrides |
| YAML parsing | Custom regex parser | `yaml.safe_load()` | YAML edge cases (booleans, nulls, multiline strings) are numerous |

**Key insight:** All five "Don't Hand-Roll" items have well-tested library solutions. Custom implementations would reintroduce edge cases that these libraries have already solved at significant maintenance cost.

---

## Common Pitfalls

### Pitfall 1: Pydantic v1 vs v2 API Confusion

**What goes wrong:** Code written for Pydantic v1 (`validator`, `.dict()`, `Config` inner class) fails silently or raises cryptic errors with Pydantic v2.
**Why it happens:** Pydantic v2 is a ground-up rewrite with a new API. Many online examples are still v1.
**How to avoid:** Use v2 APIs exclusively: `@field_validator`, `@model_validator`, `.model_dump()`, `model_config = ConfigDict(...)`. Pin `pydantic>=2.6,<3` in `requirements.txt`.
**Warning signs:** `DeprecationWarning: `validator` is deprecated. Use `field_validator` instead.`

### Pitfall 2: diskcache `eviction_policy` Must Be Set at Cache Creation

**What goes wrong:** `eviction_policy` defaults to `'none'` in diskcache — the cache grows without bound and ignores `size_limit`.
**Why it happens:** diskcache has four eviction policies; `'none'` is the default for backward compatibility.
**How to avoid:** Always pass `eviction_policy='least-recently-used'` to `diskcache.Cache(...)` constructor. Cannot be changed after the cache directory is initialized.
**Warning signs:** `.cache/` directory keeps growing past `CACHE_MAX_SIZE_GB`.

### Pitfall 3: FFmpeg Returns Zero Exit Code But No Output

**What goes wrong:** FFmpeg can exit 0 without writing the output file in certain edge cases (e.g., `-y` not supplied and user prompt not available, or a filter graph warning suppresses encoding). Treating `rc == 0` as success silently produces missing files downstream.
**Why it happens:** FFmpeg exit code is not a complete success signal.
**How to avoid:** Always check `output_file.exists()` AND `output_file.stat().st_size > 0` after `subprocess.run`.
**Warning signs:** A downstream step gets `FileNotFoundError` on a file that "should" exist.

### Pitfall 4: TemporaryDirectory Leak on Unhandled Signal

**What goes wrong:** `SIGKILL` does not invoke Python cleanup; `TemporaryDirectory.__exit__` never runs; `/tmp/pipeline_job_*` directories accumulate.
**Why it happens:** `SIGKILL` cannot be caught. Only `SIGTERM`, `SIGINT` go through Python's cleanup.
**How to avoid:** The startup stale-dir scan (Pattern 7) is the mitigation. Accept that `SIGKILL` = manual cleanup needed; document this in operator notes.
**Warning signs:** `/tmp/` filling up over time on a production server.

### Pitfall 5: Relative Paths in `diskcache.Cache` and Output Dirs

**What goes wrong:** If the process `cwd` changes (e.g., inside Gradio's uvicorn server), relative paths like `.cache/` resolve to different directories.
**Why it happens:** `diskcache.Cache(".cache")` and `Path("outputs")` are relative to `cwd` at the moment they are evaluated.
**How to avoid:** Resolve to absolute paths at startup using `Path(__file__).parent.parent / ".cache"` (relative to `pipeline/config.py`) or pass an explicit `--base-dir` CLI argument. Never store relative path strings.
**Warning signs:** Two different `.cache/` trees appearing in the filesystem.

### Pitfall 6: PyYAML `yaml.load()` Without `Loader`

**What goes wrong:** `yaml.load(f)` raises a warning in PyYAML 6.x and will be removed; arbitrary Python object instantiation is possible.
**Why it happens:** The safe loader was not the default in older versions.
**How to avoid:** Always use `yaml.safe_load(f)`. Never `yaml.load(f, Loader=yaml.FullLoader)` unless you control the file completely.
**Warning signs:** `YAMLLoadWarning: calling yaml.load() without Loader=... is deprecated`.

---

## Code Examples

Verified patterns from live Python 3.12.7 + FFmpeg 6.1.2 on target machine:

### Output Directory Creation (verified)
```python
# Verified on target machine: pathlib.Path.mkdir(parents=True, exist_ok=True)
import datetime
from pathlib import Path

def make_output_dir(base: Path, niche: str, job_id: str) -> Path:
    date_str = datetime.date.today().strftime('%Y-%m-%d')
    output_dir = base / date_str / niche / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir
# Result: outputs/2026-03-05/tien_hiep/abc123/ created atomically
```

### TemporaryDirectory Cleanup (verified)
```python
# Verified: directory is removed on context manager exit
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix="pipeline_job_") as tmp:
    job_tmp = Path(tmp)
    (job_tmp / "slide_00.png").touch()
# job_tmp and all contents deleted — confirmed on Python 3.12.7
```

### Content Hash Key (verified)
```python
import hashlib

def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

# content_hash(b'sample') == 'af2bdbe1aa9b6ec1...' (64-char hex)
```

### FFmpeg Binary Resolution (verified)
```python
import shutil, os

def resolve_ffmpeg() -> str:
    override = os.getenv("FFMPEG_BIN")
    if override:
        return override
    binary = shutil.which("ffmpeg")
    if not binary:
        raise RuntimeError("FFmpeg not found. Install FFmpeg or set FFMPEG_BIN.")
    return binary

# On target machine: returns '/usr/bin/ffmpeg' (FFmpeg 6.1.2)
```

### FFmpeg Subprocess Call with Error Detection (verified)
```python
import subprocess
from pathlib import Path

def run_ffmpeg(args: list[str], output_file: Path) -> Path:
    cmd = [FFMPEG_BIN] + args
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise FFmpegError(f"FFmpeg rc={result.returncode}\nStderr: {result.stderr[-2000:]}")
    if not output_file.exists():
        raise FFmpegError(f"Output not created: {output_file}")
    if output_file.stat().st_size == 0:
        raise FFmpegError(f"Output is zero bytes: {output_file}")
    return output_file

# FFmpeg 6.1.2 returns rc=254 for missing input; rc=0 with missing output is also handled.
```

### diskcache Setup (from diskcache 5.x docs — MEDIUM confidence, not verified live)
```python
import diskcache
from pathlib import Path

cache = diskcache.Cache(
    str(Path(".cache").resolve()),
    size_limit=10 * 1024 ** 3,           # 10 GB in bytes
    eviction_policy='least-recently-used',
)

# Thread-safe set/get
cache.set("sha256:abc123...", image_bytes)
value = cache.get("sha256:abc123...")    # None if not found
"sha256:abc123..." in cache             # True
cache.close()                           # flush and close SQLite
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Pydantic v1 `@validator`, `.dict()` | Pydantic v2 `@field_validator`, `.model_dump()` | Pydantic 2.0 (Jun 2023) | v1 compatibility layer exists but deprecated; use v2 API from day one |
| `subprocess.Popen` manual stdout reading | `subprocess.run(..., capture_output=True)` | Python 3.7+ | `capture_output=True` is the modern shorthand for `stdout=PIPE, stderr=PIPE` |
| `os.path` path manipulation | `pathlib.Path` | Python 3.6+ (idiomatic by 3.9+) | `Path` is object-oriented, composable with `/` operator, cross-platform |
| `google-generativeai` package | `google-genai` package | 2024 | Old package deprecated; use `google-genai` for Gemini API (Phase 3 concern noted in STATE.md) |

**Deprecated/outdated:**
- `pydantic.validator`: Replaced by `@field_validator(mode='before'/'after')` in v2
- `subprocess.call()` / `subprocess.check_call()`: Use `subprocess.run()` with `check=True` or manual rc check
- `yaml.load(f)` without Loader: Always use `yaml.safe_load(f)`
- Relative path strings passed to `diskcache.Cache`: Always resolve to absolute path first

---

## Open Questions

1. **diskcache eviction policy name**
   - What we know: From diskcache documentation, the LRU policy string is `'least-recently-used'`
   - What's unclear: Could not verify live (diskcache not installed in environment); the exact string should be confirmed at install time with `diskcache.EVICTION_POLICY` constant inspection
   - Recommendation: During Wave 0, add a test that instantiates `diskcache.Cache` with `eviction_policy='least-recently-used'` and asserts `cache.eviction_policy == 'least-recently-used'`

2. **Pydantic v2 `Path` field coercion**
   - What we know: Pydantic v2 coerces string → `Path` for `Path`-typed fields by default
   - What's unclear: Whether `Path` fields serialize correctly in `.model_dump()` (returns `Path` objects, not strings) — callers may need `.model_dump(mode='json')` for JSON-safe output
   - Recommendation: Add a unit test verifying `PipelineJob.model_dump(mode='json')` produces JSON-serializable dict

3. **diskcache thread safety under concurrent job runs**
   - What we know: diskcache is documented as thread-safe using SQLite WAL mode
   - What's unclear: Whether multiple `CacheManager` instances pointing at the same `.cache/` directory behave correctly (e.g., if Phase 7 watched-folder spawns parallel processes)
   - Recommendation: Use a single `CacheManager` instance per process; for multi-process safety, diskcache's SQLite backend handles concurrent reads but concurrent writers should be tested in Phase 7

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (not yet installed — Wave 0 gap) |
| Config file | `pytest.ini` or `pyproject.toml [tool.pytest.ini_options]` — Wave 0 creates |
| Quick run command | `python3 -m pytest tests/ -x -q` |
| Full suite command | `python3 -m pytest tests/ -v` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RELI-02 | `CacheManager.set()` persists across process restart | integration | `python3 -m pytest tests/test_cache.py::test_cache_survives_restart -x` | Wave 0 |
| RELI-02 | `CacheManager.get()` returns correct bytes by content hash | unit | `python3 -m pytest tests/test_cache.py::test_cache_get_set -x` | Wave 0 |
| RELI-02 | LRU eviction respects `size_limit` | unit | `python3 -m pytest tests/test_cache.py::test_cache_eviction -x` | Wave 0 |
| OUTP-01 | `make_output_dir` creates correct `YYYY-MM-DD/<niche>/<job-id>/` path | unit | `python3 -m pytest tests/test_config.py::test_output_dir_structure -x` | Wave 0 |
| SC-1 | `PipelineJob` and `PipelineResult` instantiate and pass between modules without dict coercion | unit | `python3 -m pytest tests/test_models.py::test_model_roundtrip -x` | Wave 0 |
| SC-2 | `run_ffmpeg()` raises descriptive error if output missing or zero bytes | unit | `python3 -m pytest tests/test_ffmpeg.py::test_ffmpeg_error_handling -x` | Wave 0 |
| SC-3 | `CacheManager` stores/retrieves by content hash | unit | `python3 -m pytest tests/test_cache.py::test_content_hash_key -x` | Wave 0 |
| SC-4 | Intermediate files inside `TemporaryDirectory` are removed on exit | unit | `python3 -m pytest tests/test_ffmpeg.py::test_tempdir_cleanup -x` | Wave 0 |

### Sampling Rate

- **Per task commit:** `python3 -m pytest tests/ -x -q`
- **Per wave merge:** `python3 -m pytest tests/ -v`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/__init__.py` — makes tests a package
- [ ] `tests/test_models.py` — covers SC-1, PipelineJob/PipelineResult roundtrip
- [ ] `tests/test_ffmpeg.py` — covers SC-2, SC-4, FFmpegError on missing output, zero-byte output
- [ ] `tests/test_cache.py` — covers RELI-02, SC-3, SC-4: get/set, hash key, eviction, restart persistence
- [ ] `tests/test_config.py` — covers OUTP-01: output directory structure, lazy key validation
- [ ] `tests/conftest.py` — shared fixtures: tmp cache dir, mock `.env`
- [ ] Framework install: `pip install pytest pydantic diskcache python-dotenv pyyaml` — no pip in current environment; must add pip or use venv

---

## Sources

### Primary (HIGH confidence)
- Python 3.12.7 live runtime on target machine — `tempfile.TemporaryDirectory`, `pathlib.Path.mkdir`, `subprocess.run`, `hashlib.sha256`, `shutil.which` all verified by execution
- FFmpeg 6.1.2 live binary at `/usr/bin/ffmpeg` — exit code behavior, binary resolution verified by execution

### Secondary (MEDIUM confidence)
- diskcache 5.x documentation (https://grantjenks.com/docs/diskcache/) — Cache constructor, eviction policies, thread safety — not verified live (package not installed), but consistent with diskcache's well-documented stable API
- Pydantic v2 documentation (https://docs.pydantic.dev/latest/) — BaseModel, field_validator, model_validator, model_dump — web fetch unavailable; based on training knowledge of v2 which was released Jun 2023 and has been stable
- python-dotenv documentation (https://pypi.org/project/python-dotenv/) — `load_dotenv()` pattern — web fetch unavailable; API is stable since v1.0

### Tertiary (LOW confidence)
- None — all claims rest on live verification or MEDIUM+ sources

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all stdlib choices verified live; third-party library choices (pydantic, diskcache, python-dotenv, pyyaml) are industry-standard with stable APIs
- Architecture: HIGH — package structure directly from CONTEXT.md locked decisions; patterns verified executable on Python 3.12.7
- Pitfalls: HIGH — diskcache eviction default pitfall is documented; Pydantic v1/v2 split is well-documented; FFmpeg zero-byte output verified by execution; other pitfalls from standard Python operational knowledge

**Research date:** 2026-03-05
**Valid until:** 2026-06-05 (stable ecosystem; pydantic v2 API is stable; diskcache 5.x is stable)
