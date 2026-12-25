# FinPilot AI API (Stage 5a)

Base URL (local): `http://localhost:8000`
Interactive OpenAPI schema: `GET /openapi.json` and `GET /docs`.

> **Privacy notice:** Uploaded bills sent to `POST /bills/upload` are forwarded to the Gemini API for structured field extraction.

## Conventions

### Error format

All non-2xx responses use one JSON envelope:

```json
{
  "error": {
    "code": "finding_not_found",
    "message": "Finding 999 was not found."
  }
}
```

### Pagination format

All list endpoints accept `limit` (default `50`, range `1..500`) and `offset` (default `0`, `>= 0`) and return:

```json
{
  "items": [],
  "total": 0,
  "limit": 50,
  "offset": 0
}
```

---

## Endpoints

### `GET /health`
Returns API and PostgreSQL connectivity status.
- **200**: `{"status": "ok", "db": true}`
- **503**: `{"error": {"code": "db_unavailable", "message": "..."}}`

### `GET /meta`
Returns shop metadata and the fixed reference date used by all validator date calculations. The UI should display that dates are relative to `as_of_date`.
- **200**:
```json
{
  "shop_name": "Shree Ganesh Kirana & General Stores",
  "shop_state_code": "33",
  "as_of_date": "2026-08-15",
  "data_source": "demo (SEED=42)"
}
```

### `GET /suppliers`
Paginated list of suppliers ordered by `supplier_id`.
- **Query**: `limit`, `offset`
- **200**: `PaginatedResponse<SupplierOut>` (`supplier_id`, `name`, `gstin`, `state_code`, `state_name`, `credit_days`, `address`, `layout_id`).

### `GET /bills`
Paginated list of bills ordered by `bill_date DESC NULLS LAST, bill_id`.
- **Query**: `supplier_id`, `date_from` (`YYYY-MM-DD`), `date_to` (`YYYY-MM-DD`), `limit`, `offset`
- **200**: `PaginatedResponse<BillSummaryOut>` (includes `confidences`, `possibly_misread`, `source_file`, `extraction_mode`, `model_name`, `created_at`).

### `GET /bills/{bill_id}`
Returns one bill including `items` (ordered by `item_index`) and per-field confidence scores.
- **200**: `BillDetailOut`
- **404**: `bill_not_found`

### `GET /balances`
Returns per-supplier billed, paid, outstanding balance, and open record IDs computed by `validators.queries.get_supplier_balances`.
- **Query**: `supplier_id`, `limit`, `offset`
- **200**: `PaginatedResponse<SupplierBalanceOut>`

### `GET /due-this-week`
Returns unpaid or partially paid bills due between `as_of_date` and `as_of_date + window_days` computed by `validators.queries.get_due_this_week`.
- **Query**: `supplier_id`, `window_days` (default `7`, range `1..90`), `limit`, `offset`
- **200**: `PaginatedResponse<DueThisWeekOut>`

### `GET /findings`
Paginated list of deterministic validation findings ordered by `id`.
- **Query**: `error_type`, `status` (`open` | `approved` | `rejected`), `bill_id`, `limit`, `offset`
- **200**: `PaginatedResponse<FindingOut>` where `evidence` is `{"summary": "...", "values_compared": {...}}`.

### `GET /findings/{finding_id}`
Returns one validation finding by integer ID.
- **200**: `FindingOut`
- **404**: `finding_not_found`

### `POST /investigate`
Runs all Stage 3 deterministic validators on current PostgreSQL data and upserts findings by `(error_type, sorted(record_ids))`. Never resets `status` or `decided_at` of findings already `approved` or `rejected`.
- **200**:
```json
{
  "total_findings": 104,
  "new_findings": 104,
  "counts_by_type": {
    "amount_mismatch_against_gstr2b": 8
  }
}
```

### `POST /findings/{finding_id}/decision`
Records a human approve/reject decision on an open finding.
- **Body**: `{"decision": "approve"}` or `{"decision": "reject"}`
- **200**: updated `FindingOut` (`status` set to `approved` or `rejected`, `decided_at` timestamped)
- **404**: `finding_not_found`
- **409**: `already_decided` (if finding was already approved or rejected)
- **422**: `validation_error`

### `POST /bills/upload`
Multipart form upload (`file` field) for a supplier bill.
- Allowed types checked strictly by **file signature (magic bytes)**: PNG, JPG, PDF.
- Max size: **10 MB** (`10485760` bytes).
- Saved under `uploads/` with a random UUID filename (never uses the client filename).
- Runs the existing extraction pipeline (disk cache, prompt v2, plain-Python postprocess), stores the bill and line items with per-field confidence scores, then re-runs all validators.
- Sets `"possibly_misread"` in `flags` (and `possibly_misread: true`) when `len(supplier_gstin.strip()) != 15` or `confidences.supplier_gstin < 0.9`.
- **201**: `UploadBillOut` (`bill`, `flags`, `possibly_misread`, `from_cache`, `investigation`)
- **400**: `empty_file`
- **413**: `file_too_large`
- **415**: `unsupported_file_type`

---

## Agent Endpoints (Stage 6)

### `POST /ask`
Runs the LangGraph workflow (`router -> data | problems | gst | unclear -> report -> approval`) using `PostgresSaver` checkpointing, stores an `agent_runs` row, and pauses at human approval when applicable.
- **Body**: `{"question": "...", "thread_id": "optional-id"}`
- **200**:
```json
{
  "thread_id": "thr-1234567890ab",
  "route": "data",
  "report": "...",
  "citations": [],
  "flags": [],
  "status": "pending_approval"
}
```
  - `status` is one of `pending_approval`, `refused`, or `unclear`.
  - `flags` includes `"unverified_numbers"` if report number verification failed even after one regeneration.
- **409**: `thread_already_exists`

### `POST /decide`
Resumes an interrupted LangGraph thread with a human approval/rejection decision and updates `agent_runs`.
- **Body**: `{"thread_id": "thr-1234567890ab", "decision": "approve"}` (`"approve"` or `"reject"`)
- **200**: `{"thread_id": "thr-1234567890ab", "status": "approved"}` (`"approved"` or `"rejected"`)
- **404**: `thread_not_found`
- **409**: `already_decided`

### `GET /runs`
Paginated list of recent `agent_runs` ordered by `created_at DESC`.
- **Query**: `limit`, `offset`
- **200**: `PaginatedResponse<AgentRunOut>`

---

## Authentication, Accounts & Overview (Stage 9)

All endpoints except `GET /health`, `POST /auth/login`, and `POST /auth/refresh` require `Authorization: Bearer <access_token>`.
Access tokens are HS256 JWTs (15 min expiry, signed with `JWT_SECRET` ≥ 32 chars). Refresh tokens are 256-bit random values stored as SHA-256 hashes (7 days, `HttpOnly`, `SameSite=Lax`, scoped to `/auth` — proxied to `/api/auth` behind Nginx/Vite), rotated on every refresh with automatic full-user revocation on reuse.
While `must_change_password` is `true`, only `GET /auth/me`, `POST /auth/change-password`, and `POST /auth/logout` are allowed (`403` `password_change_required` otherwise).

### `POST /auth/login`
- **Body**: `{"email": "...", "password": "..."}`
- **200**: `AuthTokenOut` (`access_token`, `expires_in`, `user`) + sets HttpOnly refresh cookie.
- **401**: `invalid_credentials` (`"Incorrect email or password"`)
- **429**: `rate_limited` (after 5 failed logins per email or IP in 15 minutes; `X-Forwarded-For` is trusted only from configured `TRUSTED_PROXY_HOSTS`).

### `POST /auth/refresh`
Rotates the refresh cookie and returns a fresh `AuthTokenOut`. Reusing a rotated token revokes all tokens for that user (`401` `refresh_token_reused`).

### `POST /auth/logout`
Revokes the active refresh token and clears the cookie.

### `GET /auth/me`
Returns the current `AuthUserOut`.

### `POST /auth/change-password`
- **Body**: `{"current_password": "...", "new_password": "..."}` (min 10 chars)
- **200**: `AuthTokenOut` with `must_change_password: false` and rotated tokens.

### `GET /overview`
Requires active authenticated user. Returns home-screen summary numbers from existing validator queries: `outstanding`, `due_this_week_amount`, `due_this_week_suppliers`, `overdue_amount`, `overdue_count`, `open_findings_count`, `findings_awaiting_decision`, `as_of_date`.

### Admin Endpoints (`role = admin` only; `403` `admin_required` for owners)
- `POST /admin/users` (`{"email", "full_name"}`) → **201** `AdminTempPasswordOut` (14-char `temporary_password` returned once, `must_change_password=true`)
- `GET /admin/users` → `PaginatedResponse<AdminUserOut>`
- `POST /admin/users/{id}/reset-password` → `AdminTempPasswordOut` (new 14-char temp password returned once, revokes existing refresh tokens)
- `POST /admin/users/{id}/disable` → `AdminUserOut` (`is_active=false`, revokes all refresh tokens)
- `GET /admin/shops` → `PaginatedResponse<AdminShopOut>`
- `POST /admin/shops` (`{"shop_name", "state_code", "gstin?", "timezone?", "owner_email", "owner_full_name"}`) → **201** `AdminCreateShopOut` (creates an isolated shop and its owner account together, returning the 14-char `temporary_password` once)

---

## Per-Shop Isolation & Data Entry (Stage 10)

Every operational table (`suppliers`, `bills`, `line_items`, `ledger_entries`, `payments`, `gstr2b_entries`, `findings`, `agent_runs`) and uploaded file (`uploads/<shop_id>/<uuid>.<ext>`) is scoped to `shop_id`, which is **always** taken from the authenticated user via `TenantRepository` (never from request parameters). Accessing another shop's record ID or file returns **404** (never 403). The GST RAG corpus stays shared and read-only.

Real shops run validators with `shop.state_code` and `as_of_date = today` in `shop.timezone`; the demo shop (`is_demo = true`) keeps fixed `as_of_date = 2026-08-15` so golden regression parity stays unchanged. Every create, edit, deactivate, delete, import, and decision writes an `audit_log` entry scoped to `shop_id`.

### Suppliers
- `GET /suppliers` (`include_inactive=true|false`, `limit`, `offset`) → `PaginatedResponse<SupplierOut>`
- `POST /suppliers` (`{"name", "gstin", "state_code", "state_name?", "credit_days": 7|15, "address?"}`) → **201** `SupplierOut` (`422` `invalid_gstin` if checksum fails; `409` `duplicate_gstin` within the same shop)
- `PUT /suppliers/{supplier_id}` → **200** `SupplierOut`
- `POST /suppliers/{supplier_id}/deactivate` → **200** `SupplierOut` (`is_active = false`)

### Bill File Viewer & Review Edit
- `GET /bills/{bill_id}/file` → streams the shop's uploaded bill image/PDF (`404` for other shops or missing files)
- `PUT /bills/{bill_id}` → edits extracted header fields while preserving `original_extracted`, recording `edited_by_user_id`, `edited_at`, and `edit_history`, then re-running validators → **200** `BillEditOut` (`{"bill", "investigate"}`)

### Ledger Entries, Payments & GSTR-2B
- `GET /ledger-entries`, `POST /ledger-entries`, `PUT /ledger-entries/{entry_id}`, `DELETE /ledger-entries/{entry_id}`
- `GET /payments`, `POST /payments` (against a supplier or specific `bill_id`), `PUT /payments/{payment_id}`, `DELETE /payments/{payment_id}`
- `GET /gstr2b-entries`

### CSV & GSTR-2B Imports (`kind` ∈ `ledger` | `payments` | `gstr2b`)
- `GET /imports/templates/{kind}` → downloadable `text/csv` template
- `POST /imports/{kind}/preview` (multipart `file`) → **200** `ImportPreviewOut` (row-level `valid` / `duplicate` / `error` status; **saves nothing**)
- `POST /imports/{kind}/confirm` (multipart `file`) → **200** `ImportConfirmOut` (`imported_count`, `skipped_duplicates`, `skipped_errors`)
- Official GST Portal Form GSTR-2B JSON parser is stubbed in `api/services/imports.py:parse_official_gstr2b_json()` pending a verified anonymized sample file.

### Overview Onboarding Fields
`GET /overview` additionally returns `suppliers_count`, `bills_count`, `ledger_entries_count`, `findings_total_count`, and `is_demo_shop` so empty new shops display a guided 4-step onboarding checklist.
