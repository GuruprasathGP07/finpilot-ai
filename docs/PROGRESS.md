# FinPilot AI Progress

> **Multi-tenancy notice:** No real customer may be onboarded before Stage 10.

## Stage Status

| Stage | Status | Last Commit / Tag | Test Count |
| --- | --- | --- | --- |
| Stage 1 (`data_gen`) | done | `53791c1` | 8 |
| Stage 2 (`extraction`) | done | `a29d6d8` | 8 |
| Stage 3 (`validators`) | done | `a586e82` | 11 |
| Stage 0 (`regression gate`) | done | `stage-0-done` (`f155a95`) | 3 |
| Stage 5a (`database & API`) | done | `stage-5a-done` (`e7896ad`) | 10 |
| Stage 4 (`RAG`) | done | `stage-4-done` (`2a861a0`) | 5 |
| Stage 6 (`agents`) | done | `stage-6-done` (`20cd460`) | 5 offline + 1 live |
| Stage 7 (`React frontend`) | done | `stage-7-done` (`2086325`) | 10 vitest + 1 E2E smoke |
| Stage 7b (`UI redesign`) | done | `stage-7b-done` (`5b6f139`) | 50 pytest + 10 vitest + 1 E2E smoke |
| Stage 8 (`packaging`) | done | `stage-8-done` (`cb0d00f`) | 50 pytest + 10 vitest + 1 E2E smoke + Docker stack |
| Stage 9 (`auth, accounts, greeting`) | done | `stage-9-done` | 56 pytest + 13 vitest + 1 E2E smoke |

## Decisions Made

- `scripts/check_all.ps1` checks for `web\package.json` rather than bare `web\` because `web\` already exists as an empty placeholder directory before Stage 7.
- Golden regression tests read `bills_metadata.json` directly instead of calling `ensure_bills_json` so test runs never write into `data_gen/`.
- `scripts/check_all.ps1` runs full `pytest`, golden regression tests, frontend `npm test` + `npm run build`, and `scripts/smoke_e2e.py`.
- Put file uploads behind a small `FileStorage` ABC (`api/services/storage.py`) with `LocalFileStorage` so cloud object storage can be swapped in later.
- Stored `findings.evidence` as JSON `{"summary": ..., "values_compared": ...}` and `record_ids_key` as sorted comma-joined IDs with a unique constraint on `(error_type, record_ids_key)`.
- Cast `FindingRow.record_ids` to PostgreSQL `JSONB` in `GET /findings?bill_id=...` so SQLAlchemy 2.1 emits exact `@>` JSONB containment queries instead of `LIKE`.
- Omitted foreign keys on `ledger_entries.bill_id` and `payments.bill_id` so orphan ledger/payment rows load cleanly and are caught by deterministic validators.
- Added local fallback defaults in `docker-compose.yml` and `api/settings.py` so Postgres starts and connects even when `.env` omits DB variables.
- Downloaded 4 official CBIC/GST Council PDFs into `rag/corpus/` (git-ignored) and documented URLs and coverage gaps in `rag/sources.md`; added `rag/.cache/`, `agents/.cache/`, and `*.tsbuildinfo` to `.gitignore`.
- Tuned `distance_threshold = 0.3561` strictly on the 20-question dev split (`eval/rag_split.json`) and recorded it in `rag/config.json`; evaluated the 30-question test split once without re-tuning.
- Registered `live` and `slow` markers in `pytest.ini` with `addopts = -m "not live"` so live Gemini smoke tests stay opt-in (`pytest -m live`).
- Used `PostgresSaver.from_conn_string(...)` with `setup()` called during FastAPI lifespan so LangGraph `interrupt` / `Command(resume=...)` persists across process restarts.
- Stage 7b redesigned `web/` with a ledger-first warm neutral palette (`#F7F6F2` canvas, `#1E4E5F` single accent, WCAG AA/AAA contrast), self-hosted `IBM Plex Sans` + `IBM Plex Mono` fonts (zero CDN), marker+label `StatusBadge`, sticky tables/inspectors, accessible `ConfirmDialog`, keyboard-navigable rows, `prefers-reduced-motion`, and task-named navigation.
- Stage 8 `Dockerfile.api` and `.github/workflows/ci.yml` install CPU-only `torch` from PyTorch's CPU index; `web` healthcheck uses `127.0.0.1:80/healthz`.
- Stage 9 enforces Argon2id (`argon2-cffi`), HS256 JWT (`PyJWT`, 15m access, `JWT_SECRET` >= 32 chars required outside tests, passed at runtime in `docker-compose.yml`), 256-bit SHA-256-hashed 7d `HttpOnly`/`SameSite=Lax` refresh cookies scoped to `/auth` (rewritten to `/api/auth` by both Nginx and Vite `/api` proxies), single-origin `/api` proxy in both Nginx and Vite dev server, trusted-proxy-only `X-Forwarded-For` IP extraction (`TRUSTED_PROXY_HOSTS=web` in compose), and in-memory-only frontend access tokens (zero `localStorage`/`sessionStorage`).

## Known Issues

- No real customer may be onboarded before Stage 10 (single demo shop only; multi-tenancy not built yet).
- Chrome DevTools remote debugging was not enabled during Stage 7b (`DevToolsActivePort` not found), so visual audit and verification were performed via code review + Vitest + Vite build + E2E smoke.
- Existing Python deprecation warnings remain (PyMuPDF `fitz`, `langchain-community`, `alembic.ini`, Starlette per-request cookie deprecation in tests).
- SEED=7 held-out extraction has 3 `supplier_gstin` misreads on noisy scans (147/150), which propagate to 3 `invalid_gstin` false positives in full-pipeline validation.
- Stage 4 RAG test retrieval hit rate (`4/24 = 16.7%`) and wrong-refusal rate (`20/24 = 83.3%`) are weak due to missing standalone CBIC/GSTN/ICAI PDFs and dense-only top-4 retrieval over 1,906 statutory chunks.

## Next Step

- Stage 10 (Multi-tenancy) — awaiting user confirmation. Before testing the running Docker stack with Stage 9 auth, ensure `JWT_SECRET` (32+ chars) is set in `.env`, rebuild with `docker compose up --build -d`, and run `python scripts/create_admin.py`.
