# Pitfalls Research

**Domain:** Automated short-form video pipeline (Python + FFmpeg + TTS + LLM + Gradio)
**Researched:** 2026-03-05
**Confidence:** MEDIUM — WebSearch and WebFetch unavailable during research session; findings drawn from training data (cutoff Aug 2025) and direct analysis of the technology stack. Confidence is HIGH for well-documented library behaviours (edge-tts asyncio, FFmpeg subprocess, Gradio event loop) and MEDIUM for Pollinations.ai specifics.

---

## Critical Pitfalls

### Pitfall 1: Edge TTS Event Loop Conflict with Gradio

**What goes wrong:**
`edge-tts` is a fully async library. Calling `asyncio.run()` inside a Gradio callback crashes with `RuntimeError: This event loop is already running` because Gradio itself runs an asyncio event loop (via `anyio`). Every slide generation call that tries to spin up a new event loop inside Gradio's loop will fail at runtime.

**Why it happens:**
Developers discover `edge-tts` ships an `asyncio.run()` usage in its own examples and copy that pattern. It works fine in a standalone script but fails when Gradio is hosting the call because Python forbids nested event loops without explicit workarounds.

**How to avoid:**
Never call `asyncio.run()` inside a Gradio callback. Instead:
1. Define the TTS function as `async def` and let Gradio await it natively — Gradio supports `async` callbacks directly.
2. If the TTS call is inside a sync helper that cannot be made async, use `asyncio.get_event_loop().run_until_complete()` only when no loop is running, or use `nest_asyncio.apply()` as a last resort (it has its own thread-safety risks).
3. Preferred pattern: run TTS in a `ThreadPoolExecutor` with a dedicated new event loop per thread:
   ```python
   import asyncio, concurrent.futures

   def tts_sync(text, output_path, voice):
       loop = asyncio.new_event_loop()
       loop.run_until_complete(_tts_async(text, output_path, voice))
       loop.close()

   with concurrent.futures.ThreadPoolExecutor() as pool:
       pool.submit(tts_sync, text, path, voice)
   ```

**Warning signs:**
- `RuntimeError: This event loop is already running` in Gradio logs.
- TTS works when run from `python main.py` CLI but crashes via Gradio UI.
- Inconsistent failures when processing multiple slides (some work, some crash).

**Phase to address:** Foundation / Audio generation phase — the integration pattern must be established before any Gradio callback wires up TTS.

---

### Pitfall 2: FFmpeg Subprocess Path and Shell Quoting Failures

**What goes wrong:**
FFmpeg commands built as shell strings with string interpolation silently fail or produce corrupted video when: (a) file paths contain spaces or Vietnamese characters, (b) the `ffmpeg` binary is not on `PATH` in the Python subprocess environment, or (c) `shell=True` is used with untrusted input creating injection risk. The command appears to succeed (exit code 0 reported) but output file is empty or malformed.

**Why it happens:**
`subprocess.run(cmd_string, shell=True)` is the easiest pattern to write, and FFmpeg examples online use shell syntax. Developers trust it without checking the actual output file size or duration. Vietnamese filenames introduce multi-byte UTF-8 characters that some shell escaping helpers don't handle.

**How to avoid:**
1. Always use `subprocess.run(args_list, shell=False)` with a list of arguments — never shell-interpolated strings.
2. Resolve `ffmpeg` to an absolute path at startup using `shutil.which('ffmpeg')` and fail fast if not found.
3. All intermediate files should use safe ASCII temp names (e.g., `uuid4().hex + '.mp4'`), not user-supplied Vietnamese strings. Rename to human-readable names only at the final output copy step.
4. Always check return code AND verify output file exists and `os.path.getsize() > 0` after every FFmpeg call.
5. Capture stderr to a variable; log it at WARNING level on success, ERROR level on failure.

**Warning signs:**
- Output MP4 exists but has 0 bytes or plays for 0 seconds.
- Works on developer machine (ffmpeg in PATH) but fails on a clean system.
- Paths with spaces in the project directory cause random failures.
- Vietnamese niche folder names (`tien_hiep`, `ngon_tinh`) in output paths cause encoding issues on some locales.

**Phase to address:** Video assembly phase — establish the safe subprocess wrapper before writing any FFmpeg call.

---

### Pitfall 3: Temporary File Accumulation and Disk Exhaustion

**What goes wrong:**
At 20+ videos/week with 8-15 slides each, intermediate files (per-slide audio .mp3, per-slide image .png, per-slide video segment .mp4, concat list .txt) accumulate in `/tmp` or a project temp dir when jobs fail mid-way or the cleanup path is not reached due to exceptions. After a few weeks, disk fills and the entire pipeline stops.

**Why it happens:**
Developers write cleanup in `finally:` blocks that look correct but miss cases: the process is killed (SIGKILL bypasses `finally`), an uncaught exception in a nested call leaves the `finally` block's parent frame, or temp files are created before the `try:` block begins.

**How to avoid:**
1. Use Python's `tempfile.TemporaryDirectory()` as a context manager — it is cleaned up even on most exceptions.
2. Never create temp files outside a `with tempfile.TemporaryDirectory() as tmpdir:` block.
3. Register a startup check: at pipeline launch, scan the temp root for stale directories older than 2 hours and delete them.
4. Log temp dir creation and deletion events at DEBUG level so cleanup failures are visible.
5. For watched-folder mode (unattended), add a periodic cleanup job (e.g., every 6 hours) as a background thread.

**Warning signs:**
- `df -h` shows temp partition filling over days.
- `/tmp` contains directories named with old timestamps.
- Disk-full errors appear in logs before pipeline errors.

**Phase to address:** Foundation / infrastructure phase — the temp file strategy must be in the base pipeline runner before any slide processing is added.

---

### Pitfall 4: Pollinations.ai Timeouts Causing Silent Slide Failures

**What goes wrong:**
Pollinations.ai is a free, no-auth image generation API. Under load, it responds slowly (10-60s per image) or times out entirely. If the HTTP client uses Python's default timeout (no timeout), a single hung slide blocks the entire pipeline thread indefinitely. Worse, if timeout errors are silently swallowed as "graceful skip," entire videos are produced with missing images and no operator notification.

**Why it happens:**
"Graceful skip on error" is the right design, but developers implement it as bare `except Exception: continue` which hides timeouts, rate limits, and content-policy blocks as equally inconsequential. At 20+ videos/week, a systematic Pollinations.ai outage goes undetected for hours.

**How to avoid:**
1. Always set an explicit timeout: `requests.get(url, timeout=(5, 45))` — 5s connect, 45s read.
2. Implement exponential backoff with max 3 retries before marking a slide as failed.
3. Distinguish error types in the skip logic: network errors are retryable, 4xx errors are not.
4. Count and report failed slides in the final job summary — if >30% of slides fail, escalate to ERROR level (not just a warning).
5. Use a fallback image (niche-appropriate solid color or pre-baked placeholder) rather than a blank frame when a slide is skipped.

**Warning signs:**
- Jobs consistently take 10x longer than expected.
- Output videos have black or blank frames at certain slide positions.
- Error logs are empty even though job duration is abnormal.
- Multiple consecutive jobs show the same slide positions failing (suggesting a content-policy issue with a specific prompt pattern).

**Phase to address:** Image generation phase — the retry/timeout/fallback pattern must be built before Pollinations.ai integration is marked complete.

---

### Pitfall 5: Gemini API Token Limit for Long Vietnamese Scripts

**What goes wrong:**
Gemini API has per-request token limits and per-minute rate limits. Vietnamese scripts for 8-15 slides can easily reach 2,000-4,000 tokens in the prompt alone when the system prompt includes niche style instructions plus the full script template. Developers test with short topics and discover the limit only when CTVs submit real-length scripts. The API returns a 429 or a truncated response that the script parser silently treats as a complete response.

**Why it happens:**
Token counting is not visible at development time. The prompt template is written once, appears to work, and is not stress-tested with realistic Vietnamese content length until production.

**How to avoid:**
1. Measure token count of the full prompt (system + niche prefix + user topic) using `google.generativeai`'s `count_tokens()` before sending, and log it at DEBUG level.
2. Set `max_output_tokens` explicitly — for a 15-slide script, 2,000-3,000 output tokens is a reasonable ceiling.
3. Validate the generated script immediately: check that slide count is within 8-15 range. If the response is truncated, the parsed slide count will be too low — log an error and retry once with a shortened system prompt.
4. Handle `google.api_core.exceptions.ResourceExhausted` (429) with exponential backoff up to 3 retries.
5. Do not include the full script text in the Gemini prompt when in manual mode — the user supplied the script, Gemini should only be called for topic-to-script generation in auto mode.

**Warning signs:**
- Output videos in auto mode have fewer than 8 slides despite a valid topic.
- API errors appear at inconsistent intervals, not on every call (suggests rate limiting).
- The generated script for Vietnamese xianxia niche is notably shorter than for selfhelp niche (style prefix token cost varies by niche).

**Phase to address:** Script generation phase — token budget analysis and retry logic must be complete before CTV user testing.

---

### Pitfall 6: Gradio Concurrent Job Collisions on Shared State

**What goes wrong:**
Gradio runs callbacks in threads. If any pipeline state is stored in module-level variables (e.g., a global `current_job_id`, a shared `output_dir` path, or a reused `tempfile.mkdtemp()` result stored globally), two concurrent Gradio users will corrupt each other's jobs. Files from job A end up in job B's output. This is silent — no crash, just wrong output.

**Why it happens:**
Single-user testing never reveals this. The pipeline is developed as a sequential script where global state is natural. When wrapped in Gradio, the threading model changes but the code structure does not.

**How to avoid:**
1. All mutable pipeline state must be local to the function call — pass `job_id` (a `uuid4()` generated per callback invocation) down through the call stack.
2. Each job gets its own temp directory derived from `job_id`, never a shared path.
3. Output path is computed from `job_id + niche + timestamp`, not from a global variable.
4. Avoid module-level caches that are mutated during a job. Read-only caches (pre-loaded music files, niche configs) are safe; write-through caches are not.
5. If a cache is needed (image cache, audio cache), use thread-safe structures (`threading.Lock()` around dict writes) or a proper key-value store.

**Warning signs:**
- Two simultaneous test runs produce videos with each other's slides interleaved.
- File-not-found errors that only appear when two jobs run at the same time.
- Progress bars in the Gradio UI show one user's progress jumping erratically.

**Phase to address:** Gradio UI phase — the concurrency model must be explicitly tested with two simultaneous submissions before release to CTVs.

---

### Pitfall 7: Vietnamese Text Encoding Failures in FFmpeg and File System

**What goes wrong:**
Vietnamese text (diacritical marks: ắ, ề, ươ, etc.) in subtitles, on-screen text overlays, or file paths causes FFmpeg to fail with encoding errors, produce garbled output, or silently skip the text rendering. On Linux with a non-UTF-8 locale, file creation for Vietnamese-named files fails. FFmpeg's `drawtext` filter requires a font that supports Vietnamese — using a default system font produces boxes for Vietnamese characters.

**Why it happens:**
Development is done on a system with a UTF-8 locale and a Vietnamese-capable font already installed. The pipeline is never tested on a minimal Linux environment (e.g., a fresh Docker container with `LANG=C`).

**How to avoid:**
1. Set `PYTHONIOENCODING=utf-8` and `LANG=en_US.UTF-8` (or `vi_VN.UTF-8`) in the process environment at startup. Verify with `locale.getpreferredencoding()` at launch.
2. For FFmpeg `drawtext` overlays: always specify an explicit font path (e.g., a bundled Noto Sans Vietnamese or Roboto font), never rely on `fontfile` being auto-resolved.
3. Bundle a Vietnamese-capable font in the project repository under `assets/fonts/`. Include it in deployment documentation.
4. All file paths in the pipeline must be ASCII-safe (slugified or UUID-based) at the filesystem level. Display names are separate from actual paths.
5. When passing text to FFmpeg's `drawtext`, escape the special characters: colons, apostrophes, and backslashes must be escaped per FFmpeg's filter escaping rules (this is separate from shell escaping).

**Warning signs:**
- FFmpeg log contains `Failed to find font` or renders empty text boxes.
- Vietnamese diacritics display as `?` or boxes in the output video.
- Pipeline fails on a deployment server but works on the developer's machine.
- `UnicodeDecodeError` or `UnicodeEncodeError` in Python logs when reading user-uploaded `.txt` scripts.

**Phase to address:** Foundation phase — font bundling and locale setup must be verified before any text rendering feature is built.

---

### Pitfall 8: Watched Folder Race Condition (Double Processing)

**What goes wrong:**
The watched folder mode (CTVs drop `.txt` files) uses a file system watcher (e.g., `watchdog`). If a CTV copies a large file, the watcher fires `on_created` while the file is still being written. The pipeline picks up an incomplete file, parses a truncated script, generates a broken video, and marks the file as processed. The CTV has no way to resubmit.

**Why it happens:**
`on_created` fires at the moment the OS creates the inode, not when the write is complete. This is a known `watchdog` gotcha that is easy to miss because small test files copy instantly.

**How to avoid:**
1. Use a "ready" sentinel pattern: CTVs drop `script_name.txt` + `script_name.txt.ready`. The watcher only processes when it sees the `.ready` file, which is created after the main file is fully written.
2. Alternatively, poll file size: after detecting `on_created`, wait until `os.path.getsize()` is stable over two 0.5s intervals before processing.
3. Move processed files to a `processed/` subfolder, and failed files to `failed/` with a `_error.log` sidecar. Never delete input files.
4. Use a per-file lock (a `.lock` file) to prevent the same file from being picked up by two watcher threads simultaneously.

**Warning signs:**
- Processed videos have fewer slides than expected for the script length.
- `.txt` files in the watched folder disappear but no corresponding output is produced.
- Two nearly-identical videos appear for one script file.

**Phase to address:** Watched folder / batch mode phase.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| `asyncio.run()` inside Gradio callbacks | Works in CLI testing | Crashes all TTS under Gradio at runtime | Never — replace before Gradio integration |
| `shell=True` in subprocess for FFmpeg | Easier command construction | Shell injection risk + path quoting bugs | Never — use args list |
| Global mutable state for job tracking | Simpler code structure | Silent data corruption on concurrent jobs | Never once Gradio is added |
| Bare `except Exception: pass` for slide errors | Keeps pipeline running | Hides systematic failures for days | Never — always log and count failures |
| Hardcoded font path to system font | Works on dev machine | Breaks on deployment | Never — bundle the font |
| No timeout on HTTP requests to Pollinations.ai / Pexels | Simpler code | Pipeline hangs indefinitely on slow API | Never |
| `tempfile.mkdtemp()` without cleanup | Works short-term | Disk exhaustion in 1-2 weeks at 20+ vids/week | Never — always use context manager |
| No retry logic on Gemini API | Simpler code | Random 429s fail entire job silently | Never in production |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Edge TTS + Gradio | `asyncio.run()` inside callback | Async callback or thread-isolated event loop |
| Edge TTS + Edge TTS | Running multiple `communicate()` calls sharing one event loop | One `new_event_loop()` per thread in thread pool |
| FFmpeg subprocess | `shell=True` with string interpolation | `shell=False` with argument list; ASCII temp paths |
| FFmpeg `drawtext` | Relying on system default font | Bundle and hardcode path to Vietnamese-capable font |
| Pollinations.ai | No timeout, no retry | `requests.get(timeout=(5,45))` + 3-retry backoff |
| Pexels API | Not checking `photos` array length before indexing | Guard for empty results; use fallback image |
| Gemini API | No token counting before send | `count_tokens()` check; explicit `max_output_tokens` |
| Gemini API | Treating all errors as equivalent | Distinguish 429 (retry) from 400 (bad prompt, don't retry) |
| Gradio progress | Calling `gr.Progress()` across threads | Use Gradio's yielding generator pattern for progress |
| Watched folder | Acting on `on_created` immediately | Wait for stable file size or require `.ready` sentinel |
| Vietnamese `.txt` input | Assuming UTF-8 encoding | Detect encoding with `chardet`; explicitly open as UTF-8 with `errors='replace'` |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Sequential slide processing (no parallelism) | 15-slide video takes 10+ minutes | Parallelize image fetch + TTS per slide with `ThreadPoolExecutor` | Immediately at 8+ slides |
| Regenerating TTS audio for identical slide text | Repeated processing time for formulaic scripts | MD5-keyed cache: `{md5(text+voice): audio_path}` | At 20+ vids/week with similar scripts |
| Fetching new Pexels images every run for same query | API quota exhaustion + latency | Cache image URL → local file path by query string | After ~200 API calls/month (free tier limit) |
| Loading background music files from disk on every slide | Disk I/O dominates on slow storage | Load music files once at startup, keep in memory | On HDD systems at 10+ slide concat operations |
| Building FFmpeg concat list with Python string join | Works but fragile with special chars in filenames | Write concat list file using absolute ASCII paths | When any temp path contains spaces or special chars |
| Blocking Gradio UI thread during long FFmpeg encode | UI appears frozen, no progress | Use `gr.Progress` yielded generator + subprocess in thread | On every run > 30 seconds |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| User-supplied topic text passed to shell command | Shell injection via topic like `topic; rm -rf /` | Never use `shell=True`; validate/sanitize topic text before Gemini call |
| User-uploaded `.txt` file path used in subprocess | Path traversal | Only use the file's content, never its original path; copy to UUID-named temp file first |
| Gemini API key in source code or `.env` committed to git | API key leak | Use environment variable; add `.env` to `.gitignore`; audit `git log` before first push |
| Pexels API key in source code | API key leak (quota abuse) | Same as above |
| No validation of Gemini-generated script content | Malicious content in output video if API is abused | Not a high-risk concern for this use case, but log raw API response at DEBUG level |
| Watched folder accessible to all system users | Arbitrary file injection into pipeline | Set watched folder permissions to pipeline user only (`chmod 700`) |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| No progress feedback during 5-10 minute pipeline run | CTVs think the UI is frozen, close the tab | Yield slide-by-slide progress updates via Gradio generator; show "Slide 3/12: generating audio..." |
| Binary success/failure with no detail | CTV can't tell which slide failed or why | Report per-slide status in results panel: green/yellow/red per slide |
| Overwriting previous output on same topic | CTV loses earlier output | Include timestamp in output directory path; never overwrite |
| Download button appears before encoding finishes | CTV downloads incomplete MP4 | Only show download button after all processing including final FFmpeg encode completes |
| No preview of individual slide images | CTV must open output folder manually | Show slide image grid in Gradio UI after generation |
| Script parser silently drops slides outside 8-15 count | CTV's carefully structured 20-slide script loses content | Warn explicitly when slide count is clamped; show which slides were dropped |
| Watched folder mode gives no feedback | CTV doesn't know if file was picked up | Write a `{script_name}_status.txt` sidecar file with processing status |

---

## "Looks Done But Isn't" Checklist

- [ ] **TTS integration:** Works in CLI test — verify it also works when triggered from Gradio callback (different event loop context).
- [ ] **FFmpeg encode:** Output file exists and `os.path.getsize() > 0` — verify duration with `ffprobe` matches expected slide count x slide duration.
- [ ] **Vietnamese text rendering:** Text appears in preview on dev machine — verify on a fresh environment with no pre-installed Vietnamese fonts.
- [ ] **Temp file cleanup:** Appears clean in happy path — verify temp files are deleted when a job fails at slide 3 of 12.
- [ ] **Concurrent jobs:** Works for one user — verify with two simultaneous Gradio submissions that outputs don't cross-contaminate.
- [ ] **Pollinations.ai timeout:** Works on fast network — verify behaviour when Pollinations.ai takes 60+ seconds to respond (mock with `time.sleep(70)`).
- [ ] **Gemini retry:** Works on first try — verify backoff and retry fires correctly by mocking a 429 response.
- [ ] **Watched folder:** Works with small test file — verify with a 5KB `.txt` file copied slowly (via `dd` or slow network share) that parsing doesn't start mid-write.
- [ ] **Cache correctness:** Cached audio plays — verify that cached file is not from a different voice (cache key must include voice name, not just text).
- [ ] **Output organization:** `outputs/YYYY-MM-DD/niche/` exists — verify date in directory name matches run date, not file creation date.

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Event loop crash in Gradio-TTS | MEDIUM | Refactor TTS calls to use thread-isolated event loop; no data loss, just a code change |
| Disk exhaustion from temp files | LOW-MEDIUM | `find /tmp -name 'pipeline_*' -mmin +120 -exec rm -rf {} +`; add startup cleanup |
| Corrupt output video (0 bytes) | LOW | Rerun job; add post-encode size check to auto-detect |
| Pollinations.ai systematic outage | MEDIUM | Switch affected niches to Pexels as temporary fallback; update prompt to use "anime photography" style |
| Gemini API key quota exhausted | MEDIUM | Rotate API key; add request counter log to detect approach to quota limit early |
| Concurrent job data corruption | HIGH | Requires code refactor to eliminate global state; affected job outputs must be manually inspected and discarded |
| Vietnamese encoding failure on deployment server | MEDIUM | Set `LANG=en_US.UTF-8` in systemd service file; bundle font; redeploy |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Edge TTS + Gradio event loop conflict | Foundation / TTS integration | Run TTS call from inside a Gradio callback (not CLI); confirm no RuntimeError |
| FFmpeg path and shell quoting | Foundation / Video assembly setup | Run FFmpeg with a path containing spaces; verify exit code and output size |
| Temp file accumulation | Foundation / infrastructure | Kill a mid-run job; verify temp directory is cleaned up |
| Pollinations.ai timeouts | Image generation phase | Mock slow Pollinations.ai with `time.sleep(70)`; verify retry and fallback work |
| Gemini token limits | Script generation phase | Test with a 15-slide auto-generation request; verify slide count in output |
| Gradio concurrent job collisions | Gradio UI phase | Submit two jobs simultaneously; verify outputs are independent |
| Vietnamese encoding failures | Foundation phase | Test on a system with `LANG=C`; verify text renders correctly in output video |
| Watched folder race condition | Watched folder / batch mode phase | Drop a file mid-copy; verify incomplete scripts are not processed |
| Missing audio cache key (voice name) | Audio generation phase | Generate same text with both voices; verify distinct cached files |
| No per-slide failure reporting | Any phase with slide processing | Force a slide failure; verify job completes and reports the failure clearly |

---

## Sources

- edge-tts GitHub repository (rany2/edge-tts) — asyncio usage patterns and known issues (training data, HIGH confidence for asyncio conflict)
- Gradio documentation — async callback support and threading model (training data, HIGH confidence)
- Python `tempfile` module documentation — `TemporaryDirectory` context manager behaviour (HIGH confidence)
- FFmpeg documentation — `drawtext` filter escaping rules, subprocess argument handling (HIGH confidence)
- `watchdog` library known issue: `on_created` fires before write completion (MEDIUM confidence — well-documented community issue)
- Pollinations.ai GitHub and community — free tier, no official SLA, timeout behaviour (MEDIUM confidence — specifics may have changed)
- Gemini API documentation — `count_tokens()`, `ResourceExhausted`, `max_output_tokens` (MEDIUM confidence — API surface stable as of Aug 2025)
- General Python asyncio best practices (HIGH confidence)

Note: WebSearch and WebFetch were unavailable during this research session due to API configuration issues. All findings are based on training data (cutoff Aug 2025) and direct analysis of the documented technology stack. Claims marked MEDIUM should be verified against current library changelogs before implementation.

---
*Pitfalls research for: Automated Vietnamese short-form video pipeline (TikTok/Reels)*
*Researched: 2026-03-05*
