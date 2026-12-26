import {
  CheckCircle2,
  Edit3,
  FileImage,
  FileText,
  Upload,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "../api/client";
import type { BillDetailOut, BillSummaryOut, BillUpdateIn, FindingOut } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { TextInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import { SupplierAvatar } from "../components/ui/SupplierAvatar";
import {
  formatDate,
  formatINR,
  isPossiblyMisread,
  validateUploadFile,
} from "../lib/format";

const HEADER_CONF_FIELDS: Array<{
  key: keyof BillUpdateIn;
  label: string;
  mono?: boolean;
  money?: boolean;
  date?: boolean;
}> = [
  { key: "invoice_number", label: "Invoice Number", mono: true },
  { key: "bill_date", label: "Bill Date", date: true },
  { key: "due_date", label: "Due Date", date: true },
  { key: "supplier_name", label: "Supplier Name" },
  { key: "supplier_gstin", label: "Supplier GSTIN", mono: true },
  { key: "subtotal", label: "Subtotal", money: true },
  { key: "cgst_total", label: "CGST", money: true },
  { key: "sgst_total", label: "SGST", money: true },
  { key: "igst_total", label: "IGST", money: true },
  { key: "tax_total", label: "Tax Total", money: true },
  { key: "grand_total", label: "Grand Total", money: true },
];

export function BillsScreen() {
  const [bills, setBills] = useState<BillSummaryOut[]>([]);
  const [openFindings, setOpenFindings] = useState<FindingOut[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<BillDetailOut | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [filePreview, setFilePreview] = useState<{ url: string; contentType: string } | null>(null);
  const [fileLoading, setFileLoading] = useState(false);

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [savingEdit, setSavingEdit] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const loadBills = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [billsRes, findingsRes] = await Promise.all([
        api.getBills({ limit: 200, offset: 0 }),
        api.getFindings({ status: "open", limit: 200 }),
      ]);
      setBills(billsRes.items);
      setTotal(billsRes.total);
      setOpenFindings(findingsRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bills.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBills();
  }, [loadBills]);

  useEffect(() => {
    return () => {
      if (filePreview?.url) URL.revokeObjectURL(filePreview.url);
    };
  }, [filePreview]);

  const problemBillIds = useMemo(() => {
    const ids = new Set<string>();
    for (const f of openFindings) {
      for (const rid of f.record_ids) {
        ids.add(rid);
      }
    }
    return ids;
  }, [openFindings]);

  function getBillStatus(bill: BillSummaryOut): { tone: "ok" | "warn" | "error"; label: string } {
    if (problemBillIds.has(bill.bill_id)) {
      return { tone: "error", label: "Problem" };
    }
    const misread =
      bill.possibly_misread ||
      isPossiblyMisread(bill.supplier_gstin, bill.confidences?.supplier_gstin);
    if (misread) {
      return { tone: "warn", label: "Needs review" };
    }
    return { tone: "ok", label: "Checked" };
  }

  function initDraft(detail: BillDetailOut) {
    const next: Record<string, string> = {};
    for (const f of HEADER_CONF_FIELDS) {
      const val = detail[f.key as keyof BillDetailOut];
      next[f.key] = val === null || val === undefined ? "" : String(val);
    }
    setDraft(next);
  }

  async function loadBillFile(billId: string) {
    setFileLoading(true);
    setFilePreview((prev) => {
      if (prev?.url) URL.revokeObjectURL(prev.url);
      return null;
    });
    try {
      const res = await api.fetchBillFileBlob(billId);
      setFilePreview({ url: res.blobUrl, contentType: res.contentType });
    } catch {
      setFilePreview(null);
    } finally {
      setFileLoading(false);
    }
  }

  async function handleSelectBill(billId: string) {
    setDetailLoading(true);
    setEditing(false);
    try {
      const detail = await api.getBill(billId);
      setSelected(detail);
      initDraft(detail);
      void loadBillFile(billId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bill details.");
    } finally {
      setDetailLoading(false);
    }
  }

  async function handleSaveEdit(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setSavingEdit(true);
    setUploadError(null);
    setUploadNotice(null);
    try {
      const payload: BillUpdateIn = {};
      for (const f of HEADER_CONF_FIELDS) {
        const raw = draft[f.key]?.trim() ?? "";
        if (f.money) {
          (payload as Record<string, unknown>)[f.key] = raw === "" ? null : Number(raw);
        } else if (f.date) {
          (payload as Record<string, unknown>)[f.key] = raw === "" ? null : raw;
        } else {
          (payload as Record<string, unknown>)[f.key] = raw;
        }
      }
      const res = await api.updateBill(selected.bill_id, payload);
      setSelected(res.bill);
      initDraft(res.bill);
      setEditing(false);
      setUploadNotice(
        `Saved changes to ${res.bill.bill_id} and re-ran checks (${res.investigation.total_findings} total items).`
      );
      await loadBills();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Failed to save bill edits.");
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    setUploadError(null);
    setUploadNotice(null);

    const validationError = validateUploadFile(file);
    if (validationError) {
      setUploadError(validationError);
      return;
    }

    setUploading(true);
    try {
      const res = await api.uploadBill(file);
      setSelected(res.bill);
      initDraft(res.bill);
      void loadBillFile(res.bill.bill_id);
      const flagText = res.possibly_misread ? " (flagged: needs review)" : "";
      setUploadNotice(
        `Uploaded ${res.bill.bill_id}${flagText}. Checks re-ran (${res.investigation.total_findings} total items).`
      );
      await loadBills();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[var(--ink-primary)]">
            Bills
          </h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            <span className="num-tabular font-semibold text-[var(--ink-primary)]">{bills.length}</span>{" "}
            of <span className="num-tabular font-semibold">{total}</span> supplier bills. Tap any
            bill to view the copy and extracted fields.
          </p>
        </div>

        <label className="pressable inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-[var(--radius-md)] bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white shadow-xs hover:bg-[var(--accent-hover)] focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[var(--accent)]">
          <Upload className="h-4 w-4" aria-hidden="true" />
          <span>{uploading ? "Uploading..." : "Upload Bill"}</span>
          <input
            type="file"
            aria-label="Upload supplier bill (PNG, JPG, or PDF, max 10 MB)"
            accept=".png,.jpg,.jpeg,.pdf,image/png,image/jpeg,application/pdf"
            disabled={uploading}
            onChange={(e) => void handleFileChange(e)}
            className="sr-only"
          />
        </label>
      </header>

      <div
        role="note"
        className="rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 py-3 text-xs text-[var(--ink-secondary)]"
      >
        <strong className="text-[var(--ink-primary)]">Privacy notice:</strong> Uploaded bills are
        sent to the Gemini API to read supplier details and GST totals (PNG, JPG, or PDF, max 10
        MB).
      </div>

      {uploadError && <ErrorBanner message={uploadError} />}
      {uploadNotice && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-[var(--radius-md)] border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] px-4 py-3 text-sm font-medium text-[var(--status-ok-fg)]"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{uploadNotice}</span>
        </div>
      )}
      {error && <ErrorBanner message={error} onRetry={() => void loadBills()} />}

      {/* Bill Detail Side-by-Side Viewer (when selected) */}
      {selected && (
        <section aria-label="Selected bill details" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-bold text-[var(--ink-primary)]">
                {selected.supplier_name || selected.bill_id}
              </h2>
              <StatusBadge {...getBillStatus(selected)} />
            </div>
            <Button variant="secondary" size="sm" onClick={() => setSelected(null)}>
              <X className="h-4 w-4" aria-hidden="true" />
              Close detail
            </Button>
          </div>

          <div className="grid gap-5 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <InspectorPanel
                title="Bill Copy"
                subtitle={selected.source_file || selected.bill_id}
              >
                {fileLoading ? (
                  <p className="text-sm text-[var(--ink-secondary)]">Loading bill file...</p>
                ) : !filePreview ? (
                  <p className="text-sm text-[var(--ink-secondary)]">
                    No preview file available on disk for this bill.
                  </p>
                ) : filePreview.contentType.includes("pdf") ? (
                  <iframe
                    title={`Bill ${selected.bill_id} PDF`}
                    src={filePreview.url}
                    className="h-[500px] w-full rounded-[12px] border border-[var(--border-hairline)] bg-white"
                  />
                ) : (
                  <img
                    src={filePreview.url}
                    alt={`Bill ${selected.bill_id}`}
                    className="max-h-[500px] w-full rounded-[12px] border border-[var(--border-hairline)] bg-white object-contain"
                  />
                )}
              </InspectorPanel>
            </div>

            <div className="lg:col-span-6">
              <InspectorPanel title="Extracted Fields & Confidence" subtitle={selected.bill_id}>
                {detailLoading ? (
                  <p className="text-sm text-[var(--ink-secondary)]">Loading bill details...</p>
                ) : (
                  <div className="space-y-4 text-sm">
                    <div className="flex justify-end">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          initDraft(selected);
                          setEditing((prev) => !prev);
                        }}
                      >
                        <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                        {editing ? "Cancel edit" : "Edit extracted fields"}
                      </Button>
                    </div>

                    {editing ? (
                      <form onSubmit={(e) => void handleSaveEdit(e)} className="space-y-3">
                        <div className="grid gap-3 sm:grid-cols-2">
                          {HEADER_CONF_FIELDS.map((f) => (
                            <TextInput
                              key={f.key}
                              id={`bill-edit-${f.key}`}
                              label={f.label}
                              type={f.date ? "date" : f.money ? "number" : "text"}
                              step={f.money ? "0.01" : undefined}
                              value={draft[f.key] ?? ""}
                              onChange={(e) =>
                                setDraft((prev) => ({ ...prev, [f.key]: e.target.value }))
                              }
                            />
                          ))}
                        </div>
                        <div className="flex items-center gap-2 pt-1">
                          <Button type="submit" variant="primary" disabled={savingEdit}>
                            {savingEdit ? "Saving & checking..." : "Save & re-run checks"}
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() => setEditing(false)}
                          >
                            Cancel
                          </Button>
                        </div>
                      </form>
                    ) : (
                      <dl className="divide-y divide-[var(--border-hairline)] text-xs">
                        {HEADER_CONF_FIELDS.map(({ key, label, mono, money }) => {
                          const rawVal = selected[key as keyof BillDetailOut];
                          const formatted = money
                            ? formatINR(rawVal as number | null)
                            : key.includes("date")
                              ? formatDate(rawVal as string | null)
                              : String(rawVal ?? "—");
                          const conf = selected.confidences?.[key];
                          const orig = selected.original_extracted?.[key];
                          const wasEdited =
                            orig !== undefined && String(orig ?? "") !== String(rawVal ?? "");
                          return (
                            <div
                              key={key}
                              className="flex items-baseline justify-between gap-2 py-2"
                            >
                              <dt className="text-[var(--ink-secondary)]">{label}</dt>
                              <dd className="text-right">
                                <span
                                  className={`font-semibold text-[var(--ink-primary)] ${
                                    mono ? "font-mono-code" : ""
                                  } ${money ? "num-tabular" : ""}`}
                                >
                                  {formatted}
                                </span>
                                {conf !== undefined && (
                                  <span
                                    className={`num-tabular ml-2 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                                      conf >= 0.9
                                        ? "bg-[var(--status-ok-bg)] text-[var(--status-ok-fg)]"
                                        : "bg-[var(--status-warn-bg)] text-[var(--status-warn-fg)]"
                                    }`}
                                  >
                                    {Math.round(conf * 100)}%
                                  </span>
                                )}
                                {wasEdited && (
                                  <div className="text-[11px] text-[var(--ink-secondary)]">
                                    Originally extracted: {String(orig ?? "—")}
                                  </div>
                                )}
                              </dd>
                            </div>
                          );
                        })}
                      </dl>
                    )}

                    {selected.edit_history && selected.edit_history.length > 0 && (
                      <div className="rounded-[12px] bg-[var(--bg-canvas)] p-3 text-xs">
                        <div className="font-bold text-[var(--ink-primary)]">
                          Edit history ({selected.edit_history.length})
                        </div>
                        <ul className="mt-1 space-y-1 text-[var(--ink-secondary)]">
                          {selected.edit_history.map((h, i) => (
                            <li key={i}>
                              {h.edited_by_email || `User #${h.edited_by_user_id}`} on{" "}
                              {formatDate(h.edited_at)} changed{" "}
                              <span className="font-mono-code">{h.field}</span>:{" "}
                              {String(h.old_value ?? "—")} → {String(h.new_value ?? "—")}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div>
                      <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-[var(--ink-secondary)]">
                        Line Items ({selected.items.length})
                      </h3>
                      {selected.items.length === 0 ? (
                        <p className="text-xs text-[var(--ink-secondary)]">
                          No line items extracted.
                        </p>
                      ) : (
                        <ul className="divide-y divide-[var(--border-hairline)] border-t border-[var(--border-hairline)] text-xs">
                          {selected.items.map((item) => (
                            <li key={item.id} className="py-2">
                              <div className="font-semibold text-[var(--ink-primary)]">
                                {item.description || "Item"}
                              </div>
                              <div className="mt-0.5 flex flex-wrap justify-between gap-2 text-[var(--ink-secondary)]">
                                <span>
                                  HSN{" "}
                                  <span className="font-mono-code">{item.hsn_code || "—"}</span> ·
                                  Qty <span className="num-tabular">{item.quantity ?? "—"}</span> ·
                                  GST <span className="num-tabular">{item.gst_rate ?? "—"}%</span>
                                </span>
                                <span className="num-tabular font-bold text-[var(--ink-primary)]">
                                  {formatINR(item.line_total)}
                                </span>
                              </div>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                )}
              </InspectorPanel>
            </div>
          </div>
        </section>
      )}

      {/* Bills Thumbnail Grid */}
      {loading ? (
        <LoadingState label="Loading your bills..." />
      ) : bills.length === 0 ? (
        <EmptyState
          title="No bills uploaded yet"
          message="Upload a photo or PDF of a supplier bill to extract GST fields and check for errors."
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {bills.map((bill) => {
            const status = getBillStatus(bill);
            const active = selected?.bill_id === bill.bill_id;
            const isPdf = (bill.source_file || "").toLowerCase().endsWith(".pdf");
            return (
              <button
                key={bill.bill_id}
                type="button"
                onClick={() => void handleSelectBill(bill.bill_id)}
                className={`surface-card surface-card-interactive pressable flex flex-col justify-between gap-3 p-4 text-left ${
                  active ? "ring-2 ring-[var(--accent)]" : ""
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-[12px] bg-[var(--accent-soft)] text-[var(--accent)]">
                      {isPdf ? (
                        <FileText className="h-5 w-5" aria-hidden="true" />
                      ) : (
                        <FileImage className="h-5 w-5" aria-hidden="true" />
                      )}
                    </span>
                    <div className="min-w-0">
                      <div className="truncate text-sm font-bold text-[var(--ink-primary)]">
                        {bill.supplier_name || "Unknown Supplier"}
                      </div>
                      <div className="font-mono-code truncate text-xs text-[var(--ink-secondary)]">
                        {bill.invoice_number || bill.bill_id}
                      </div>
                    </div>
                  </div>
                  <StatusBadge tone={status.tone} label={status.label} />
                </div>

                <div className="flex items-end justify-between border-t border-[var(--border-hairline)] pt-3">
                  <div className="flex items-center gap-2">
                    <SupplierAvatar name={bill.supplier_name || bill.bill_id} size="sm" />
                    <div className="text-xs text-[var(--ink-secondary)]">
                      <div>{formatDate(bill.bill_date)}</div>
                      <div className="font-mono-code text-[11px]">
                        {bill.supplier_gstin || "No GSTIN"}
                      </div>
                    </div>
                  </div>
                  <div className="num-tabular text-lg font-bold text-[var(--ink-primary)]">
                    {formatINR(bill.grand_total)}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
