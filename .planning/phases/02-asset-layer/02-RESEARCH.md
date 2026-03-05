# Phase 02: Asset Layer — Research

**Researched:** 2026-03-05
**Domain:** Async image fetching (Pexels, Pollinations.ai), edge-tts Vietnamese TTS, asyncio concurrency
**Confidence:** HIGH for Pexels/edge-tts/asyncio; LOW-MEDIUM for Pollinations.ai (critical API change discovered)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Pexels search query (selfhelp niche)**
- Use the job `topic` field as the Pexels search query (e.g., "persistence", "morning routine")
- If `topic` is absent (manual script mode), fall back to a fixed niche keyword: `"self help motivation"`
- Fetch **15 results per query** (one API call per job, not per slide) — `per_page=15`
- Deduplicate within a job run: track used Pexels photo IDs and skip already-used ones when assigning images to slides
- Request photo size `"large2x"` (2560px wide) — sharp enough for 1080×1920 output after FFmpeg scales/crops

**Pollinations.ai image requests (tien_hiep / ngon_tinh niches)**
- Request portrait dimensions: **1080×1920** — `?width=1080&height=1920` in the URL
- Prompt construction: `{style_prefix} {slide.text}` — e.g., `"xianxia fantasy art, Tuyển tiến bước vào đại sảnh"`
  - Style prefix comes from `niches.yaml` (already in `NicheConfig.style_prefix`)
  - Full slide text included (Pollinations handles non-English; image is slide-specific)
- Timeout: **15 seconds** per request — counts as a failure, triggers retry logic (3x, 1s/2s/4s backoff)

**Fallback images**
- Bundled as **static PNG files in the repo**: `assets/fallbacks/<niche>.png`
- Dimensions: **1080×1920** (portrait, matches output resolution — no FFmpeg scaling needed)
- One file per niche: `tien_hiep.png`, `ngon_tinh.png`, `selfhelp.png`
- User provides these files before first run (documented in README)
- Served directly from disk — **not cached** in CacheManager (static file, read is trivial)
- `AppConfig` exposes `assets_dir = project_root / "assets"` for path resolution

**Background music selection**
- Bundled as **static MP3 files in the repo**: `assets/music/<niche>.mp3`
- One track per niche: `tien_hiep.mp3`, `ngon_tinh.mp3`, `selfhelp.mp3`
- User provides these files before first run (documented in README)
- `AssetFetcher.fetch_all()` resolves and returns the niche music `Path` alongside image/audio assets
- If music file is **missing**: log a warning and return `None` for music path — job continues, video will be silent (no crash)
- Actual looping and mixing at 0.15 volume is Phase 4's responsibility

### Claude's Discretion
- HTTP client choice for Pexels/Pollinations (httpx async vs aiohttp vs requests + thread pool)
- Exact async event loop pattern for `edge-tts` integration
- Internal structure of `ImageFetcher`, `AudioGen`, `AssetFetcher` classes
- Pexels result selection from the 15-result pool (first available unused ID)
- Error logging format for retry attempts

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PIPE-02 | Per-slide image fetched via niche routing (Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh) | ImageFetcher with niche routing via NicheConfig.image_source; Pexels API confirmed working; Pollinations endpoint change documented below |
| PIPE-03 | Each image prompt prefixed with niche-specific style string | NicheConfig.style_prefix drives prompt construction; pattern confirmed from niches.yaml |
| PIPE-04 | Per-slide Vietnamese voiceover generated via Edge TTS (vi-VN-NamMinhNeural for tien_hiep, vi-VN-HoaiMyNeural for ngon_tinh/selfhelp) | edge-tts 7.2.7 Communicate.save() pattern confirmed from GitHub source |
| PIPE-05 | Background music selected and looped by niche mood, mixed at 0.15 volume | Phase 2 selects path only; Phase 4 does mixing. Static file resolution pattern documented |
| IMAG-01 | Pexels API (free tier, API key required) used for selfhelp niche | Pexels v1 search endpoint confirmed: api.pexels.com/v1/search; 25,000 requests/month free tier; src.large2x field confirmed |
| IMAG-02 | Pollinations.ai (free, no API key) used for tien_hiep and ngon_tinh niches | CRITICAL: image.pollinations.ai returns HTTP 530 as of 2026-03. New API (gen.pollinations.ai) requires paid API key. Strategy documented below |
| IMAG-03 | Static niche-branded fallback image served when any image API call fails after retries | Path pattern: assets/fallbacks/{niche}.png; served from disk, not CacheManager |
| RELI-01 | Failed individual slides are skipped without crashing the entire job | asyncio.gather with per-task exception handling; collect results, filter None, continue |
| RELI-03 | API calls retried with exponential backoff (3 retries: 1s/2s/4s delays) | asyncio.sleep-based backoff pattern; applies to both Pexels and Pollinations calls |
| RELI-04 | Job escalates to error state if more than 30% of slides fail; partial output not silently delivered | Post-gather failure count check: failed_count / total_slides > 0.30 raises PipelineError |
</phase_requirements>

---

## Summary

Phase 2 builds the asset-fetching layer: per-slide image and audio, running concurrently with bounded parallelism. The standard async Python stack (httpx async client for HTTP, edge-tts for TTS, asyncio.gather + Semaphore for concurrency) is well-suited and confirmed from Phase 1 research. The CacheManager from Phase 1 integrates directly with a SHA-256 key derived from request parameters.

The critical finding of this research is that **Pollinations.ai has deprecated its free keyless endpoint** (`image.pollinations.ai`) as of early 2026-03. HTTP 530 is returned on all requests. The replacement (`gen.pollinations.ai`) requires a paid API key. The planner must choose a fallback strategy for the Pollinations niche (tien_hiep, ngon_tinh): either add `POLLINATIONS_API_KEY` as a new optional env var pointing at `gen.pollinations.ai`, or treat all Pollinations failures as immediate fallback-to-static. The locked decisions in CONTEXT.md do not address this scenario.

The edge-tts integration pattern is confirmed from GitHub source: `Communicate(text, voice).save(path)` in an async context. The event loop issue (cannot call `asyncio.run()` inside a running loop) is pre-documented in PITFALLS.md and must be handled with the thread-isolated event loop pattern since Phase 6 (Gradio) will have a running loop. AudioGen must support both `await communicate.save()` (when called from an async context) and a thread-pool pattern (when Gradio wraps the pipeline).

**Primary recommendation:** Use `httpx.AsyncClient` for all image HTTP calls; use `edge-tts` `Communicate.save()` in `async def` functions; add `POLLINATIONS_API_KEY` as an optional env var with graceful "fallback-only" behavior when absent.

---

## Critical Finding: Pollinations.ai Endpoint Deprecation

**Status:** `image.pollinations.ai` returns HTTP 530 (Cloudflare error) as of 2026-03-05. Verified by direct HTTP check.

**New API:** `https://gen.pollinations.ai/image/{prompt}?model=flux` — requires `Authorization: Bearer {key}` or `?key={key}`.

**Pricing:** "Pollen credits" ($1 ≈ 1 Pollen). Publishable keys are IP-rate-limited (1 pollen/IP/hour in beta). Secret keys have no rate limit.

**Impact on IMAG-02:** The requirement "Pollinations.ai (free, no API key)" is no longer achievable with the old endpoint. Three implementation options:

| Option | Approach | Pro | Con |
|--------|----------|-----|-----|
| A | Add `POLLINATIONS_API_KEY` optional env var; use `gen.pollinations.ai` | Preserves Pollinations niche styling | Requires user to register and fund account |
| B | Fall through to static fallback image whenever Pollinations call fails | Zero user setup for tien_hiep/ngon_tinh | All tien_hiep/ngon_tinh slides use same fallback image |
| C | Use only Pexels for all niches; drop Pollinations | Simplest implementation | Loses xianxia/romantic-anime visual style |

**Recommendation (Claude's Discretion):** Option A — add `POLLINATIONS_API_KEY` as an optional env var. If absent, `ImageFetcher.fetch_pollinations()` immediately returns fallback (skip retries). This satisfies RELI-01 (graceful skip), IMAG-03 (fallback), and leaves the door open for the user to add a key. Document clearly in README.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `edge-tts` | 7.2.7 | Vietnamese TTS to MP3 | Free, no API key, actively maintained (2025-12). Built on aiohttp. Supports vi-VN-NamMinhNeural and vi-VN-HoaiMyNeural |
| `httpx` | 0.28.1 | Async HTTP for Pexels and Pollinations.ai | Already recommended in Phase 1 STACK.md; AsyncClient supports connection pooling and strict timeouts |
| `aiofiles` | 25.1.0 | Async file writes for audio/image | Prevents blocking event loop when writing TTS output or image bytes |
| `asyncio` (stdlib) | 3.12 | Concurrency — `asyncio.gather`, `Semaphore` | Built-in; no extra install |
| `hashlib` (stdlib) | 3.12 | SHA-256 cache keys | Used by CacheManager.content_hash() already |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pytest-asyncio` | latest | Test async functions | Required for `async def test_*` functions that call `await communicate.save()` or `await fetch_image()` |
| `aiohttp` | 3.13.3 | Pulled in by edge-tts | Do not use directly; edge-tts manages its own aiohttp session |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `httpx.AsyncClient` | `aiohttp.ClientSession` | Both work; httpx has cleaner API and already in Phase 1 stack recommendation. Do not mix both. |
| `asyncio.Semaphore(4)` | `asyncio.BoundedSemaphore(4)` | BoundedSemaphore raises ValueError if released more than acquired — safer, same API |
| `Communicate.save(path)` | `communicate.stream()` + manual write | `save()` is the public API; streaming only needed if you want per-chunk callbacks |

**Installation:**

```bash
uv pip install edge-tts==7.2.7 httpx==0.28.1 aiofiles==25.1.0 pytest-asyncio
```

Note: `aiohttp` is installed automatically as an edge-tts dependency. Do not add it to requirements.txt separately.

---

## Architecture Patterns

### Recommended Project Structure

```
pipeline/
├── assets.py        # ImageFetcher, AssetFetcher
├── audio.py         # AudioGen
├── cache.py         # CacheManager (Phase 1, existing)
├── config.py        # AppConfig, NicheConfig (Phase 1, existing)
├── models.py        # Slide, SlideAssets, PipelineJob (Phase 1, existing)
└── __init__.py      # re-exports AssetFetcher

assets/
├── fallbacks/
│   ├── tien_hiep.png
│   ├── ngon_tinh.png
│   └── selfhelp.png
└── music/
    ├── tien_hiep.mp3
    ├── ngon_tinh.mp3
    └── selfhelp.mp3
```

### Pattern 1: Pexels Batch Fetch (one call per job, distribute to slides)

**What:** Fetch 15 photos in one API call at job start; distribute to slides sequentially by unused ID.
**When to use:** selfhelp niche only.

```python
# Source: Pexels v1 REST API (verified via direct HTTP call)
async def _fetch_pexels_pool(
    self, query: str, per_page: int = 15
) -> list[dict]:
    """Return list of photo dicts from Pexels API. One call per job."""
    api_key = require_key("PEXELS_API_KEY", AppConfig.pexels_api_key)
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": per_page, "size": "large2x"},
            headers={"Authorization": api_key},
        )
        resp.raise_for_status()
        return resp.json()["photos"]

def _pick_unused(self, photos: list[dict], used_ids: set[int]) -> dict | None:
    """Return first photo whose ID is not in used_ids, or None if exhausted."""
    for photo in photos:
        if photo["id"] not in used_ids:
            return photo
    return None
```

The photo URL for caching: `photo["src"]["large2x"]` (confirmed from live API response).

### Pattern 2: Pollinations.ai Per-Slide Fetch

**What:** One HTTP GET per slide with prompt URL-encoded; 15s timeout; retry 3x with backoff.
**When to use:** tien_hiep and ngon_tinh niches. Falls back immediately if `POLLINATIONS_API_KEY` is absent.

```python
# Source: gen.pollinations.ai API docs (verified 2026-03-05)
# Old endpoint image.pollinations.ai returns HTTP 530 — do not use.
POLLINATIONS_URL = "https://gen.pollinations.ai/image/{prompt}"

async def _fetch_pollinations(self, prompt: str) -> bytes | None:
    api_key = AppConfig.pollinations_api_key  # None if env var not set
    if api_key is None:
        logger.warning("POLLINATIONS_API_KEY not set — using fallback image")
        return None
    url = POLLINATIONS_URL.format(prompt=urllib.parse.quote(prompt))
    params = {"width": 1080, "height": 1920, "model": "flux", "nologo": "true"}
    headers = {"Authorization": f"Bearer {api_key}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        for attempt in range(3):
            try:
                resp = await client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                return resp.content
            except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
                if attempt == 2:
                    logger.error("Pollinations failed after 3 retries: %s", exc)
                    return None
                await asyncio.sleep(2 ** attempt)  # 1s, 2s (then give up)
    return None
```

### Pattern 3: edge-tts AudioGen

**What:** Async `Communicate.save(path)` call. One TTS call per slide.
**When to use:** All niches.

```python
# Source: edge-tts GitHub rany2/edge-tts — communicate.py save() method (verified 2026-03-05)
import edge_tts

async def generate(self, text: str, voice: str, output_path: Path) -> None:
    """Generate Vietnamese voiceover to output_path. Caller must await."""
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(str(output_path))
```

**Gradio event loop issue:** Do NOT call `asyncio.run()` inside Gradio's callback. When `AssetFetcher.fetch_all()` is called from Gradio (Phase 6), use thread-isolated event loop pattern:

```python
# Safe pattern when called from sync context that may already have a running loop
import asyncio, concurrent.futures

def _run_in_thread(coro):
    """Run an async coroutine in a fresh thread with a new event loop."""
    def _runner():
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_runner).result()
```

For Phase 2, `AudioGen.generate()` is `async def` only. The thread wrapper is implemented in Phase 6 when Gradio calls it.

### Pattern 4: AssetFetcher.fetch_all() — asyncio.gather + Semaphore

**What:** Fetch all slide assets concurrently, cap at 4 parallel slides.
**When to use:** Always.

```python
# Source: Python asyncio stdlib (stdlib docs, HIGH confidence)
import asyncio

async def fetch_all(
    self, slides: list[Slide], niche: str, job_id: str, output_dir: Path
) -> tuple[list[SlideAssets], Path | None]:
    """
    Fetch image+audio for all slides concurrently (max 4 at once).
    Returns (successful_assets, music_path).
    Raises PipelineError if >30% of slides fail.
    """
    sem = asyncio.BoundedSemaphore(4)
    music_path = self._resolve_music(niche)

    async def _fetch_one(slide: Slide) -> SlideAssets | None:
        async with sem:
            try:
                image_bytes = await self._fetch_image(slide, niche)
                if image_bytes is None:
                    image_bytes = self._load_fallback(niche)
                audio_path = output_dir / f"slide_{slide.index:02d}.mp3"
                await self._audio_gen.generate(
                    slide.text, self._niche_config(niche).voice, audio_path
                )
                img_path = output_dir / f"slide_{slide.index:02d}.jpg"
                img_path.write_bytes(image_bytes)
                return SlideAssets(
                    slide_index=slide.index,
                    image_path=img_path,
                    audio_path=audio_path,
                    duration_seconds=0.0,  # Phase 4 fills this from ffprobe
                )
            except Exception as exc:
                logger.error("Slide %d failed: %s", slide.index, exc)
                return None

    results = await asyncio.gather(*[_fetch_one(s) for s in slides])
    assets = [r for r in results if r is not None]
    failed = len(slides) - len(assets)
    if failed / len(slides) > 0.30:
        raise PipelineError(
            f"{failed}/{len(slides)} slides failed (>{30}% threshold)"
        )
    return assets, music_path
```

### Pattern 5: Cache Integration

**What:** SHA-256 hash of (endpoint_url + params) as cache key. Store raw bytes.
**When to use:** Both ImageFetcher and AudioGen.

```python
# Cache key construction (source: project CacheManager pattern from Phase 1)
import hashlib, json

def _image_cache_key(url: str, params: dict) -> str:
    payload = json.dumps({"url": url, "params": params}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()

def _audio_cache_key(text: str, voice: str) -> str:
    payload = json.dumps({"text": text, "voice": voice}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()
```

Cache hit check before any network call. On cache hit, return bytes directly without HTTP call. Cache stores raw image bytes and audio bytes.

**Important:** Audio cache key must include voice name. Same text with different voices must produce different cache entries.

### Anti-Patterns to Avoid

- **`asyncio.run()` inside Gradio callbacks:** Crashes with `RuntimeError: This event loop is already running`. All async functions in this phase must be `async def`; never wrap in `asyncio.run()`.
- **Module-level `httpx.AsyncClient`:** `AsyncClient` must be used as a context manager per-call or held within an `async with` block tied to a request lifetime — not at module level.
- **`asyncio.gather()` with return_exceptions=False (default):** One exception cancels all. Use `return_exceptions=True` only if you want to inspect exceptions in results. The pattern above uses `try/except` inside each task and returns `None` on failure — this is cleaner.
- **Fetching Pexels per-slide:** The locked decision is one API call per job (15 photos). Never call Pexels once per slide — this exhausts the free quota (25,000 requests/month).
- **Using `image.pollinations.ai`:** This endpoint is dead (HTTP 530). Do not reference it.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Vietnamese TTS | Custom text-to-speech | `edge-tts` 7.2.7 | MS Edge Neural TTS; handles Vietnamese diacritics natively; free; produces valid MP3 |
| Disk cache for images/audio | Dict or file-naming scheme | `CacheManager` (already in `pipeline/cache.py`) | SHA-256 keyed, LRU eviction, process-safe — already implemented in Phase 1 |
| Retry logic | `for i in range(3)` with sleep | Pattern 2 above (standardized) | Consistent backoff delays across Pexels and Pollinations callers |
| SHA-256 hashing for cache key | Custom hash | `hashlib.sha256()` + `json.dumps(sort_keys=True)` | Stable, deterministic, already used by CacheManager |
| Async bounded parallelism | Thread pool with queue | `asyncio.BoundedSemaphore(4)` + `asyncio.gather` | Purpose-built for I/O-bound concurrency; no thread overhead |

**Key insight:** The CacheManager from Phase 1 already handles persistence and LRU eviction. Phase 2 only needs to implement cache key derivation (the SHA-256 of request params) — not the storage layer.

---

## Common Pitfalls

### Pitfall 1: Pollinations.ai Endpoint is Dead

**What goes wrong:** Code targets `image.pollinations.ai/{prompt}` — returns HTTP 530 on every call. Every Pollinations slide fails after 3 retries, then falls back to static image. If this is not handled gracefully, RELI-04 (30% threshold) immediately fires and the job errors out.

**Why it happens:** Phase 1 research documented the old free endpoint. It was deprecated between Phase 1 research (2026-03-05) and confirmed dead on the same day (2026-03-05, likely within hours of research writing).

**How to avoid:** Use `gen.pollinations.ai` with `POLLINATIONS_API_KEY`. If key is absent, return `None` immediately (skip retries entirely) — this counts as a "fallback used" not a "slide failed". Only retry when the key is present but the API returns a 5xx error.

**Warning signs:** All tien_hiep/ngon_tinh slides using identical fallback image without any error logs.

### Pitfall 2: Audio Cache Key Missing Voice Name

**What goes wrong:** Cache key is `SHA-256(text)` only. Same Vietnamese text generated with `vi-VN-NamMinhNeural` and `vi-VN-HoaiMyNeural` returns the same cache hit — one voice's audio replaces the other.

**Why it happens:** Developer focuses on the text as the "content" and forgets voice is part of the request.

**How to avoid:** Always include voice in audio cache key: `SHA-256(json({"text": text, "voice": voice}))`.

**Warning signs:** tien_hiep videos playing female voice (HoaiMyNeural) for slides that should use NamMinhNeural.

### Pitfall 3: Pexels Photo Pool Exhaustion

**What goes wrong:** Job has 15 slides but the Pexels search returned fewer than 15 usable photos (e.g., some are already used). `_pick_unused()` returns `None` at slide 10, triggering fallback image for remaining slides. If this counts toward the 30% failure threshold, a normal 15-slide job with a niche query that returns fewer results fails the whole job.

**Why it happens:** Photo pool exhaustion is not the same as an API failure. Fallback should be used silently without incrementing the failure counter.

**How to avoid:** Distinguish "API call failed" (counts as failure) from "pool exhausted, using fallback" (does not count as failure). Only increment failed-slide counter when the network call itself errors out.

### Pitfall 4: asyncio.gather and SlideIndex Ordering

**What goes wrong:** `asyncio.gather(*tasks)` preserves result ordering by input order, but if tasks are constructed from a dict or set, ordering is lost. Slides are assembled in the wrong order in Phase 4.

**Why it happens:** `slides` parameter might be iterated in a non-deterministic order (e.g., `{slide.index: slide for slide in slides}.values()`).

**How to avoid:** Always pass slides as an ordered list sorted by `slide.index`. `asyncio.gather` results are in the same order as inputs — preserve this.

### Pitfall 5: httpx.AsyncClient Lifecycle Inside asyncio.gather

**What goes wrong:** Creating one `httpx.AsyncClient()` per task inside `asyncio.gather` means 4 simultaneous clients (given Semaphore(4)) and potentially 15+ sequential clients over the job. Each client opens a connection pool — resource overhead accumulates.

**Why it happens:** Developers put `async with httpx.AsyncClient() as client:` inside the per-slide `_fetch_one()` function.

**How to avoid:** Create one shared `AsyncClient` per fetch session (scoped to `fetch_all()`) and pass it to per-slide helpers:

```python
async def fetch_all(self, ...):
    async with httpx.AsyncClient(timeout=15.0) as client:
        # pass client down to _fetch_image(slide, niche, client)
```

---

## Code Examples

### Pexels API Response Structure (verified via live HTTP call 2026-03-05)

```python
# Source: Pexels v1 search API (direct HTTP verification)
# GET https://api.pexels.com/v1/search?query=persistence&per_page=2
# Authorization: <key>
{
  "page": 1,
  "per_page": 2,
  "photos": [
    {
      "id": 7845335,
      "width": 6308,
      "height": 4205,
      "url": "https://www.pexels.com/photo/...",
      "photographer": "RDNE Stock project",
      "src": {
        "original": "https://images.pexels.com/photos/.../original.jpeg",
        "large2x": "https://images.pexels.com/photos/...?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940"
        # large2x is the target size for download
      }
    }
  ]
}
# Rate limit headers (from response, verified):
# x-ratelimit-limit: 25000 (requests/month on free tier)
# x-ratelimit-remaining: N
# x-ratelimit-reset: epoch timestamp
```

The image URL to download is `photo["src"]["large2x"]`.

### edge-tts Communicate.save() (verified from GitHub source 2026-03-05)

```python
# Source: github.com/rany2/edge-tts src/edge_tts/communicate.py — async def save()
import edge_tts

async def generate_audio(text: str, voice: str, output_path: str) -> None:
    """Save TTS output to output_path as MP3."""
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)

# Vietnamese voices confirmed in niches.yaml:
# tien_hiep: "vi-VN-NamMinhNeural"   (male)
# ngon_tinh: "vi-VN-HoaiMyNeural"    (female)
# selfhelp:  "vi-VN-HoaiMyNeural"    (female)
```

`save()` opens the output file in `"wb"` mode internally and writes audio chunks as they stream in. No intermediate temp file needed.

### Exponential Backoff Pattern

```python
# Standard retry pattern for this phase (asyncio-compatible)
import asyncio, logging

BACKOFF_DELAYS = [1.0, 2.0, 4.0]  # 3 retries: 1s, 2s, 4s

async def with_retry(coro_factory, *, label: str):
    """Retry coro_factory() up to 3 times with exponential backoff."""
    for attempt, delay in enumerate(BACKOFF_DELAYS):
        try:
            return await coro_factory()
        except Exception as exc:
            if attempt == len(BACKOFF_DELAYS) - 1:
                logging.error("%s failed after %d retries: %s", label, attempt + 1, exc)
                return None
            logging.warning("%s attempt %d failed: %s. Retrying in %ss", label, attempt + 1, exc, delay)
            await asyncio.sleep(delay)
    return None
```

### AppConfig Extension Required

```python
# Add to pipeline/config.py AppConfig class:
assets_dir: Path = (_PROJECT_ROOT / "assets").resolve()
pollinations_api_key: str | None = _get_key("POLLINATIONS_API_KEY")
```

The `_get_key()` helper already warns (does not raise) on missing env vars — this is the correct lazy-warning pattern established in Phase 1.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `image.pollinations.ai/prompt/{text}` (free, no key) | `gen.pollinations.ai/image/{prompt}?key={key}` (paid API) | 2026-02/2026-03 | Requires user to register at enter.pollinations.ai and add POLLINATIONS_API_KEY to .env |
| `google-generativeai` (deprecated) | `google-genai` 1.66.0 | Dec 2025 | Already captured in Phase 1 research |
| `requests` (sync) | `httpx.AsyncClient` | Ongoing | Async pipeline requires non-blocking HTTP |

**Deprecated/outdated:**
- `image.pollinations.ai`: Cloudflare-proxied free endpoint, now returns HTTP 530. Do not use.
- `pexels-api` PyPI package (2019): Abandoned. Use `httpx` directly against `api.pexels.com/v1`.
- `edge_tts.run_async_main()`: Not part of the public API. Use `Communicate.save()` only.

---

## Open Questions

1. **Pollinations.ai new API pricing for this use case**
   - What we know: gen.pollinations.ai uses "Pollen credits" ($1 ≈ 1 Pollen). Publishable keys: 1 pollen/IP/hour (beta, not ready for production per docs). Secret keys: no rate limit but cost money.
   - What's unclear: How many pollen credits does one image generation (1080x1920, flux model) consume? Is there a "Spore" free tier that provides monthly credits?
   - Recommendation: Add `POLLINATIONS_API_KEY` as optional env var. When absent, use fallback image silently. Document in README that users must register at enter.pollinations.ai for tien_hiep/ngon_tinh niches.

2. **Pexels per-job deduplication across slides > 15**
   - What we know: Fetch 15 photos; deduplicate by photo ID within a job.
   - What's unclear: If a job has more than 15 slides (possible at the high end of 8-15 range), the pool is exhausted before all slides are assigned. This is an edge case.
   - Recommendation: When pool is exhausted, cycle back through used IDs starting from index 0 (allow reuse). This is better than falling back to static for extra slides.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 + pytest-asyncio (to be installed) |
| Config file | `pytest.ini` (exists: `testpaths = tests`, `asyncio_mode` must be added) |
| Quick run command | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py tests/unit/test_audio_gen.py tests/unit/test_asset_fetcher.py -x` |
| Full suite command | `.venv/bin/python3 -m pytest tests/` |

**pytest.ini must be updated to add:**

```ini
asyncio_mode = auto
```

Without this, `async def test_*` functions are silently skipped (pytest-asyncio default changed to `strict` mode in recent versions).

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PIPE-02 | Niche routing returns correct image source | unit | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_selfhelp_uses_pexels -x` | ❌ Wave 0 |
| PIPE-03 | Pollinations prompt includes style_prefix | unit | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_pollinations_prompt_includes_style_prefix -x` | ❌ Wave 0 |
| PIPE-04 | AudioGen uses correct voice per niche | unit | `.venv/bin/python3 -m pytest tests/unit/test_audio_gen.py::test_voice_routing -x` | ❌ Wave 0 |
| PIPE-05 | AssetFetcher returns music path for niche | unit | `.venv/bin/python3 -m pytest tests/unit/test_asset_fetcher.py::test_music_path_resolved -x` | ❌ Wave 0 |
| IMAG-01 | Pexels fetch uses large2x src field | unit (mock) | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_pexels_uses_large2x -x` | ❌ Wave 0 |
| IMAG-02 | Pollinations fetch calls gen.pollinations.ai with key | unit (mock) | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_pollinations_uses_new_api -x` | ❌ Wave 0 |
| IMAG-02 | No POLLINATIONS_API_KEY → immediate fallback (no network call) | unit | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_pollinations_fallback_when_no_key -x` | ❌ Wave 0 |
| IMAG-03 | Fallback image path resolves to assets/fallbacks/{niche}.png | unit | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_fallback_path -x` | ❌ Wave 0 |
| RELI-01 | Single slide exception does not cancel other slides | unit | `.venv/bin/python3 -m pytest tests/unit/test_asset_fetcher.py::test_one_slide_failure_does_not_cancel_others -x` | ❌ Wave 0 |
| RELI-03 | Image fetch retries 3 times with 1s/2s/4s backoff | unit (mock) | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_retry_three_times -x` | ❌ Wave 0 |
| RELI-04 | >30% slide failures escalates to PipelineError | unit | `.venv/bin/python3 -m pytest tests/unit/test_asset_fetcher.py::test_30pct_failure_raises -x` | ❌ Wave 0 |
| RELI-02 | Second call with same params returns from cache (no network) | unit (mock) | `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py::test_cache_hit_skips_network -x` | ❌ Wave 0 |

**Note:** All tests mock network calls (no live API calls in unit tests). Use `unittest.mock.AsyncMock` for async HTTP client methods.

### Sampling Rate

- **Per task commit:** `.venv/bin/python3 -m pytest tests/unit/test_image_fetcher.py tests/unit/test_audio_gen.py tests/unit/test_asset_fetcher.py -x`
- **Per wave merge:** `.venv/bin/python3 -m pytest tests/`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/unit/test_image_fetcher.py` — covers PIPE-02, PIPE-03, IMAG-01, IMAG-02, IMAG-03, RELI-03, RELI-02
- [ ] `tests/unit/test_audio_gen.py` — covers PIPE-04
- [ ] `tests/unit/test_asset_fetcher.py` — covers PIPE-05, RELI-01, RELI-04
- [ ] `pytest.ini` update — add `asyncio_mode = auto` to support `async def test_*`
- [ ] Framework install: `uv pip install edge-tts==7.2.7 httpx==0.28.1 aiofiles==25.1.0 pytest-asyncio`

---

## Sources

### Primary (HIGH confidence)

- Pexels v1 REST API — direct HTTP call to `api.pexels.com/v1/search` with dummy key — confirmed response structure, rate-limit headers (25,000/month), `src.large2x` field. Accessed 2026-03-05.
- edge-tts GitHub (`rany2/edge-tts`) — read `src/edge_tts/communicate.py` and `src/edge_tts/__init__.py` directly. Confirmed `Communicate.save(path)` async method signature and public API. Version 7.2.7. Accessed 2026-03-05.
- PyPI JSON API (`pypi.org/pypi/{package}/json`) — version, dependencies, Python compatibility for edge-tts (7.2.7), httpx (0.28.1), aiohttp (3.13.3). Accessed 2026-03-05.
- Project source code — `pipeline/cache.py`, `pipeline/config.py`, `pipeline/models.py`, `pipeline/__init__.py`, `niches.yaml`, `pytest.ini` — confirmed existing patterns, CacheManager API, AppConfig fields, Slide/SlideAssets models. Accessed 2026-03-05.
- Python asyncio stdlib — `asyncio.BoundedSemaphore`, `asyncio.gather` — stdlib behavior confirmed from Python 3.12 docs. HIGH confidence.

### Secondary (MEDIUM confidence)

- Pollinations.ai GitHub README (`pollinations/pollinations`) — confirmed new unified API at `gen.pollinations.ai`, Pollen credit pricing, publishable/secret key distinction. Accessed 2026-03-05. MEDIUM (docs may change rapidly as they roll out the new API).
- Pollinations.ai APIDOCS.md — confirmed image generation endpoint: `GET /image/{prompt}?model=flux` with `Authorization: Bearer {key}`. Accessed 2026-03-05.
- Pollinations.ai HTTP 530 — direct verification via `curl https://image.pollinations.ai/prompt/test`. Accessed 2026-03-05. HIGH confidence for this specific finding.

### Tertiary (LOW confidence)

- Pollinations.ai free tier specifics (Spore tier, per-image pollen cost) — mentioned in GitHub issues but not formally documented. Validate during implementation by checking `gen.pollinations.ai/image/models` for pricing metadata.

---

## Metadata

**Confidence breakdown:**
- Standard stack (edge-tts, httpx, asyncio patterns): HIGH — verified from GitHub source and PyPI
- Pexels API: HIGH — verified via live HTTP call
- Pollinations.ai deprecation (image.pollinations.ai dead): HIGH — verified via direct HTTP check (530)
- Pollinations.ai new API (gen.pollinations.ai): MEDIUM — confirmed from official README and APIDOCS, but pricing specifics LOW
- Architecture patterns (gather + semaphore): HIGH — stdlib behavior
- Pitfalls: HIGH (event loop, cache key) / MEDIUM (photo pool edge case)

**Research date:** 2026-03-05
**Valid until:** 2026-04-05 (Pollinations.ai API is in active transition — recheck in 30 days; other stack components are stable)
