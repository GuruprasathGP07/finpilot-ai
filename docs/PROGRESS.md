# FinPilot AI Progress

## Stage Status

| Stage | Status | Last Commit / Tag | Test Count |
| --- | --- | --- | --- |
| Stage 1 (`data_gen`) | done | `53791c1` | 8 |
| Stage 2 (`extraction`) | done | `a29d6d8` | 8 |
| Stage 3 (`validators`) | done | `a586e82` | 11 |
| Stage 0 (`regression gate`) | done | `stage-0-done` | 3 (total suite: 30) |
| Stage 5a (`database & API`) | not started | - | 0 |
| Stage 4 (`RAG`) | not started | - | 0 |
| Stage 6 (`agents`) | not started | - | 0 |
| Stage 7 (`React frontend`) | not started | - | 0 |
| Stage 7b (`UI redesign`) | not started | - | 0 |
| Stage 8 (`packaging`) | not started | - | 0 |

## Decisions Made

- `scripts/check_all.ps1` checks for `web\package.json` rather than bare `web\` because `web\` already exists as an empty placeholder directory before Stage 7.
- Golden regression tests read `bills_metadata.json` directly instead of calling `ensure_bills_json` so test runs never write into `data_gen/`.
- `scripts/check_all.ps1` runs the full `pytest` suite (including golden tests) and then runs `tests/test_golden_regression.py -v` explicitly as step (b) for clear golden reporting.

## Known Issues

- `fitz` deprecation `FutureWarning` from PyMuPDF during tests (`extraction/pdf_render.py` is frozen from Stage 2; left untouched per spec rule 12).
- SEED=7 held-out extraction has 3 `supplier_gstin` misreads on noisy scans (147/150), which propagate to 3 `invalid_gstin` false positives in full-pipeline validation.

## Next Step

- Stage 5a (Database and API) — awaiting user confirmation ("continue").
