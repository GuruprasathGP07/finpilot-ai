# FinPilot AI Progress

## Stage Status

| Stage | Status | Last Commit / Tag | Test Count |
| --- | --- | --- | --- |
| Stage 1 (`data_gen`) | done | `53791c1` | 8 |
| Stage 2 (`extraction`) | done | `a29d6d8` | 8 |
| Stage 3 (`validators`) | done | `a586e82` | 11 |
| Stage 0 (`regression gate`) | done | `stage-0-done` (`f155a95`) | 3 |
| Stage 5a (`database & API`) | done | `stage-5a-done` | 10 (total suite: 40) |
| Stage 4 (`RAG`) | not started | - | 0 |
| Stage 6 (`agents`) | not started | - | 0 |
| Stage 7 (`React frontend`) | not started | - | 0 |
| Stage 7b (`UI redesign`) | not started | - | 0 |
| Stage 8 (`packaging`) | not started | - | 0 |

## Decisions Made

- `scripts/check_all.ps1` checks for `web\package.json` rather than bare `web\` because `web\` already exists as an empty placeholder directory before Stage 7.
- Golden regression tests read `bills_metadata.json` directly instead of calling `ensure_bills_json` so test runs never write into `data_gen/`.
- `scripts/check_all.ps1` runs the full `pytest` suite (including golden tests) and then runs `tests/test_golden_regression.py -v` explicitly as step (b) for clear golden reporting.
- Put file uploads behind a small `FileStorage` ABC (`api/services/storage.py`) with `LocalFileStorage` so cloud object storage can be swapped in later.
- Stored `findings.evidence` as JSON `{"summary": ..., "values_compared": ...}` and `record_ids_key` as sorted comma-joined IDs with a unique constraint on `(error_type, record_ids_key)`.
- Cast `FindingRow.record_ids` to PostgreSQL `JSONB` in `GET /findings?bill_id=...` so SQLAlchemy 2.1 emits exact `@>` JSONB containment queries instead of `LIKE`.
- Omitted foreign keys on `ledger_entries.bill_id` and `payments.bill_id` so orphan ledger/payment rows load cleanly and are caught by deterministic validators.
- Added local fallback defaults in `docker-compose.yml` and `api/settings.py` so Postgres starts and connects even when `.env` omits DB variables.

## Known Issues

- `fitz` deprecation `FutureWarning` from PyMuPDF during tests (`extraction/pdf_render.py` is frozen from Stage 2; left untouched per spec rule 12).
- `alembic/config.py` emits a `DeprecationWarning` about `path_separator` not being set in `alembic.ini` (`version_path_separator = os` is set; harmless).
- SEED=7 held-out extraction has 3 `supplier_gstin` misreads on noisy scans (147/150), which propagate to 3 `invalid_gstin` false positives in full-pipeline validation.

## Next Step

- Stage 4 (RAG) — awaiting user confirmation ("continue") and official GST PDFs placed in `rag/corpus/` with source URLs.
