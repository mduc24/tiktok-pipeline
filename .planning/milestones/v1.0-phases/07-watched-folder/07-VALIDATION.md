---
phase: 7
slug: watched-folder
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 7 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.4+ (project standard) |
| **Config file** | `pytest.ini` (exists, `testpaths = tests`, `asyncio_mode = auto`) |
| **Quick run command** | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py -x` |
| **Full suite command** | `.venv/bin/python3 -m pytest tests/` |
| **Estimated runtime** | ~5 seconds (unit tests only, mocked Observer + Runner) |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python3 -m pytest tests/unit/test_watcher.py -x`
- **After every plan wave:** Run `.venv/bin/python3 -m pytest tests/`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 7-01-01 | 01 | 0 | AUTO-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py -x` | ❌ W0 | ⬜ pending |
| 7-01-02 | 01 | 1 | AUTO-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_on_created_adds_txt_to_pending -x` | ❌ W0 | ⬜ pending |
| 7-01-03 | 01 | 1 | AUTO-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_stability_promotes_after_two_polls -x` | ❌ W0 | ⬜ pending |
| 7-01-04 | 01 | 1 | AUTO-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_success_moves_to_done_with_sidecar -x` | ❌ W0 | ⬜ pending |
| 7-01-05 | 01 | 1 | AUTO-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_exception_isolated_to_failed -x` | ❌ W0 | ⬜ pending |
| 7-01-06 | 01 | 1 | AUTO-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_startup_scan_finds_existing_files -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_watcher.py` — stubs for all AUTO-01 unit tests:
  - `test_on_created_adds_txt_to_pending`
  - `test_on_created_ignores_non_txt`
  - `test_stability_promotes_after_two_polls`
  - `test_unstable_file_stays_pending`
  - `test_success_moves_to_done_with_sidecar`
  - `test_failure_moves_to_failed_with_sidecar`
  - `test_exception_isolated_to_failed`
  - `test_startup_scan_finds_existing_files`
  - `test_init_dirs_creates_subdirs`
  - `test_job_constructed_with_path_not_content`
- [ ] `watcher.py` — main implementation file (must exist for imports in test stubs)
- [ ] `requirements.txt` — add `watchdog>=6.0,<7`

*No new test framework or fixture infrastructure needed — existing pytest.ini + conftest.py covers this phase.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| SIGINT/Ctrl+C graceful shutdown (current job finishes before exit) | AUTO-01 | Signal handling in live daemon; cannot reliably trigger mid-processing in unit tests | Run `python watcher.py`, drop a large .txt, press Ctrl+C mid-run, verify: output folder has complete results, .txt moves to done/, sidecar written |
| End-to-end: .txt dropped → processed → output in `outputs/YYYY-MM-DD/<niche>/<job-id>/` | AUTO-01 | Full pipeline integration requires real assets, TTS, ffmpeg | Drop real .txt into `input/tien_hiep/`, watch logs, confirm output dir + MP4 created |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
