---
status: complete
phase: 02-asset-layer
source: [02-01-SUMMARY.md, 02-02-SUMMARY.md, 02-03-SUMMARY.md]
started: 2026-03-05T10:30:00Z
updated: 2026-03-05T10:45:00Z
---

## Current Test
<!-- OVERWRITE each test - shows where we are -->

[testing complete]

## Tests

### 1. Full unit test suite passes
expected: Run `pytest` from the project root. All 64 tests should pass with no failures or errors.
result: pass

### 2. pipeline package imports work
expected: Run `python -c "from pipeline import ImageFetcher, AssetFetcher, AudioGen; print('OK')"`. Should print OK with no ImportError.
result: pass

### 3. ImageFetcher niche routing (unit-visible)
expected: selfhelp routes to Pexels, tien_hiep/ngon_tinh route to gen.pollinations.ai — 9 tests pass.
result: pass

### 4. AudioGen voice routing (unit-visible)
expected: tien_hiep uses vi-VN-NamMinhNeural, ngon_tinh/selfhelp use vi-VN-HoaiMyNeural — 8 tests pass.
result: pass

### 5. AssetFetcher failure isolation
expected: One slide failing does not cancel others — test_one_slide_failure_does_not_cancel_others passes.
result: pass

### 6. PipelineError threshold
expected: >30% failures raises PipelineError — test_30pct_failure_raises and test_exactly_30pct_does_not_raise pass.
result: pass

## Summary

total: 6
passed: 6
issues: 0
pending: 0
skipped: 0

## Gaps

[none yet]
