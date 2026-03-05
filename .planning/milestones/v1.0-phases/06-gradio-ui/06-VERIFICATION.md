---
phase: 06-gradio-ui
verified: 2026-03-05T16:15:00Z
status: human_needed
score: 9/9 must-haves verified
human_verification:
  - test: "Launch app with .venv/bin/python3 app.py and open http://127.0.0.1:7860 in a browser"
    expected: "Niche dropdown shows 'tien_hiep', Mode is 'Auto', Topic field is visible, Script textarea and file upload are hidden, Output section (gallery + downloads) is hidden"
    why_human: "Initial visibility state of Gradio Column components cannot be confirmed without browser rendering"
  - test: "Switch Mode radio from 'Auto' to 'Manual'"
    expected: "Topic textbox becomes hidden; Script textarea and file upload become visible simultaneously"
    why_human: "switch_mode() wiring to mode_radio.change is in code but actual DOM update behavior requires browser"
  - test: "Switch Mode back to 'Auto'"
    expected: "Topic textbox becomes visible again; Script textarea and file upload become hidden"
    why_human: "Round-trip visibility toggle requires browser confirmation"
  - test: "Click Generate without a topic (Auto mode)"
    expected: "A Gradio error modal appears with 'Auto mode requires a topic.' — server does not crash"
    why_human: "gr.Error exception rendering in the Gradio UI requires browser to confirm modal appears"
  - test: "Click Generate a second time while a previous result is displayed"
    expected: "Output section hides immediately (reset yield fires first), then new results appear"
    why_human: "Reset-first yielding behavior on second click requires live browser observation to confirm clearing"
---

# Phase 6: Gradio UI Verification Report

**Phase Goal:** Deliver a Gradio web UI (app.py) that wraps PipelineRunner.run() — niche selector, Auto/Manual mode switching, live progress, slide gallery, MP4/ZIP downloads.
**Verified:** 2026-03-05T16:15:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| #  | Truth | Status | Evidence |
|----|-------|--------|----------|
| 1  | User can select a niche from a dropdown populated from AppConfig.niches | VERIFIED | `NICHE_CHOICES = list(AppConfig.niches.keys())` at line 18; imports `['tien_hiep', 'ngon_tinh', 'selfhelp']` confirmed at runtime |
| 2  | Auto mode shows topic field only; Manual mode shows script textarea and file upload | VERIFIED (code) / ? HUMAN | `switch_mode()` wired to `mode_radio.change`; initial visibilities set `auto_col visible=True`, `manual_col visible=False` — browser needed to confirm rendering |
| 3  | Clicking Generate starts the pipeline and status text updates per stage | VERIFIED | `run_in_executor` bridge at line 102; `call_soon_threadsafe` status queue at lines 96-100; status yielded at line 109 |
| 4  | After generation, a slide gallery and download buttons for MP4 and ZIP are shown | VERIFIED | Final yield at lines 136-142 includes `gallery_images`, `mp4_path`, `zip_path`; `gr.update(visible=True)` on `output_col`; confirmed by `test_gallery_populated` and `test_mp4_download` |
| 5  | Output section is hidden on page load and cleared on each new Generate click | VERIFIED (code) / ? HUMAN | `output_col` defined `visible=False` at line 178; first yield `gr.update(visible=False)` at line 69 — browser confirmation needed for page-load state |
| 6  | Textarea content takes priority over uploaded file when both present | VERIFIED | `resolve_script()` lines 29-33: strips text first, returns if non-empty; confirmed by `test_textarea_priority_over_file` |
| 7  | Full pipeline failure raises gr.Error; partial failure calls gr.Warning | VERIFIED | `raise gr.Error(...)` at lines 76, 83, 119; `gr.Warning(...)` at line 124; confirmed by code inspection |
| 8  | Two simultaneous Generate submissions do not share state or corrupt each other | VERIFIED | `status_queue` and `job` are local to each `generate()` call (lines 79-91); confirmed by `test_concurrent_isolation` |
| 9  | Output clears immediately when Generate is clicked a second time | VERIFIED (code) / ? HUMAN | First yield always resets — line 69; confirmed by `test_generate_yields_reset_first` — browser needed for visual confirmation |

**Score:** 9/9 truths verified (5 additionally require human browser confirmation for visual/UX aspects)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app.py` | Gradio Blocks app, entry point for web UI | VERIFIED | 193 lines; exports `demo`, `generate`, `build_zip`, `resolve_script`, `NICHE_CHOICES`; imports cleanly |
| `tests/unit/test_app.py` | 9 passing tests for all helper functions and generator behavior | VERIFIED | 281 lines; 9 tests, all PASS |
| `requirements.txt` | gradio dependency declaration | VERIFIED | Line 9: `gradio>=6.8,<7`; installed version 6.8.0 confirmed |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `app.py` | `pipeline.runner.PipelineRunner` | `loop.run_in_executor(_executor, _runner.run, job, on_progress)` | WIRED | Line 102 confirmed; `_runner = PipelineRunner()` at line 16 |
| `app.py` | `pipeline.config.AppConfig` | `NICHE_CHOICES = list(AppConfig.niches.keys())` | WIRED | Line 18; runtime output `['tien_hiep', 'ngon_tinh', 'selfhelp']` |
| `app.py generate()` | `status_queue` | `loop.call_soon_threadsafe(status_queue.put_nowait, msg)` | WIRED | Lines 96, 98, 100; queue drained at lines 105-111 |
| `app.py generate()` | `ThreadPoolExecutor worker` | Each call creates own `asyncio.Queue()` and `job` — no module-level mutable output state | WIRED | `status_queue` at line 90 is local; `job` constructed locally at lines 79/84 |
| `tests/unit/test_app.py` | `app.py` | `from app import ...` (deferred inside each test body) | WIRED | All 9 test functions import from `app` internally; 9/9 pass |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| UI-01 | 06-01, 06-02 | Niche selector dropdown (tien_hiep, ngon_tinh, selfhelp) | SATISFIED | `NICHE_CHOICES` populated from `AppConfig.niches`; `gr.Dropdown(choices=NICHE_CHOICES)` at line 153 |
| UI-02 | 06-02, 06-03 | Topic text input field for auto mode | SATISFIED | `topic_box = gr.Textbox(label="Topic")` inside `auto_col` at line 162 |
| UI-03 | 06-02, 06-03 | Script text area and .txt file upload for manual mode | SATISFIED | `script_box` (10 lines) and `script_upload = gr.File(file_types=[".txt"])` inside `manual_col` at lines 165-168 |
| UI-04 | 06-02, 06-03 | Generate button with real-time progress bar showing per-slide status | SATISFIED | `generate_btn` at line 175; status queue yields per-slide messages; `progress=gr.Progress()` default param at line 58 |
| UI-05 | 06-02 | Slide image gallery preview visible before downloading | SATISFIED | `gallery = gr.Gallery(label="Slide Preview", type="filepath", columns=3)` at line 179; populated in final yield |
| UI-06 | 06-02 | Download button for the final MP4 file | SATISFIED | `mp4_out = gr.File(label="Download MP4")` at line 181; populated with `str(pr.video_path)` at line 133 |
| UI-07 | 06-02 | Download button for ZIP archive of all slide PNGs | SATISFIED | `zip_out = gr.File(label="Download ZIP")` at line 182; `build_zip()` called at line 134; `test_zip_created` passes |
| SCRP-02 | 06-01, 06-02 | User can paste a pre-written script directly into the Gradio UI (manual mode) | SATISFIED | `script_box` textarea; `resolve_script()` returns textarea content with priority over file upload |
| SCRP-03 | 06-01, 06-02 | User can upload a .txt script file via Gradio UI (manual mode) | SATISFIED | `script_upload = gr.File(file_types=[".txt"])` at line 168; `resolve_script()` reads file when textarea empty |

**All 9 required requirement IDs accounted for. No orphaned requirements for Phase 6.**

REQUIREMENTS.md traceability table maps UI-01 through UI-07, SCRP-02, SCRP-03 all to Phase 6 — all confirmed satisfied.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `app.py` | 91 | `asyncio.get_event_loop()` (deprecated in Python 3.10+; should be `asyncio.get_running_loop()`) | WARNING | Will emit DeprecationWarning in Python 3.12 but does not break functionality; Gradio's event loop is always running when `generate()` executes |

No TODO/FIXME/placeholder comments, no empty implementations, no return-null stubs found.

### Human Verification Required

#### 1. Initial page state

**Test:** Launch `.venv/bin/python3 app.py` and open `http://127.0.0.1:7860` in a browser.
**Expected:** Niche dropdown shows first niche ("tien_hiep"), Mode radio shows "Auto", Topic textbox is visible, Script textarea and file upload are hidden, Output section (gallery + download buttons) is hidden.
**Why human:** Gradio Column `visible=False` initial state requires browser rendering to confirm — unit tests cannot verify DOM visibility.

#### 2. Auto-to-Manual mode switch

**Test:** Click Mode radio button "Manual".
**Expected:** Topic textbox becomes hidden; Script textarea and file upload appear simultaneously.
**Why human:** `switch_mode()` is wired to `mode_radio.change` in code, but the actual Gradio UI update behavior (both columns toggling atomically) requires browser observation.

#### 3. Manual-to-Auto mode switch (round trip)

**Test:** Click Mode radio button "Auto" after switching to Manual.
**Expected:** Topic textbox reappears; Script textarea and file upload disappear.
**Why human:** Round-trip visibility toggle cannot be unit tested.

#### 4. gr.Error modal on empty topic

**Test:** Leave topic blank in Auto mode, click Generate.
**Expected:** A Gradio error modal appears with message "Auto mode requires a topic." — the server continues running normally.
**Why human:** `raise gr.Error(...)` behavior renders as a UI modal in Gradio; unit tests only confirm the exception is raised, not how Gradio displays it.

#### 5. Output clearing on second Generate click

**Test:** Complete one generation (or mock one), then click Generate again.
**Expected:** Output section (gallery, downloads) hides immediately before the new pipeline run begins.
**Why human:** The reset-first yield (line 69) is confirmed by `test_generate_yields_reset_first`, but the visual clearing in a live session with an existing result requires browser observation.

### Gaps Summary

No gaps found. All automated checks passed:

- `app.py` exists, is 193 lines (above 120-line minimum), and exports all required symbols
- All 9 `test_app.py` tests pass GREEN
- Full 122-test suite passes with zero failures (no regressions from prior phases)
- All 3 key links verified by grep against actual source
- All 9 requirement IDs (UI-01 through UI-07, SCRP-02, SCRP-03) satisfied with implementation evidence
- `gradio>=6.8,<7` in `requirements.txt`; gradio 6.8.0 installed and importable
- No blocker anti-patterns (one minor deprecation warning on `get_event_loop()`)

The sole reason for `human_needed` status is that 5 observable truths involve Gradio UI visibility behavior that requires a browser to confirm. The underlying code implementing those behaviors is correct and verified.

---

_Verified: 2026-03-05T16:15:00Z_
_Verifier: Claude (gsd-verifier)_
