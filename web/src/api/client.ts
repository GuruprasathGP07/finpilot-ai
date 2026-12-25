/** Typed HTTP client with in-memory Bearer token and single silent refresh on 401. */

import {
  buildAuthHeaders,
  clearAccessToken,
  notifySessionExpired,
  setAccessToken,
} from "../lib/authToken";
import type {
  AdminCreateShopIn,
  AdminCreateShopOut,
  AdminShopOut,
  AdminTempPasswordOut,
  AdminUserOut,
  AgentRunOut,
  AskOut,
  AuthTokenOut,
  AuthUserOut,
  BillDetailOut,
  BillEditOut,
  BillSummaryOut,
  BillUpdateIn,
  DecideOut,
  DueThisWeekOut,
  ErrorResponse,
  FindingOut,
  FindingStatus,
  GSTR2BEntryOut,
  HealthOut,
  ImportConfirmOut,
  ImportKind,
  ImportPreviewOut,
  InvestigateOut,
  LedgerEntryCreateIn,
  LedgerEntryOut,
  MetaOut,
  OverviewOut,
  PaginatedResponse,
  PaymentCreateIn,
  PaymentOut,
  SupplierBalanceOut,
  SupplierCreateIn,
  SupplierOut,
  SupplierUpdateIn,
  UploadBillOut,
} from "./types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/+$/, "");

const NO_REFRESH_PATHS = new Set(["/auth/login", "/auth/refresh", "/auth/logout", "/health"]);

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

let inFlightRefresh: Promise<boolean> | null = null;

async function trySilentRefresh(): Promise<boolean> {
  if (inFlightRefresh) {
    return inFlightRefresh;
  }
  inFlightRefresh = (async () => {
    try {
      const resp = await fetch(`${BASE_URL}/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      if (!resp.ok) {
        clearAccessToken();
        return false;
      }
      const data = (await resp.json()) as AuthTokenOut;
      setAccessToken(data.access_token);
      return true;
    } catch {
      clearAccessToken();
      return false;
    } finally {
      inFlightRefresh = null;
    }
  })();
  return inFlightRefresh;
}

async function parseError(response: Response): Promise<ApiClientError> {
  let code = `http_${response.status}`;
  let message = response.statusText || "Request failed";
  try {
    const data = (await response.json()) as Partial<ErrorResponse>;
    if (data?.error?.code) code = data.error.code;
    if (data?.error?.message) message = data.error.message;
  } catch {
    // Non-JSON error body
  }
  return new ApiClientError(response.status, code, message);
}

async function request<T>(path: string, init?: RequestInit, allowRefresh = true): Promise<T> {
  const headers = new Headers(init?.headers);
  const authHeaders = buildAuthHeaders();
  if (authHeaders.Authorization && !headers.has("Authorization")) {
    headers.set("Authorization", authHeaders.Authorization);
  }

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiClientError(
      0,
      "network_error",
      "Cannot reach FinPilot API. Please check that the server is running."
    );
  }

  const basePath = path.split("?")[0];
  if (response.status === 401 && allowRefresh && !NO_REFRESH_PATHS.has(basePath)) {
    const refreshed = await trySilentRefresh();
    if (refreshed) {
      return request<T>(path, init, false);
    }
    notifySessionExpired();
  }

  if (!response.ok) {
    throw await parseError(response);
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
  getHealth: (): Promise<HealthOut> => request<HealthOut>("/health", undefined, false),

  // Auth
  login: (email: string, password: string): Promise<AuthTokenOut> =>
    request<AuthTokenOut>(
      "/auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      },
      false
    ),

  refresh: (): Promise<AuthTokenOut> =>
    request<AuthTokenOut>("/auth/refresh", { method: "POST" }, false),

  logout: (): Promise<{ status: string }> =>
    request<{ status: string }>("/auth/logout", { method: "POST" }, false),

  getMe: (): Promise<AuthUserOut> => request<AuthUserOut>("/auth/me"),

  changePassword: (currentPassword: string, newPassword: string): Promise<AuthTokenOut> =>
    request<AuthTokenOut>("/auth/change-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
      }),
    }),

  // Admin
  adminListUsers: (limit = 100, offset = 0): Promise<PaginatedResponse<AdminUserOut>> =>
    request<PaginatedResponse<AdminUserOut>>(`/admin/users${buildQuery({ limit, offset })}`),

  adminCreateUser: (email: string, fullName: string): Promise<AdminTempPasswordOut> =>
    request<AdminTempPasswordOut>("/admin/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, full_name: fullName }),
    }),

  adminResetPassword: (userId: number): Promise<AdminTempPasswordOut> =>
    request<AdminTempPasswordOut>(`/admin/users/${userId}/reset-password`, {
      method: "POST",
    }),

  adminDisableUser: (userId: number): Promise<AdminUserOut> =>
    request<AdminUserOut>(`/admin/users/${userId}/disable`, {
      method: "POST",
    }),

  adminListShops: (limit = 100, offset = 0): Promise<PaginatedResponse<AdminShopOut>> =>
    request<PaginatedResponse<AdminShopOut>>(`/admin/shops${buildQuery({ limit, offset })}`),

  adminCreateShop: (payload: AdminCreateShopIn): Promise<AdminCreateShopOut> =>
    request<AdminCreateShopOut>("/admin/shops", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  // App data
  getMeta: (): Promise<MetaOut> => request<MetaOut>("/meta"),

  getOverview: (): Promise<OverviewOut> => request<OverviewOut>("/overview"),

  getSuppliers: (
    limit = 100,
    offset = 0,
    includeInactive = true
  ): Promise<PaginatedResponse<SupplierOut>> =>
    request<PaginatedResponse<SupplierOut>>(
      `/suppliers${buildQuery({ limit, offset, include_inactive: includeInactive ? "true" : "false" })}`
    ),

  createSupplier: (payload: SupplierCreateIn): Promise<SupplierOut> =>
    request<SupplierOut>("/suppliers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateSupplier: (supplierId: string, payload: SupplierUpdateIn): Promise<SupplierOut> =>
    request<SupplierOut>(`/suppliers/${encodeURIComponent(supplierId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deactivateSupplier: (supplierId: string): Promise<SupplierOut> =>
    request<SupplierOut>(`/suppliers/${encodeURIComponent(supplierId)}/deactivate`, {
      method: "POST",
    }),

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

  updateBill: (billId: string, payload: BillUpdateIn): Promise<BillEditOut> =>
    request<BillEditOut>(`/bills/${encodeURIComponent(billId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  fetchBillFileBlob: async (billId: string): Promise<{ blobUrl: string; contentType: string }> => {
    const authHeaders = buildAuthHeaders();
    const doFetch = () =>
      fetch(`${BASE_URL}/bills/${encodeURIComponent(billId)}/file`, {
        headers: authHeaders.Authorization ? { Authorization: authHeaders.Authorization } : undefined,
        credentials: "include",
      });
    let resp = await doFetch();
    if (resp.status === 401) {
      const refreshed = await trySilentRefresh();
      if (refreshed) {
        const refreshedHeaders = buildAuthHeaders();
        resp = await fetch(`${BASE_URL}/bills/${encodeURIComponent(billId)}/file`, {
          headers: refreshedHeaders.Authorization
            ? { Authorization: refreshedHeaders.Authorization }
            : undefined,
          credentials: "include",
        });
      }
    }
    if (!resp.ok) {
      throw await parseError(resp);
    }
    const blob = await resp.blob();
    return {
      blobUrl: URL.createObjectURL(blob),
      contentType: resp.headers.get("content-type") || blob.type || "application/octet-stream",
    };
  },

  // Ledger entries & Payments
  getLedgerEntries: (params?: {
    supplier_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedResponse<LedgerEntryOut>> =>
    request<PaginatedResponse<LedgerEntryOut>>(
      `/ledger-entries${buildQuery({
        supplier_id: params?.supplier_id,
        limit: params?.limit ?? 100,
        offset: params?.offset ?? 0,
      })}`
    ),

  createLedgerEntry: (payload: LedgerEntryCreateIn): Promise<LedgerEntryOut> =>
    request<LedgerEntryOut>("/ledger-entries", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateLedgerEntry: (
    entryId: string,
    payload: Partial<LedgerEntryCreateIn>
  ): Promise<LedgerEntryOut> =>
    request<LedgerEntryOut>(`/ledger-entries/${encodeURIComponent(entryId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deleteLedgerEntry: (entryId: string): Promise<{ status: string; entry_id: string }> =>
    request<{ status: string; entry_id: string }>(
      `/ledger-entries/${encodeURIComponent(entryId)}`,
      { method: "DELETE" }
    ),

  getPayments: (params?: {
    supplier_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<PaginatedResponse<PaymentOut>> =>
    request<PaginatedResponse<PaymentOut>>(
      `/payments${buildQuery({
        supplier_id: params?.supplier_id,
        limit: params?.limit ?? 100,
        offset: params?.offset ?? 0,
      })}`
    ),

  createPayment: (payload: PaymentCreateIn): Promise<PaymentOut> =>
    request<PaymentOut>("/payments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updatePayment: (
    paymentId: string,
    payload: Partial<PaymentCreateIn>
  ): Promise<PaymentOut> =>
    request<PaymentOut>(`/payments/${encodeURIComponent(paymentId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  deletePayment: (paymentId: string): Promise<{ status: string; payment_id: string }> =>
    request<{ status: string; payment_id: string }>(
      `/payments/${encodeURIComponent(paymentId)}`,
      { method: "DELETE" }
    ),

  getGstr2bEntries: (limit = 100, offset = 0): Promise<PaginatedResponse<GSTR2BEntryOut>> =>
    request<PaginatedResponse<GSTR2BEntryOut>>(
      `/gstr2b-entries${buildQuery({ limit, offset })}`
    ),

  // CSV Imports
  downloadImportTemplate: async (kind: ImportKind): Promise<string> => {
    const authHeaders = buildAuthHeaders();
    const resp = await fetch(`${BASE_URL}/imports/templates/${kind}`, {
      headers: authHeaders.Authorization ? { Authorization: authHeaders.Authorization } : undefined,
      credentials: "include",
    });
    if (!resp.ok) {
      throw await parseError(resp);
    }
    return await resp.text();
  },

  previewCsvImport: (kind: ImportKind, file: File): Promise<ImportPreviewOut> => {
    const form = new FormData();
    form.append("file", file);
    return request<ImportPreviewOut>(`/imports/${kind}/preview`, {
      method: "POST",
      body: form,
    });
  },

  confirmCsvImport: (kind: ImportKind, file: File): Promise<ImportConfirmOut> => {
    const form = new FormData();
    form.append("file", file);
    return request<ImportConfirmOut>(`/imports/${kind}/confirm`, {
      method: "POST",
      body: form,
    });
  },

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
