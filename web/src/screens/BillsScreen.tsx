import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { api } from "../api/client";
import type { BillDetailOut, BillSummaryOut, BillUpdateIn } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { TextInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import { LedgerHead, LedgerRow, LedgerTable } from "../components/ui/Table";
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
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<BillDetailOut | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  // Side-by-side bill file preview
  const [filePreview, setFilePreview] = useState<{ url: string; contentType: string } | null>(null);
  const [fileLoading, setFileLoading] = useState(false);

  // Edit extracted fields state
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
      const res = await api.getBills({ limit: 200, offset: 0 });
      setBills(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bills.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBills();
  }, [loadBills]);

  // Revoke object URL on change/unmount
  useEffect(() => {
    return () => {
      if (filePreview?.url) {
        URL.revokeObjectURL(filePreview.url);
      }
    };
  }, [filePreview]);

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
        `Saved changes to ${res.bill.bill_id} and re-ran validators (${res.investigation.total_findings} total findings).`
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
      const flagText = res.possibly_misread ? " (flagged: possibly misread)" : "";
      setUploadNotice(
        `Uploaded ${res.bill.bill_id}${flagText}. Validators re-ran (${res.investigation.total_findings} total findings).`
      );
      await loadBills();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">Bills</h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            Showing <span className="num-tabular font-medium">{bills.length}</span> of{" "}
            <span className="num-tabular font-medium">{total}</span> supplier bills
          </p>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 rounded-[var(--radius-md)] border border-[var(--accent)] bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[var(--accent-hover)] focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[var(--accent)]">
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
      </div>

      <div
        role="note"
        className="rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-4 py-2.5 text-xs text-[var(--ink-secondary)]"
      >
        <strong className="text-[var(--ink-primary)]">Privacy notice:</strong> Uploaded bills are
        sent to the Gemini API for structured field extraction (PNG, JPG, or PDF, max 10 MB).
      </div>

      {uploadError && <ErrorBanner message={uploadError} />}
      {uploadNotice && (
        <div
          role="status"
          className="rounded-[var(--radius-md)] border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] px-4 py-2.5 text-sm text-[var(--status-ok-fg)]"
        >
          <strong aria-hidden="true" className="mr-1.5">
            ✓
          </strong>
          {uploadNotice}
        </div>
      )}
      {error && <ErrorBanner message={error} onRetry={() => void loadBills()} />}

      {loading ? (
        <LoadingState label="Loading bills..." />
      ) : bills.length === 0 ? (
        <EmptyState message="No bills found. Upload a supplier bill to get started." />
      ) : (
        <div className="space-y-6">
          <LedgerTable caption="Supplier bills register">
            <LedgerHead>
              <tr>
                <th scope="col" className="px-3 py-2.5">
                  Bill ID
                </th>
                <th scope="col" className="px-3 py-2.5">
                  Invoice #
                </th>
                <th scope="col" className="px-3 py-2.5">
                  Date
                </th>
                <th scope="col" className="px-3 py-2.5">
                  Supplier
                </th>
                <th scope="col" className="px-3 py-2.5">
                  GSTIN
                </th>
                <th scope="col" className="px-3 py-2.5 text-right">
                  Grand Total
                </th>
                <th scope="col" className="px-3 py-2.5">
                  Read Check
                </th>
              </tr>
            </LedgerHead>
            <tbody>
              {bills.map((bill) => {
                const misread =
                  bill.possibly_misread ||
                  isPossiblyMisread(bill.supplier_gstin, bill.confidences?.supplier_gstin);
                const active = selected?.bill_id === bill.bill_id;
                return (
                  <LedgerRow
                    key={bill.bill_id}
                    selected={active}
                    onActivate={() => void handleSelectBill(bill.bill_id)}
                  >
                    <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs">
                      {bill.bill_id}
                    </td>
                    <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs">
                      {bill.invoice_number || "—"}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2.5 text-xs text-[var(--ink-secondary)]">
                      {formatDate(bill.bill_date)}
                    </td>
                    <td className="px-3 py-2.5 font-medium text-[var(--ink-primary)]">
                      {bill.supplier_name || "—"}
                    </td>
                    <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs text-[var(--ink-secondary)]">
                      {bill.supplier_gstin || "—"}
                    </td>
                    <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right font-medium">
                      {formatINR(bill.grand_total)}
                    </td>
                    <td className="px-3 py-2.5">
                      {misread ? (
                        <StatusBadge tone="warn" label="Possibly misread" />
                      ) : (
                        <StatusBadge tone="ok" label="Verified" />
                      )}
                    </td>
                  </LedgerRow>
                );
              })}
            </tbody>
          </LedgerTable>

          {selected && (
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-6">
                <InspectorPanel
                  title="Bill Document"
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
                      className="h-[520px] w-full rounded border border-[var(--border-hairline)] bg-white"
                    />
                  ) : (
                    <img
                      src={filePreview.url}
                      alt={`Bill ${selected.bill_id}`}
                      className="max-h-[520px] w-full rounded border border-[var(--border-hairline)] object-contain bg-white"
                    />
                  )}
                </InspectorPanel>
              </div>

              <div className="lg:col-span-6">
                <InspectorPanel
                  title="Extracted Fields & Review"
                  subtitle={selected.bill_id}
                >
                  {detailLoading ? (
                    <p className="text-sm text-[var(--ink-secondary)]">Loading bill details...</p>
                  ) : (
                    <div className="space-y-4 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        {selected.possibly_misread ||
                        isPossiblyMisread(
                          selected.supplier_gstin,
                          selected.confidences?.supplier_gstin
                        ) ? (
                          <StatusBadge tone="warn" label="Possibly misread" />
                        ) : (
                          <StatusBadge tone="ok" label="Verified" />
                        )}
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            initDraft(selected);
                            setEditing((prev) => !prev);
                          }}
                        >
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
                              {savingEdit ? "Saving & re-checking..." : "Save & re-run checks"}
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
                                className="flex items-baseline justify-between gap-2 py-1.5"
                              >
                                <dt className="text-[var(--ink-secondary)]">{label}</dt>
                                <dd className="text-right">
                                  <span
                                    className={`font-medium text-[var(--ink-primary)] ${
                                      mono ? "font-mono-code" : ""
                                    } ${money ? "num-tabular" : ""}`}
                                  >
                                    {formatted}
                                  </span>
                                  {conf !== undefined && (
                                    <span className="num-tabular ml-2 text-[var(--ink-muted)]">
                                      {Math.round(conf * 100)}%
                                    </span>
                                  )}
                                  {wasEdited && (
                                    <div className="text-[11px] text-[var(--ink-muted)]">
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
                        <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-2.5 text-xs">
                          <div className="font-semibold text-[var(--ink-primary)]">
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
                        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                          Line Items ({selected.items.length})
                        </h3>
                        {selected.items.length === 0 ? (
                          <p className="text-xs text-[var(--ink-muted)]">No line items extracted.</p>
                        ) : (
                          <ul className="divide-y divide-[var(--border-hairline)] border-t border-[var(--border-hairline)] text-xs">
                            {selected.items.map((item) => (
                              <li key={item.id} className="py-2">
                                <div className="font-medium text-[var(--ink-primary)]">
                                  {item.description || "Item"}
                                </div>
                                <div className="mt-0.5 flex flex-wrap justify-between gap-2 text-[var(--ink-secondary)]">
                                  <span>
                                    HSN{" "}
                                    <span className="font-mono-code">{item.hsn_code || "—"}</span> ·
                                    Qty <span className="num-tabular">{item.quantity ?? "—"}</span>{" "}
                                    · GST{" "}
                                    <span className="num-tabular">{item.gst_rate ?? "—"}%</span>
                                  </span>
                                  <span className="num-tabular font-medium text-[var(--ink-primary)]">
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
          )}
        </div>
      )}
    </div>
  );
}
