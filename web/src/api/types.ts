/** TypeScript types mirroring api/schemas.py and docs/API.md. */

export interface ErrorDetail {
  code: string;
  message: string;
}

export interface ErrorResponse {
  error: ErrorDetail;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface HealthOut {
  status: string;
  db: boolean;
}

export interface MetaOut {
  shop_name: string;
  shop_state_code: string;
  as_of_date: string;
  data_source: string;
  first_name: string;
  timezone: string;
  server_time: string;
}

export interface OverviewOut {
  outstanding: number;
  due_this_week_amount: number;
  due_this_week_suppliers: number;
  overdue_amount: number;
  overdue_count: number;
  open_findings_count: number;
  findings_awaiting_decision: number;
  as_of_date: string;
  suppliers_count: number;
  bills_count: number;
  ledger_entries_count: number;
  findings_total_count: number;
  is_demo_shop: boolean;
}

export interface SupplierOut {
  supplier_id: string;
  name: string;
  gstin: string;
  state_code: string;
  state_name: string;
  credit_days: number;
  address: string;
  layout_id: number;
  is_active: boolean;
}

export interface SupplierCreateIn {
  name: string;
  gstin: string;
  state_code: string;
  state_name?: string;
  credit_days: 7 | 15;
  address?: string;
}

export interface SupplierUpdateIn {
  name?: string;
  gstin?: string;
  state_code?: string;
  state_name?: string;
  credit_days?: 7 | 15;
  address?: string;
}

export interface LineItemOut {
  id: number;
  item_index: number;
  description: string;
  hsn_code: string | null;
  quantity: number | null;
  unit_price: number | null;
  taxable_value: number | null;
  gst_rate: number | null;
  cgst: number | null;
  sgst: number | null;
  igst: number | null;
  line_total: number | null;
  confidences: Record<string, number>;
}

export interface BillSummaryOut {
  bill_id: string;
  source_file: string | null;
  invoice_number: string;
  bill_date: string | null;
  due_date: string | null;
  supplier_id: string | null;
  supplier_name: string;
  supplier_gstin: string;
  supplier_state_code: string | null;
  buyer_gstin: string | null;
  subtotal: number | null;
  cgst_total: number | null;
  sgst_total: number | null;
  igst_total: number | null;
  tax_total: number | null;
  grand_total: number | null;
  confidences: Record<string, number>;
  possibly_misread: boolean;
  extraction_mode: string | null;
  model_name: string | null;
  created_at: string;
}

export interface BillEditHistoryEntry {
  field: string;
  old_value: unknown;
  new_value: unknown;
  edited_by_user_id: number;
  edited_by_email?: string;
  edited_at: string;
}

export interface BillDetailOut extends BillSummaryOut {
  items: LineItemOut[];
  original_extracted?: Record<string, unknown> | null;
  edited_by_user_id?: number | null;
  edited_at?: string | null;
  edit_history?: BillEditHistoryEntry[];
}

export interface BillUpdateIn {
  invoice_number?: string;
  bill_date?: string | null;
  due_date?: string | null;
  supplier_name?: string;
  supplier_gstin?: string;
  supplier_state_code?: string | null;
  buyer_gstin?: string | null;
  subtotal?: number | null;
  cgst_total?: number | null;
  sgst_total?: number | null;
  igst_total?: number | null;
  tax_total?: number | null;
  grand_total?: number | null;
}

export interface BillEditOut {
  bill: BillDetailOut;
  investigation: InvestigateOut;
}

export interface LedgerEntryOut {
  ledger_id: string;
  bill_id: string | null;
  invoice_number: string;
  supplier_id: string;
  entry_date: string;
  due_date: string;
  amount: number;
  paid_amount: number;
  status: "paid" | "unpaid" | "partial";
}

export interface LedgerEntryCreateIn {
  supplier_id: string;
  invoice_number: string;
  entry_date: string;
  due_date: string;
  amount: number;
  paid_amount?: number;
  status?: "paid" | "unpaid" | "partial";
  bill_id?: string | null;
}

export interface PaymentOut {
  payment_id: string;
  bill_id: string;
  supplier_id: string;
  payment_date: string;
  amount: number;
  mode: "UPI" | "NEFT" | "RTGS" | "CHEQUE";
  reference: string;
}

export interface PaymentCreateIn {
  supplier_id: string;
  bill_id?: string;
  payment_date: string;
  amount: number;
  mode?: "UPI" | "NEFT" | "RTGS" | "CHEQUE";
  reference?: string;
}

export interface GSTR2BEntryOut {
  gstr2b_id: string;
  supplier_gstin: string;
  supplier_name: string;
  invoice_number: string;
  invoice_date: string;
  taxable_value: number;
  cgst: number;
  sgst: number;
  igst: number;
  invoice_value: number;
}

export type ImportKind = "ledger" | "payments" | "gstr2b";

export interface ImportPreviewOut {
  kind: ImportKind;
  total_rows: number;
  valid_count: number;
  duplicate_count: number;
  error_count: number;
  valid_rows: Array<Record<string, unknown>>;
  duplicate_rows: Array<Record<string, unknown>>;
  error_rows: Array<Record<string, unknown>>;
}

export interface ImportConfirmOut {
  kind: ImportKind;
  inserted: number;
  skipped_duplicates: number;
  error_count: number;
  error_rows: Array<Record<string, unknown>>;
}

export interface FindingEvidenceOut {
  summary: string;
  values_compared: Record<string, unknown>;
}

export type FindingStatus = "open" | "approved" | "rejected";

export interface FindingOut {
  id: number;
  error_type: string;
  record_ids: string[];
  evidence: FindingEvidenceOut;
  status: FindingStatus;
  decided_at: string | null;
  created_at: string;
}

export interface DecisionIn {
  decision: "approve" | "reject";
}

export interface SupplierBalanceOut {
  supplier_id: string;
  supplier_name: string;
  total_billed: number;
  total_paid: number;
  outstanding_balance: number;
  open_records: string[];
}

export interface DueThisWeekOut {
  bill_id: string;
  invoice_number: string;
  supplier_id: string | null;
  supplier_name: string;
  bill_date: string;
  due_date: string;
  days_until_due: number;
  grand_total: number;
  paid_amount: number;
  remaining_due: number;
}

export interface InvestigateOut {
  total_findings: number;
  new_findings: number;
  counts_by_type: Record<string, number>;
}

export interface UploadBillOut {
  bill: BillDetailOut;
  flags: string[];
  possibly_misread: boolean;
  from_cache: boolean;
  investigation: InvestigateOut;
}

export interface CitationOut {
  document: string;
  section: string;
  page: number;
  excerpt: string;
}

export type AgentRoute = "data" | "problems" | "gst" | "unclear";
export type AskStatus = "pending_approval" | "refused" | "unclear";
export type AgentRunStatus =
  | "pending_approval"
  | "approved"
  | "rejected"
  | "refused"
  | "unclear";

export interface AskIn {
  question: string;
  thread_id?: string;
}

export interface AskOut {
  thread_id: string;
  route: AgentRoute;
  report: string;
  citations: CitationOut[];
  flags: string[];
  status: AskStatus;
}

export interface DecideIn {
  thread_id: string;
  decision: "approve" | "reject";
}

export interface DecideOut {
  thread_id: string;
  status: "approved" | "rejected";
}

export interface AgentRunOut {
  thread_id: string;
  question: string;
  route: string;
  report: string;
  citations: CitationOut[];
  flags: string[];
  decision: string | null;
  status: AgentRunStatus;
  created_at: string;
  decided_at: string | null;
}

export type UserRole = "admin" | "owner";

export interface AuthUserOut {
  id: number;
  email: string;
  full_name: string;
  first_name: string;
  role: UserRole;
  shop_id: number;
  shop_name: string;
  timezone: string;
  must_change_password: boolean;
  is_active: boolean;
  last_login_at: string | null;
}

export interface AuthTokenOut {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: AuthUserOut;
}

export interface AdminUserOut {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  shop_id: number;
  must_change_password: boolean;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface AdminTempPasswordOut {
  user: AdminUserOut;
  temporary_password: string;
}

export interface AdminShopOut {
  id: number;
  name: string;
  state_code: string;
  gstin: string | null;
  timezone: string;
  is_demo: boolean;
  created_at: string;
}

export interface AdminCreateShopIn {
  shop_name: string;
  state_code: string;
  gstin?: string | null;
  timezone?: string;
  owner_email: string;
  owner_full_name: string;
}

export interface AdminCreateShopOut {
  shop: AdminShopOut;
  user: AdminUserOut;
  temporary_password: string;
}
