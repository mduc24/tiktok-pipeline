---
phase: 6
slug: gradio-ui
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 6 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.4+ with pytest-asyncio |
| **Config file** | `pytest.ini` (exists — `asyncio_mode = auto`) |
| **Quick run command** | `.venv/bin/python3 -m pytest tests/unit/test_app.py -x -q` |
| **Full suite command** | `.venv/bin/python3 -m pytest tests/ -q` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python3 -m pytest tests/unit/test_app.py -x -q`
- **After every plan wave:** Run `.venv/bin/python3 -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 6-01-01 | 01 | 0 | SCRP-02 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_script_from_textarea -x` | ❌ W0 | ⬜ pending |
| 6-01-02 | 01 | 0 | SCRP-03 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_script_from_file -x` | ❌ W0 | ⬜ pending |
| 6-01-03 | 01 | 0 | SCRP-03 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_textarea_priority_over_file -x` | ❌ W0 | ⬜ pending |
| 6-01-04 | 01 | 0 | UI-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_niche_choices -x` | ❌ W0 | ⬜ pending |
| 6-02-01 | 02 | 1 | UI-04 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_generate_progress -x` | ❌ W0 | ⬜ pending |
| 6-02-02 | 02 | 1 | UI-05 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_gallery_populated -x` | ❌ W0 | ⬜ pending |
| 6-02-03 | 02 | 1 | UI-06 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_mp4_download -x` | ❌ W0 | ⬜ pending |
| 6-02-04 | 02 | 1 | UI-07 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_zip_created -x` | ❌ W0 | ⬜ pending |
| 6-03-01 | 03 | 2 | UI-04 | unit | `.venv/bin/python3 -m pytest tests/unit/test_app.py::test_concurrent_isolation -x` | ❌ W0 | ⬜ pending |
| 6-03-02 | 03 | 2 | UI-02 | manual | Launch app, set Auto mode, verify topic field visible only | N/A | ⬜ pending |
| 6-03-03 | 03 | 2 | UI-03 | manual | Launch app, set Manual mode, verify textarea + file upload visible | N/A | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_app.py` — stubs for SCRP-02, SCRP-03, UI-01, UI-04, UI-05, UI-06, UI-07
- [ ] Verify `gradio>=6.8,<7` in `pyproject.toml` or `requirements.txt`

*Note: `pytest.ini` with `asyncio_mode = auto` already exists from prior phases.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Auto mode shows topic field only | UI-02 | Gradio conditional visibility is browser-side; no headless test without playwright | Launch app, switch mode to Auto, confirm topic field visible, script fields hidden |
| Manual mode shows script textarea + file upload | UI-03 | Same as above | Launch app, switch mode to Manual, confirm script textarea and file upload visible, topic field hidden |
| Output section hidden on page load | UI-05 | Layout visibility state is browser-side | Open fresh page, confirm gallery/download buttons not visible before clicking Generate |
| Output cleared on second Generate click | UI-05 | Requires two sequential UI interactions | Run once, wait for gallery, click Generate again, confirm gallery clears immediately |
| gr.Warning banner shown on partial failure | UI-04 | Gradio warning banner is browser-rendered | Mock pipeline to return partial success, confirm yellow warning banner appears |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
