---
phase: 5
slug: pipeline-orchestration-cli
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.4.2 + pytest-asyncio 0.24+ |
| **Config file** | `pytest.ini` (root; `asyncio_mode = auto`, `testpaths = tests`) |
| **Quick run command** | `.venv/bin/python3 -m pytest tests/unit/test_runner.py tests/unit/test_main_cli.py -x -q` |
| **Full suite command** | `.venv/bin/python3 -m pytest tests/ -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python3 -m pytest tests/unit/test_runner.py tests/unit/test_main_cli.py -x -q`
- **After every plan wave:** Run `.venv/bin/python3 -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 5-01-01 | 01 | 0 | SCRP-04, AUTO-02 | unit | `.venv/bin/python3 -m pytest tests/unit/test_runner.py -x -q` | ❌ W0 | ⬜ pending |
| 5-01-02 | 01 | 1 | AUTO-02 | unit | `.venv/bin/python3 -m pytest tests/unit/test_runner.py::test_failed_slides_in_result -x` | ❌ W0 | ⬜ pending |
| 5-01-03 | 01 | 1 | AUTO-02 | unit | `.venv/bin/python3 -m pytest tests/unit/test_runner.py::test_partial_failure_continues -x` | ❌ W0 | ⬜ pending |
| 5-02-01 | 02 | 0 | SCRP-04 | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py -x -q` | ❌ W0 | ⬜ pending |
| 5-02-02 | 02 | 1 | SCRP-04 | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_invalid_niche_exits_2 tests/unit/test_main_cli.py::test_mutually_exclusive_args tests/unit/test_main_cli.py::test_missing_script_file_exits_2 -x` | ❌ W0 | ⬜ pending |
| 5-02-03 | 02 | 1 | AUTO-02 | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_summary_report_format tests/unit/test_main_cli.py::test_quiet_flag tests/unit/test_main_cli.py::test_pipeline_failure_exit_1 -x` | ❌ W0 | ⬜ pending |
| 5-02-04 | 02 | 2 | SCRP-04, AUTO-02 | integration | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_cli_topic_mode tests/unit/test_main_cli.py::test_cli_script_mode -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_runner.py` — stubs for AUTO-02 (PipelineRunner unit tests: partial failure, on_progress, result fields)
- [ ] `tests/unit/test_main_cli.py` — stubs for SCRP-04 + AUTO-02 (CLI validation, summary format, exit codes, quiet flag)

*No new fixture infrastructure needed — `tmp_path` from pytest and `unittest.mock.patch` cover all test patterns. Existing `conftest.py` `tmp_path_outputs` fixture reusable.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| End-to-end `python main.py --niche selfhelp --topic "mindfulness"` produces real MP4 | SCRP-04 | Requires live Gemini API + Pexels API + FFmpeg | Run `python main.py --niche selfhelp --topic "mindfulness"` and verify output directory contains `video.mp4` and slide PNGs |
| End-to-end `python main.py --niche tien_hiep --script tests/fixtures/sample_script.txt` produces MP4 without Gemini call | SCRP-04 | Requires live Pexels API + FFmpeg; Gemini mock validation | Run with `--script` and verify no Gemini API call occurs in logs |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
