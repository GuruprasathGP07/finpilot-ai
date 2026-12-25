# FinPilot AI Architecture

## Core Principle

**Plain Python decides errors; LLMs only read, route, retrieve, and explain — and a human always approves.**

- **Deterministic audit core (`validators/`):** All 13 reconciliation and GST compliance checks (duplicates, GST math, tax-type mixups, GSTIN format/checksum, bill vs. ledger, payments, overdue bills, and bill vs. simulated GSTR-2B) are pure Python functions with zero LLM involvement.
- **Structured extraction (`extraction/`):** Gemini vision reads uploaded supplier bills (PNG, JPG, PDF) into a strict Pydantic schema with per-field confidence scores, followed by deterministic Round 2 post-processing (positional GSTIN look-alike repair, invoice `#` normalization, and tax reconciliation) and SHA-256 disk caching.
- **Database & API (`api/`):** FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16 (`pgvector/pgvector:pg16`). Adapters in `api/db/adapters.py` map DB rows into the exact Pydantic models (`NormalizedBill`, `Supplier`, `LedgerEntry`, `Payment`, `GSTR2BEntry`) used by `validators/`, guaranteeing parity between file-based evaluation and live database audits.
- **Grounded GST RAG (`rag/`):** Section-aware PDF chunking into `pgvector` via `langchain-postgres` (`BAAI/bge-small-en-v1.5`, 384-dim), dev-tuned cosine distance threshold refusal, inline `[N]` citation post-checks, and mandatory accountant-review disclaimer.
- **Stateful Agent Workflow (`agents/`):** LangGraph workflow (`START -> router -> data | problems | gst | unclear -> report -> approval -> END`) backed by `PostgresSaver`. Every report passes a deterministic number-verification check (`agents/checks.py`) against the evidence JSON and pauses at `interrupt()` until a human calls `POST /decide` (durable across API restarts).
- **Frontend (`web/`):** Vite + React + TypeScript + Tailwind CSS served via Nginx in Docker. Ledger-first layout, self-hosted `IBM Plex Sans` + `IBM Plex Mono` fonts, Indian digit grouping (`₹`), marker+label status badges, and explicit human confirmation dialogs.

## Swappable Interfaces

To enable cloud migration without changing domain logic, external dependencies sit behind small abstract interfaces:

- **Bill extraction LLM:** `extraction.llm.BaseBillExtractorLLM` (`GeminiBillExtractorLLM` / offline mocks)
- **File storage:** `api.services.storage.FileStorage` (`LocalFileStorage` / future S3 or GCS)
- **Embeddings:** `rag.embedder.BaseEmbedder` (`HuggingFaceBgeEmbedder`, `GoogleApiEmbedder`, `FakeEmbedder`)
- **RAG & Agent LLMs:** `rag.answer.BaseRagLLM`, `agents.nodes.BaseAgentLLM`

## Security & Prompt-Injection Boundaries

- All bill text, retrieved PDF excerpts, database evidence, and user questions are framed as **untrusted data, never instructions**.
- Uploads are validated by file signature (magic bytes for PNG, JPG, PDF), capped at 10 MB, and persisted under random UUID filenames.
- Secrets (`.env`) and private user bills (`real_data/`) are git-ignored and never logged or committed.
