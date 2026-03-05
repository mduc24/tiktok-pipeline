# Phase 2: Asset Layer - Context

**Gathered:** 2026-03-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Given a list of slides with text, fetch a niche-appropriate image and Vietnamese voiceover for each slide, in parallel, with retry and graceful fallback. Phase 2 also selects background music by niche (actual mixing happens in Phase 4). Does not include script parsing, FFmpeg composition, or any UI.

</domain>

<decisions>
## Implementation Decisions

### Pexels search query (selfhelp niche)
- Use the job `topic` field as the Pexels search query (e.g., "persistence", "morning routine")
- If `topic` is absent (manual script mode), fall back to a fixed niche keyword: `"self help motivation"`
- Fetch **15 results per query** (one API call per job, not per slide) — `per_page=15`
- Deduplicate within a job run: track used Pexels photo IDs and skip already-used ones when assigning images to slides
- Request photo size `"large2x"` (2560px wide) — sharp enough for 1080×1920 output after FFmpeg scales/crops

### Pollinations.ai image requests (tien_hiep / ngon_tinh niches)
- Request portrait dimensions: **1080×1920** — `?width=1080&height=1920` in the URL
- Prompt construction: `{style_prefix} {slide.text}` — e.g., `"xianxia fantasy art, Tuyển tiến bước vào đại sảnh"`
  - Style prefix comes from `niches.yaml` (already in `NicheConfig.style_prefix`)
  - Full slide text included (Pollinations handles non-English; image is slide-specific)
- Timeout: **15 seconds** per request — counts as a failure, triggers retry logic (3x, 1s/2s/4s backoff)

### Fallback images
- Bundled as **static PNG files in the repo**: `assets/fallbacks/<niche>.png`
- Dimensions: **1080×1920** (portrait, matches output resolution — no FFmpeg scaling needed)
- One file per niche: `tien_hiep.png`, `ngon_tinh.png`, `selfhelp.png`
- User provides these files before first run (documented in README)
- Served directly from disk — **not cached** in CacheManager (static file, read is trivial)
- `AppConfig` exposes `assets_dir = project_root / "assets"` for path resolution

### Background music selection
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

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `CacheManager` (`pipeline/cache.py`): hash-keyed diskcache with LRU — `ImageFetcher` and `AudioGen` call `cache.get(key)` / `cache.set(key, value)` using SHA-256 of the request parameters as key
- `NicheConfig` (`pipeline/config.py`): exposes `style_prefix`, `voice`, `image_source` per niche — drives all routing in this phase
- `AppConfig` (`pipeline/config.py`): `pexels_api_key`, `cache_dir`, `outputs_dir` already resolved; add `assets_dir = project_root / "assets"`
- `require_key(name, value)` (`pipeline/config.py`): call inside `ImageFetcher.__init__` or first invocation for `PEXELS_API_KEY` validation
- `Slide` model (`pipeline/models.py`): has `index`, `text`, `image_path`, `audio_path` — `AssetFetcher.fetch_all()` populates `image_path` and `audio_path`
- `SlideAssets` model (`pipeline/models.py`): the typed return value for a successfully-fetched slide

### Established Patterns
- **uv venv**: all Python commands via `.venv/bin/python3` — executor agents must activate venv
- **Lazy API key validation**: warn at import via `_get_key()`, raise at invocation via `require_key()` — follow same pattern in `ImageFetcher`
- **Pydantic v2**: new models use `BaseModel`, `@model_validator`, `@field_validator` — no v1 API

### Integration Points
- `pipeline/assets.py` (new): `ImageFetcher` and `AssetFetcher` live here
- `pipeline/audio.py` (new): `AudioGen` lives here
- Both import from `pipeline/config.py` (`AppConfig`, `NicheConfig`) and `pipeline/cache.py` (`CacheManager`)
- `pipeline/__init__.py` will re-export `AssetFetcher` for downstream phases

</code_context>

<specifics>
## Specific Ideas

No specific references or "I want it like X" moments — open to standard async Python patterns.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 02-asset-layer*
*Context gathered: 2026-03-05*
