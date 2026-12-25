# FinPilot AI

FinPilot AI is a local-first GST compliance and supplier-bill reconciliation copilot for small Indian retail shops that buy inventory on credit. It reads uploaded supplier bills with Gemini Vision, reconciles them against the shop's supplier ledger, payment register, and simulated GSTR-2B using **plain Python deterministic validators**, answers GST compliance questions from official CBIC/GST Council PDFs with inline citations, and pauses every audit finding and AI report for explicit human approval before anything is accepted.

> **Privacy notice:** Uploaded supplier bills (`POST /bills/upload`) are sent to the Gemini API for structured field extraction. Never commit `.env` or private bills in `real_data/`.

---

## The Problem in Plain Words

A small shop buying stock from 20+ suppliers on 7-day or 15-day credit receives dozens of paper and PDF invoices every week. Mistakes happen constantly: a supplier bills the same delivery twice, charges IGST instead of CGST+SGST for an in-state purchase, prints a mistyped GSTIN, omits an invoice from GSTR-1 (blocking the shop's Input Tax Credit in GSTR-2B), or fails to credit a UPI/NEFT payment on the ledger. Catching these by hand takes hours, while letting an LLM "guess" whether a bill has an error is unreliable. FinPilot AI separates the two jobs: **deterministic Python checks find every discrepancy**, and **LLMs only read bill scans, route questions, retrieve cited GST law excerpts, and summarize verified evidence** for a human owner to approve or reject.

---

## Architecture

```mermaid
flowchart LR
    U["Shop Owner (React + Vite UI)"] -->|HTTP JSON / Multipart| API["FastAPI Backend (:8000)"]
    API -->|Upload PNG/JPG/PDF| EXT["Extraction Pipeline (Gemini Vision + Postprocess + Cache)"]
    EXT --> DB[("PostgreSQL 16 + pgvector")]
    API --> VAL["Plain-Python Validators (13 Rules + Balance Queries)"]
    VAL <--> DB
    API --> LG["LangGraph Agent (PostgresSaver Checkpointer)"]
    LG -->|data / problems| DB
    LG -->|gst| RAG["GST RAG (pgvector + BGE-small + Citations)"]
    RAG <--> DB
    LG -->|Number Check + Interrupt| API
    API -->|Approve / Reject| U
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for swappable interfaces and security boundaries, and [docs/API.md](docs/API.md) for the full REST API contract.

---

## Evaluation Results

All numbers below come verbatim from saved local evaluation files (reproducible with zero Gemini calls via `python scripts/make_results.py`, which regenerates [docs/results.md](docs/results.md)).

### 1. Bill Extraction (Stage 2)

| Run | Bills | Wrong Fields | `supplier_gstin` | All Other 8 Fields |
| --- | ---: | ---: | ---: | ---: |
| Baseline v1 (SEED=42) | 150 | 34 | 88.0% (132/150) | 98.7% (1184/1200) |
| Round 1 (SEED=42) | 150 | 7 | 96.0% (144/150) | 99.9% (1199/1200) |
| Round 2 (SEED=42) | 150 | 0 | 100.0% (150/150) | 100.0% (1200/1200) |
| Held-out (SEED=7) | 150 | 3 | 98.0% (147/150) | 100.0% (1200/1200) |

### 2. Deterministic Validators (Stage 3)

| Dataset & Mode | TP | FP | FN | Precision | Recall | F1 | Clean False Alarms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SEED=42 (rules only) | 104 | 0 | 0 | 100.0% | 100.0% | 100.0% | 0 |
| SEED=42 (full pipeline, round2) | 104 | 0 | 0 | 100.0% | 100.0% | 100.0% | 0 |
| SEED=7 held-out (rules only) | 104 | 0 | 0 | 100.0% | 100.0% | 100.0% | 0 |
| SEED=7 held-out (full pipeline) | 104 | 3 | 0 | 97.2% | 100.0% | 98.6% | 1 |
| SEED=11 held-out (rules only) | 104 | 0 | 0 | 100.0% | 100.0% | 100.0% | 0 |

### 3. GST RAG (Stage 4 — Test Split, n=30)

- Embedding model: `BAAI/bge-small-en-v1.5` | LLM: `gemini-2.5-flash` | Dev-tuned cosine distance threshold: `0.3561` | Live Gemini calls: `19`

| Metric | Value |
| --- | ---: |
| Retrieval hit rate (top-4, answerable) | 4/24 (16.7%) |
| Correct refusals (unanswerable) | 6/6 (100.0%) |
| Wrong refusals (answerable) | 20/24 (83.3%) |
| Citation validity rate (non-refused) | 4/4 (100.0%) |

### 4. LangGraph Router (Stage 6 — n=20)

- Model: `gemini-2.5-flash` | Accuracy: **20/20 (100.0%)**

| Expected \ Predicted | `data` | `problems` | `gst` | `unclear` |
| --- | ---: | ---: | ---: | ---: |
| `data` | 5 | 0 | 0 | 0 |
| `problems` | 0 | 5 | 0 | 0 |
| `gst` | 0 | 0 | 5 | 0 |
| `unclear` | 0 | 0 | 0 | 5 |

---

## Key Design Decisions

- **Rules detect; the LLM reads and explains:** All 13 compliance/reconciliation checks are deterministic Python (`validators/checks.py`). LLMs never decide whether an invoice has an error, and every generated agent report is checked by `agents/checks.py` to verify that every number appears in the underlying evidence JSON.
- **One error is reported once at its root cause:** Deduplication keys (`(error_type, sorted(record_ids))`) and root-cause validator isolation prevent cascading duplicate alerts across ledger, payment, and GSTR-2B checks, and re-running `/investigate` never overwrites prior human decisions.
- **Near-duplicate means "possible duplicate, review":** Fuzzy invoice matches within the configured date window and total tolerance are surfaced for human review rather than auto-rejected, avoiding false blocks on sequential invoices.
- **Human always approves:** Both findings (`POST /findings/{id}/decision`) and agent reports (LangGraph `interrupt` + `PostgresSaver` + `POST /decide`) stay open/pending until a human explicitly approves or rejects them.

---

## Honest Limitations

- **Synthetic benchmark:** The 150-bill datasets (SEED=42 dev, SEED=7 and SEED=11 held-out) are synthetically generated (`data_gen/`).
- **Generator and rules share assumptions:** Invoice layouts, date formats, and injected error patterns were designed alongside the deterministic rules; real-world supplier bills have far noisier formatting, handwritten notes, and varied credit-note conventions.
- **Extraction errors propagate into validators:** On SEED=7 held-out, 3 noisy-scan `supplier_gstin` misreads (147/150) directly produced the 3 `invalid_gstin` false positives in full-pipeline validation.
- **RAG recall on statutory legalese:** Only 4 consolidated official CBIC/GST Council PDFs were available via direct download (missing standalone notifications/circulars/FAQs), and dense-only top-4 bi-encoder retrieval over 1,906 statutory chunks yields `16.7%` test retrieval hit rate and `83.3%` wrong refusals (though `100%` refusal accuracy on unanswerable questions and `100%` citation validity).
- **Real bills evaluation:** FinPilot AI is tested on real shop bills only if you place your own private scans and `truth.csv` in `real_data/` (git-ignored) and run `python eval/real_bills_eval.py` locally.

---

## Future Work

- **Cloud deployment:** Swap `LocalFileStorage` for S3/GCS, deploy API + Postgres on Cloud Run / managed PostgreSQL, and add secret management.
- **Node API / BFF layer:** Optional Node/TypeScript edge layer for session auth and multi-channel notifications (WhatsApp/email alerts).
- **Multi-tenancy:** Per-shop tenant isolation (`shop_id` scoping across tables, uploads, and vector collections) with RBAC for owner vs. accountant roles.
- **Reranker and hybrid search:** Combine PostgreSQL full-text BM25 with pgvector dense retrieval plus a cross-encoder reranker and the full set of CBIC notifications/circulars to substantially lift RAG retrieval hit rate.
- **Monitoring & observability:** OpenTelemetry tracing, structured latency/token dashboards, and automated drift alerts on extraction confidence.

---

## Setup

### Option A: Docker Compose (Fresh Clone)

1. Copy `.env.example` to `.env` and fill in `GOOGLE_API_KEY` (and optional Postgres credentials):
   ```powershell
   copy .env.example .env
   ```
2. Start PostgreSQL (`pgvector/pgvector:pg16`), FastAPI (`:8000`), and React/Nginx (`:5173`):
   ```powershell
   docker compose up --build -d
   ```
3. Load the SEED=42 demo dataset (idempotent):
   ```powershell
   docker compose exec api python scripts/load_demo_data.py
   ```
   *(Or locally with your virtualenv: `.\.venv\Scripts\python.exe scripts\load_demo_data.py`)*
4. Open **http://localhost:5173** in your browser.

### Option B: Local Development (Windows PowerShell)

```powershell
# 1. Start PostgreSQL + pgvector
docker compose up -d db

# 2. Run Alembic migrations and load demo data
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\load_demo_data.py

# 3. Start API (:8000) in terminal 1
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000

# 4. Start Web (:5173) in terminal 2
cd web; npm ci; npm run dev
```

### Verification & Regression Gate

```powershell
# Runs pytest (offline/mocked), golden regression tests, vitest, vite build, and HTTP E2E smoke
powershell -ExecutionPolicy Bypass -File .\scripts\check_all.ps1
```

---

## 2-Minute Demo Script

1. Open **http://localhost:5173** — you land on **Bills** (`/bills`). Click any bill row (or press `Enter`) to inspect extracted fields, per-field confidence percentages, and line items in the right-hand panel.
2. Click **Upload Bill**, pick a supplier bill (PNG, JPG, or PDF under 10 MB). Watch the extracted bill appear with its read-check badge (`✓ Verified` or `▲ Possibly misread`) and automatic validator re-run notice.
3. Click **What I owe** (`/balances`) in the top navigation. Note the `"Dates are as of 2026-08-15 (demo data)"` banner, right-aligned Indian-grouped rupee balances (`₹`), overdue badges, and the **Due Within 7 Days** table below.
4. Click **Needs checking** (`/issues`). Click **Run Validators** if findings are not yet populated (`104` deterministic findings appear across all 13 checks). Filter by **Type** (e.g., `invalid gstin`), click a finding row to view evidence, compared values, and the linked source bill, then click **Approve** and confirm in the dialog.
5. Click **Ask about GST** (`/ask`). Ask *"How much do we owe suppliers this week?"* or *"Within how many days must a buyer pay a supplier to retain Input Tax Credit?"*. Inspect the grounded answer, citations (for GST questions), and `▲ pending approval` badge, then click **Approve Report** and verify it appears as `✓ approved` under **Recent Runs**.

---

## License

MIT — see [LICENSE](LICENSE).
