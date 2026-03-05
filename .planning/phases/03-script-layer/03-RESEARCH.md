# Phase 3: Script Layer - Research

**Researched:** 2026-03-05
**Domain:** Vietnamese text parsing, Gemini API (google-genai SDK)
**Confidence:** HIGH (SDK introspected live at version 1.66.0; all API shapes verified from source)

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PIPE-01 | Script parser splits input text into 8-15 slides using Vietnamese paragraph-boundary logic | ScriptParser section — pure Python `str.split("\n\n")` is sufficient; no NLP library needed |
| SCRP-01 | User can select niche + enter topic → Gemini API generates Vietnamese script (auto mode) | ScriptProvider section — google-genai 1.66.0 `client.models.generate_content()` with system_instruction in GenerateContentConfig |
</phase_requirements>

---

## Summary

Phase 3 adds the two components that sit at the top of the pipeline: `ScriptParser` and `ScriptProvider`. `ScriptParser` converts raw Vietnamese multi-paragraph text into a validated list of 8-15 `Slide` objects — no third-party NLP library is required because Vietnamese paragraph boundaries are standard Unicode double-newlines (`\n\n`). Slide count validation and per-slide word count sanity checks are handled with simple Python. `ScriptProvider` wraps this in two modes: auto (calls Gemini via google-genai SDK to generate a script) and manual (reads a `.txt` file and passes its content straight to the parser).

The google-genai SDK (1.66.0, installed and verified) uses `genai.Client(api_key=...)` as the entry point. The synchronous `client.models.generate_content(model=..., contents=..., config=GenerateContentConfig(...))` call is the correct API. Token counting uses `client.models.count_tokens(model=..., contents=...)` which returns a `CountTokensResponse` with a `.total_tokens` field. `ResourceExhausted` (HTTP 429) surfaces as `errors.ClientError` with `.code == 429` and `.status == "RESOURCE_EXHAUSTED"`. Token limit violations (HTTP 400) surface as `errors.ClientError` with `.code == 400`. Both should trigger the retry loop.

The project already has an established retry pattern (`BACKOFF_DELAYS = [1.0, 2.0, 4.0]`, `enumerate(BACKOFF_DELAYS, start=1)` loop) used identically in `pipeline/audio.py` and `pipeline/assets.py`. Phase 3 MUST replicate this exact pattern. The `ScriptProvider` class lives in a new `pipeline/script.py` module; it is synchronous (Gemini SDK calls are synchronous for the standard client), so no `async def` or event loop concerns apply here.

**Primary recommendation:** Use `str.split("\n\n")` stripped of empty paragraphs for parsing. Use `genai.Client` with `system_instruction` in `GenerateContentConfig` for Gemini auto mode. Match the existing retry and error-return conventions exactly.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| google-genai | 1.66.0 | Gemini API access (generate_content, count_tokens) | Locked project decision — replaces deprecated google-generativeai |
| pydantic | >=2.6,<3 | Already installed; `Slide` model is from models.py | Already in requirements.txt |
| Python stdlib | 3.x | `re`, `pathlib`, `hashlib`, `json` | No additional deps needed |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| tenacity | 9.1.4 (pulled in by google-genai) | Retry utility | Available but project uses manual BACKOFF_DELAYS loop — do NOT switch |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `str.split("\n\n")` | underthesea, pyvi, spaCy | Vietnamese NLP libraries add heavy deps for zero benefit here — paragraph splitting is structural not linguistic |
| Manual retry loop | tenacity | tenacity is already installed but project convention uses manual BACKOFF_DELAYS; consistency beats brevity |

**Installation:**
```bash
uv pip install google-genai
```
Add `google-genai>=1.66` to `requirements.txt`.

---

## Architecture Patterns

### Recommended Project Structure
```
pipeline/
├── script.py        # ScriptParser + ScriptProvider (new file this phase)
tests/unit/
├── test_script_parser.py   # Unit tests for ScriptParser
├── test_script_provider.py # Unit tests for ScriptProvider
```

### Pattern 1: ScriptParser — paragraph-boundary split

**What:** Split on double-newline (`\n\n`), strip whitespace from each paragraph, drop empty strings, enforce 8-15 count, produce `Slide` objects with sequential `index` starting at 0.

**When to use:** Always — no special-casing for niche; parsing logic is niche-agnostic.

**Example:**
```python
# Source: verified against pipeline/models.py Slide definition
from pipeline.models import Slide

MIN_SLIDES = 8
MAX_SLIDES = 15

def parse(self, text: str) -> list[Slide]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if len(paragraphs) < MIN_SLIDES:
        raise ValueError(
            f"Script produced {len(paragraphs)} slides; minimum is {MIN_SLIDES}. "
            f"Add more paragraphs separated by blank lines."
        )
    if len(paragraphs) > MAX_SLIDES:
        raise ValueError(
            f"Script produced {len(paragraphs)} slides; maximum is {MAX_SLIDES}. "
            f"Split long paragraphs or remove content."
        )
    return [Slide(index=i, text=p) for i, p in enumerate(paragraphs)]
```

### Pattern 2: ScriptProvider auto mode — Gemini generate_content

**What:** Create `genai.Client(api_key=...)`, call `client.models.generate_content(model=..., contents=topic, config=GenerateContentConfig(system_instruction=niche_prompt, max_output_tokens=...))`, extract `response.text`.

**When to use:** When `ScriptProvider` is constructed with mode="auto" and topic is provided.

**Example:**
```python
# Source: google-genai 1.66.0 SDK introspection (verified 2026-03-05)
import google.genai as genai
from google.genai import types, errors

client = genai.Client(api_key=require_key("GEMINI_API_KEY", AppConfig.gemini_api_key))

config = types.GenerateContentConfig(
    system_instruction=NICHE_SYSTEM_PROMPTS[niche],
    max_output_tokens=2048,
    temperature=0.9,
)
response = client.models.generate_content(
    model="gemini-2.0-flash",
    contents=topic,
    config=config,
)
script_text = response.text  # str | None
```

### Pattern 3: ScriptProvider retry — ResourceExhausted and token limit

**What:** Catch `errors.ClientError` where `.code == 429` (ResourceExhausted) or `.code == 400` with token-limit message. Retry with `BACKOFF_DELAYS`. After exhaustion, raise `ScriptError` (a new error class in `pipeline/script.py`).

**Example:**
```python
# Source: google-genai 1.66.0 errors module introspection (verified 2026-03-05)
from google.genai import errors

BACKOFF_DELAYS = [1.0, 2.0, 4.0]  # Match assets.py and audio.py

def _is_retriable(exc: errors.APIError) -> bool:
    """True if the error is ResourceExhausted (429) or a token-limit 400."""
    if exc.code == 429:
        return True
    if exc.code == 400 and exc.message and "token" in exc.message.lower():
        return True
    return False

for attempt, delay in enumerate(BACKOFF_DELAYS, start=1):
    try:
        response = client.models.generate_content(...)
        return response.text
    except errors.ClientError as exc:
        if not _is_retriable(exc):
            raise ScriptError(f"Gemini API error (non-retriable): {exc}") from exc
        if attempt == len(BACKOFF_DELAYS):
            raise ScriptError(f"Gemini API exhausted after {attempt} attempts: {exc}") from exc
        logger.warning("Gemini attempt %d/%d failed: %s — retrying in %.1fs", attempt, len(BACKOFF_DELAYS), exc, delay)
        time.sleep(delay)
```

Note: `ScriptProvider` is synchronous — Gemini's standard client uses synchronous HTTP (httpx under the hood). Do NOT use `asyncio.sleep`; use `time.sleep` here.

### Pattern 4: ScriptProvider manual mode — file read

**What:** Read `Path(script_file).read_text(encoding="utf-8")`, pass to `ScriptParser.parse()`.

**Example:**
```python
# Source: stdlib — no library needed
def provide_from_file(self, path: str | Path) -> list[Slide]:
    text = Path(path).read_text(encoding="utf-8")
    return self._parser.parse(text)
```

### Pattern 5: token counting (optional guard)

**What:** Before calling generate_content, optionally count tokens to detect over-budget prompts early.

**Example:**
```python
# Source: google-genai 1.66.0 SDK introspection (verified 2026-03-05)
token_response = client.models.count_tokens(
    model="gemini-2.0-flash",
    contents=topic,
)
total = token_response.total_tokens  # int | None
```

Use this during Phase 3 development to measure real token budgets for Vietnamese prompts (logged concern from STATE.md).

### Pattern 6: niche system prompts

**What:** A module-level dict in `pipeline/script.py` mapping each niche name to a Vietnamese-appropriate system prompt string.

**Example:**
```python
NICHE_SYSTEM_PROMPTS: dict[str, str] = {
    "tien_hiep": (
        "Bạn là nhà văn tiên hiệp. Hãy viết một kịch bản gồm 10-12 đoạn văn, "
        "mỗi đoạn một ý, bằng tiếng Việt, phù hợp cho video TikTok về chủ đề được cung cấp. "
        "Mỗi đoạn cách nhau bằng một dòng trống."
    ),
    "ngon_tinh": (
        "Bạn là nhà văn ngôn tình. Hãy viết kịch bản 10-12 đoạn tiếng Việt "
        "cho video TikTok lãng mạn. Mỗi đoạn một câu chuyện nhỏ, ngăn cách bởi dòng trống."
    ),
    "selfhelp": (
        "Bạn là người truyền cảm hứng. Hãy viết 10-12 đoạn tiếng Việt "
        "về chủ đề self-help cho TikTok. Mỗi đoạn một bài học, cách nhau bởi dòng trống."
    ),
}
```

The system prompt must instruct Gemini to separate paragraphs with blank lines — this is the signal `ScriptParser` relies on.

### Anti-Patterns to Avoid
- **Using `google.generativeai`:** The deprecated SDK. Project decision locked to `google.genai`. Do not import or install.
- **Async Gemini calls in ScriptProvider:** The standard `genai.Client` methods are synchronous. Do not wrap in `asyncio.run()` or `async def`.
- **Using `time.sleep` in `AudioGen` or `asyncio.sleep` in `ScriptProvider`:** Keep the sleep types matched to context — `asyncio.sleep` for async code (AudioGen), `time.sleep` for sync code (ScriptProvider).
- **Splitting on single `\n`:** Single newlines appear within paragraphs in some editors. Only double-newlines delimit slides.
- **Raising on retry exhaustion in asset layer style:** Asset layer returns `None` on exhaustion; ScriptProvider should raise `ScriptError` since there is no fallback for a missing script.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| API authentication | Custom auth header injection | `genai.Client(api_key=...)` | SDK handles OAuth scope, token refresh, HTTP retries at transport level |
| Vietnamese tokenisation | Custom word-boundary logic | `str.split("\n\n")` | Paragraph boundaries are structural; linguistic tokenisation is unnecessary for this use case |
| Token counting | Token estimation heuristics | `client.models.count_tokens()` | Gemini tokenizer is model-specific; estimation would be wrong |
| HTTP client setup | httpx.AsyncClient for Gemini | genai.Client (manages its own httpx) | SDK owns the connection pool; double-wrapping causes resource issues |

**Key insight:** The Gemini SDK already handles connection pooling, auth, and response parsing. The only custom code needed is the retry loop and error classification.

---

## Common Pitfalls

### Pitfall 1: Wrong import path for google-genai

**What goes wrong:** `import google.generativeai` (old SDK) raises `ModuleNotFoundError` or silently uses the wrong API.
**Why it happens:** Both packages share the `google` namespace; devs who know the old API reach for it.
**How to avoid:** Always `import google.genai as genai`. The correct install is `google-genai`, NOT `google-generativeai`.
**Warning signs:** `AttributeError: module 'google.generativeai' has no attribute 'Client'`.

### Pitfall 2: `response.text` is None

**What goes wrong:** `ScriptParser.parse(response.text)` crashes on `None` input.
**Why it happens:** Gemini returns `None` for `.text` when the response was blocked by safety filters or had no text parts.
**How to avoid:** Guard immediately after `generate_content`: `if not response.text: raise ScriptError("Gemini returned empty response — check safety filters or prompt")`.
**Warning signs:** `TypeError: argument of type 'NoneType' is not iterable` in the parser.

### Pitfall 3: ResourceExhausted vs non-retriable 429

**What goes wrong:** Retry loop retries a 429 that is a permanent quota-exceeded state (not transient rate limit), burning all retries with no chance of success.
**Why it happens:** Both transient rate limits and daily quota exhaustion use HTTP 429.
**How to avoid:** Cap retries at 3 (already established project convention). Log `.message` on failure so the operator can distinguish transient vs quota-exceeded.
**Warning signs:** Repeated 429 errors in logs that never resolve.

### Pitfall 4: Gemini generates fewer than 8 paragraphs

**What goes wrong:** `ScriptParser.parse()` raises `ValueError` with a confusing "too few slides" message that is technically the model's fault.
**Why it happens:** Gemini sometimes outputs fewer paragraphs than instructed, especially at lower temperatures or for short topics.
**How to avoid:** Include explicit paragraph count instruction in the system prompt ("10-12 đoạn"). On `ValueError`, the ScriptProvider should surface the error directly with enough context for diagnosis.
**Warning signs:** `ValueError: Script produced N slides; minimum is 8` in production with well-formed prompts.

### Pitfall 5: File encoding issues with `.txt` manual mode

**What goes wrong:** `Path.read_text()` without `encoding="utf-8"` fails on Vietnamese characters on Windows or produces garbled output on Linux with non-UTF8 locale.
**Why it happens:** Python's default encoding is locale-dependent.
**How to avoid:** Always `Path(path).read_text(encoding="utf-8")`.
**Warning signs:** `UnicodeDecodeError` or mojibake (garbage Vietnamese characters).

### Pitfall 6: `time.sleep` in test without mocking

**What goes wrong:** Unit tests for the retry loop each take 7+ seconds real time (1+2+4 = 7s per 3-attempt test).
**Why it happens:** `time.sleep` is not mocked in tests.
**How to avoid:** In tests, `patch("pipeline.script.time.sleep")` so sleep is a no-op. Mirror `test_retry_on_failure` in `test_audio_gen.py` which patches `asyncio.sleep`.
**Warning signs:** Test suite taking 30+ seconds for the script tests alone.

---

## Code Examples

Verified patterns from official sources and live SDK inspection:

### Initialize Client (google-genai 1.66.0)
```python
# Source: google-genai 1.66.0 genai.Client.__init__ signature (verified 2026-03-05)
import google.genai as genai
from pipeline.config import AppConfig, require_key

client = genai.Client(
    api_key=require_key("GEMINI_API_KEY", AppConfig.gemini_api_key)
)
```

### generate_content with system_instruction
```python
# Source: google-genai 1.66.0 GenerateContentConfig.model_fields (verified 2026-03-05)
from google.genai import types

response = client.models.generate_content(
    model="gemini-2.0-flash",
    contents=topic,  # str — the user's topic
    config=types.GenerateContentConfig(
        system_instruction=NICHE_SYSTEM_PROMPTS[niche],
        max_output_tokens=2048,
        temperature=0.9,
    ),
)
text: str | None = response.text
```

### count_tokens
```python
# Source: google-genai 1.66.0 client.models.count_tokens signature (verified 2026-03-05)
token_resp = client.models.count_tokens(
    model="gemini-2.0-flash",
    contents=topic,
)
n_tokens: int = token_resp.total_tokens or 0
```

### Error detection for retry
```python
# Source: google-genai 1.66.0 errors.APIError source introspection (verified 2026-03-05)
# ResourceExhausted  = ClientError with .code == 429, .status == "RESOURCE_EXHAUSTED"
# Token limit (400)  = ClientError with .code == 400, message contains "token"
# Both are ClientError (4xx subclass of APIError)

from google.genai import errors

try:
    response = client.models.generate_content(...)
except errors.ClientError as exc:
    if exc.code == 429 or (exc.code == 400 and exc.message and "token" in exc.message.lower()):
        # retriable
        ...
    else:
        raise  # non-retriable (auth, bad request, etc.)
```

### Retry pattern — synchronous, matches project convention
```python
# Source: mirrors pipeline/audio.py BACKOFF_DELAYS pattern (verified 2026-03-05)
import time
import logging
from google.genai import errors

BACKOFF_DELAYS = [1.0, 2.0, 4.0]
logger = logging.getLogger(__name__)

for attempt, delay in enumerate(BACKOFF_DELAYS, start=1):
    try:
        response = client.models.generate_content(
            model=model, contents=topic, config=config
        )
        if not response.text:
            raise ScriptError("Gemini returned empty response")
        return response.text
    except errors.ClientError as exc:
        if not _is_retriable(exc):
            raise ScriptError(f"Non-retriable Gemini error: {exc}") from exc
        if attempt == len(BACKOFF_DELAYS):
            raise ScriptError(f"Gemini exhausted after {attempt} attempts: {exc}") from exc
        logger.warning(
            "Gemini attempt %d/%d: %s — retrying in %.1fs", attempt, len(BACKOFF_DELAYS), exc, delay
        )
        time.sleep(delay)
```

### ScriptParser.parse — complete skeleton
```python
# Source: models.py Slide definition + project requirements PIPE-01
from pipeline.models import Slide

MIN_SLIDES = 8
MAX_SLIDES = 15

def parse(self, text: str) -> list[Slide]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    n = len(paragraphs)
    if n < MIN_SLIDES:
        raise ValueError(
            f"Script has {n} slides (minimum {MIN_SLIDES}). "
            "Separate paragraphs with blank lines."
        )
    if n > MAX_SLIDES:
        raise ValueError(
            f"Script has {n} slides (maximum {MAX_SLIDES}). "
            "Combine short paragraphs or reduce content."
        )
    return [Slide(index=i, text=p) for i, p in enumerate(paragraphs)]
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `google-generativeai` SDK | `google-genai` SDK | 2024 (project locked 2026-03-05) | New `Client`-based API; `generate_content` same name but different import |
| `GenerativeModel("gemini-pro")` | `client.models.generate_content(model="gemini-2.0-flash", ...)` | google-genai 1.x | No model objects; model name passed per call |
| `model.count_tokens(prompt)` | `client.models.count_tokens(model=..., contents=...)` | google-genai 1.x | Same concept, different call site |

**Deprecated/outdated:**
- `google.generativeai`: Replaced by `google.genai`. Do not use.
- `gemini-pro` model name: Use `gemini-2.0-flash` for free-tier generation tasks (lower latency, lower cost, 1M context window).

---

## Open Questions

1. **Optimal Vietnamese system prompt per niche**
   - What we know: Prompt must instruct Gemini to separate paragraphs with blank lines and target 10-12 paragraphs
   - What's unclear: Exact phrasing that reliably produces 8-15 paragraphs without safety filter triggers on tien_hiep/ngon_tinh content
   - Recommendation: Use the skeleton prompts in Pattern 6 above; test empirically during implementation and iterate. Log `count_tokens()` output so token budget is measured, not guessed.

2. **Gemini model selection for free-tier**
   - What we know: `gemini-2.0-flash` is available on free tier as of 2026-03; `gemini-1.5-pro` has higher quality but stricter quotas
   - What's unclear: Exact daily token budget at free tier (may change)
   - Recommendation: Use `gemini-2.0-flash` as default; make model name a constant `GEMINI_MODEL = "gemini-2.0-flash"` at module level so it can be changed without touching logic.

3. **Per-slide word count validation**
   - What we know: ROADMAP plan 03-01 calls for "word count validation per slide"
   - What's unclear: No specific word count bounds are in REQUIREMENTS.md; this is implementation discretion
   - Recommendation: Add a soft guard — warn (don't raise) if a slide is < 5 words (likely a header fragment). Reject only on structural issues (slide count). Keep the hard bounds to count only.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 7.4+ with pytest-asyncio 0.24 |
| Config file | `pytest.ini` (exists — `asyncio_mode = auto`) |
| Quick run command | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py tests/unit/test_script_provider.py -x -q` |
| Full suite command | `.venv/bin/python3 -m pytest tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PIPE-01 | ScriptParser splits 10-para text into 10 Slide objects | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py::test_parse_valid_text -x` | Wave 0 |
| PIPE-01 | ScriptParser rejects input < 8 paragraphs with clear error | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py::test_parse_too_few_slides -x` | Wave 0 |
| PIPE-01 | ScriptParser rejects input > 15 paragraphs with clear error | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py::test_parse_too_many_slides -x` | Wave 0 |
| PIPE-01 | ScriptParser drops empty paragraphs (whitespace-only) | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py::test_parse_ignores_blank_paragraphs -x` | Wave 0 |
| PIPE-01 | Slide objects have sequential index starting at 0 | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py::test_slide_index_sequential -x` | Wave 0 |
| SCRP-01 | ScriptProvider auto mode calls Gemini (mocked) and returns Slide list | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_auto_mode_calls_gemini -x` | Wave 0 |
| SCRP-01 | ScriptProvider auto mode retries on ResourceExhausted (429) | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_auto_mode_retries_on_429 -x` | Wave 0 |
| SCRP-01 | ScriptProvider auto mode raises ScriptError after retry exhaustion | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_auto_mode_raises_after_exhaustion -x` | Wave 0 |
| SCRP-01 | ScriptProvider auto mode raises immediately on non-retriable error | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_auto_mode_non_retriable_raises_immediately -x` | Wave 0 |
| SCRP-01 | ScriptProvider manual mode reads .txt file, no Gemini call | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_manual_mode_reads_file_no_api_call -x` | Wave 0 |
| SCRP-01 | ScriptProvider manual mode uses UTF-8 encoding | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_manual_mode_utf8_encoding -x` | Wave 0 |
| SCRP-01 | ScriptProvider auto mode raises ScriptError when response.text is None | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py::test_auto_mode_empty_response_raises -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py tests/unit/test_script_provider.py -x -q`
- **Per wave merge:** `.venv/bin/python3 -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/unit/test_script_parser.py` — covers PIPE-01 (5 tests listed above)
- [ ] `tests/unit/test_script_provider.py` — covers SCRP-01 (7 tests listed above)
- [ ] `pipeline/script.py` — the implementation module (does not exist yet)
- [ ] Framework install: `uv pip install google-genai` — add `google-genai>=1.66` to `requirements.txt`

*(Existing test infrastructure in `pytest.ini` covers all config; no new framework setup needed beyond the one package install.)*

---

## Sources

### Primary (HIGH confidence)
- google-genai 1.66.0 SDK — live introspection via `.venv/bin/python3 -c "import inspect; ..."` 2026-03-05
  - `genai.Client.__init__` signature
  - `client.models.generate_content` signature
  - `client.models.count_tokens` signature
  - `types.GenerateContentConfig.model_fields` (all config options)
  - `types.CountTokensResponse.model_fields` (`total_tokens`)
  - `types.GenerateContentResponse.text` property source
  - `errors.APIError`, `errors.ClientError`, `errors.ServerError` full source
- `pipeline/models.py` — `Slide` model definition (index: int, text: str)
- `pipeline/audio.py` — retry pattern (BACKOFF_DELAYS, enumerate, asyncio.sleep)
- `pipeline/config.py` — AppConfig.gemini_api_key, require_key() pattern
- `pytest.ini` — asyncio_mode = auto confirmed

### Secondary (MEDIUM confidence)
- `gemini-2.0-flash` as recommended free-tier model — based on training knowledge (Gemini model lineup as of mid-2025); model may have newer variants by 2026-03-05 but flash-class models are standard
- Vietnamese paragraph boundary convention (double-newline) — universal across editors and platforms; no contrary evidence found

### Tertiary (LOW confidence)
- Gemini daily free-tier token quota — not verified; treat as approximate and unknown; empirical measurement recommended
- Vietnamese system prompt phrasing effectiveness — not tested; pilot prompts in Pattern 6 are reasonable starting points only

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — google-genai 1.66.0 introspected live; all API shapes confirmed from source code
- Architecture: HIGH — mirrors established project patterns (BACKOFF_DELAYS, dependency injection, error-return conventions)
- Pitfalls: HIGH — confirmed from live SDK error source; established from existing test failures in Phase 2 SUMMARYs
- System prompts: LOW — content effectiveness requires empirical testing

**Research date:** 2026-03-05
**Valid until:** 2026-04-04 (30 days; google-genai releases frequently but API shape is stable at 1.x)
