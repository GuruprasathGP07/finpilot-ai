/** Typed HTTP client for the FinPilot AI FastAPI backend. */

import type {
  AgentRunOut,
  AskOut,
  BillDetailOut,
  BillSummaryOut,
  DecideOut,
  DueThisWeekOut,
  ErrorResponse,
  FindingOut,
  FindingStatus,
  HealthOut,
  InvestigateOut,
  MetaOut,
  PaginatedResponse,
  SupplierBalanceOut,
  SupplierOut,
  UploadBillOut,
} from "./types";

const BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, init);
  } catch {
    throw new ApiClientError(
      0,
      "network_error",
      `Cannot reach FinPilot API at ${BASE_URL}. Please check that the server is running.`
    );
  }

  if (!response.ok) {
    let code = `http_${response.status}`;
    let message = response.statusText || "Request failed";
    try {
      const data = (await response.json()) as Partial<ErrorResponse>;
      if (data?.error?.code) code = data.error.code;
      if (data?.error?.message) message = data.error.message;
    } catch {
      // Fallback to HTTP status text when response is not JSON
    }
    throw new ApiClientError(response.status, code, message);
  }

  return (await response.json()) as T;
}

function buildQuery(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

export const api = {
  getHealth: (): Promise<HealthOut> => request<HealthOut>("/health"),

  getMeta: (): Promise<MetaOut> => request<MetaOut>("/meta"),

  getSuppliers: (limit = 100, offset = 0): Promise<PaginatedResponse<SupplierOut>> =>
    request<PaginatedResponse<SupplierOut>>(`/suppliers${buildQuery({ limit, offset })}`),

  getBills: (params?: {
    supplier_id?: string;
    date_from?: string;
    date_to?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedResponse<BillSummaryOut>> =>
    request<PaginatedResponse<BillSummaryOut>>(
      `/bills${buildQuery({
        supplier_id: params?.supplier_id,
        date_from: params?.date_from,
        date_to: params?.date_to,
        limit: params?.limit ?? 100,
        offset: params?.offset ?? 0,
      })}`
    ),

  getBill: (billId: string): Promise<BillDetailOut> =>
    request<BillDetailOut>(`/bills/${encodeURIComponent(billId)}`),

  uploadBill: (file: File): Promise<UploadBillOut> => {
    const form = new FormData();
    form.append("file", file);
    return request<UploadBillOut>("/bills/upload", {
      method: "POST",
      body: form,
    });
  },

  getBalances: (params?: {
    supplier_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedResponse<SupplierBalanceOut>> =>
    request<PaginatedResponse<SupplierBalanceOut>>(
      `/balances${buildQuery({
        supplier_id: params?.supplier_id,
        limit: params?.limit ?? 100,
        offset: params?.offset ?? 0,
      })}`
    ),

  getDueThisWeek: (params?: {
    supplier_id?: string;
    window_days?: number;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedResponse<DueThisWeekOut>> =>
    request<PaginatedResponse<DueThisWeekOut>>(
      `/due-this-week${buildQuery({
        supplier_id: params?.supplier_id,
        window_days: params?.window_days ?? 7,
        limit: params?.limit ?? 100,
        offset: params?.offset ?? 0,
      })}`
    ),

  getFindings: (params?: {
    error_type?: string;
    status?: FindingStatus | "";
    bill_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedResponse<FindingOut>> =>
    request<PaginatedResponse<FindingOut>>(
      `/findings${buildQuery({
        error_type: params?.error_type,
        status: params?.status || undefined,
        bill_id: params?.bill_id,
        limit: params?.limit ?? 200,
        offset: params?.offset ?? 0,
      })}`
    ),

  getFinding: (findingId: number): Promise<FindingOut> =>
    request<FindingOut>(`/findings/${findingId}`),

  investigate: (): Promise<InvestigateOut> =>
    request<InvestigateOut>("/investigate", { method: "POST" }),

  decideFinding: (
    findingId: number,
    decision: "approve" | "reject"
  ): Promise<FindingOut> =>
    request<FindingOut>(`/findings/${findingId}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    }),

  ask: (question: string, threadId?: string): Promise<AskOut> =>
    request<AskOut>("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, thread_id: threadId }),
    }),

  decideRun: (
    threadId: string,
    decision: "approve" | "reject"
  ): Promise<DecideOut> =>
    request<DecideOut>("/decide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ thread_id: threadId, decision }),
    }),

  getRuns: (limit = 50, offset = 0): Promise<PaginatedResponse<AgentRunOut>> =>
    request<PaginatedResponse<AgentRunOut>>(`/runs${buildQuery({ limit, offset })}`),
};
