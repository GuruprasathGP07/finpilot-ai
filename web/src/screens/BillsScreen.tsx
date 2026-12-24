import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { api } from "../api/client";
import type { BillDetailOut, BillSummaryOut } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { InspectorPanel } from "../components/ui/Panel";
import { LedgerHead, LedgerRow, LedgerTable } from "../components/ui/Table";
import {
  formatDate,
  formatINR,
  isPossiblyMisread,
  validateUploadFile,
} from "../lib/format";

const HEADER_CONF_FIELDS: Array<{ key: string; label: string; mono?: boolean; money?: boolean }> = [
  { key: "invoice_number", label: "Invoice Number", mono: true },
  { key: "bill_date", label: "Bill Date" },
  { key: "due_date", label: "Due Date" },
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

  async function handleSelectBill(billId: string) {
    setDetailLoading(true);
    try {
      const detail = await api.getBill(billId);
      setSelected(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load bill details.");
    } finally {
      setDetailLoading(false);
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
        <EmptyState message="No bills found. Load demo data or upload a supplier bill." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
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
          </div>

          <div className="lg:col-span-4">
            <InspectorPanel
              title="Extracted Fields & Confidence"
              subtitle={selected ? selected.bill_id : "Select a bill row to inspect"}
              sticky
            >
              {detailLoading ? (
                <p className="text-sm text-[var(--ink-secondary)]">Loading bill details...</p>
              ) : !selected ? (
                <p className="text-sm text-[var(--ink-secondary)]">
                  Click or press Enter on any bill in the ledger to inspect its extracted fields and
                  per-field confidence scores.
                </p>
              ) : (
                <div className="space-y-4 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-mono-code text-xs font-medium text-[var(--ink-primary)]">
                      {selected.source_file || selected.bill_id}
                    </span>
                    {selected.possibly_misread ||
                    isPossiblyMisread(
                      selected.supplier_gstin,
                      selected.confidences?.supplier_gstin
                    ) ? (
                      <StatusBadge tone="warn" label="Possibly misread" />
                    ) : (
                      <StatusBadge tone="ok" label="Verified" />
                    )}
                  </div>

                  <dl className="divide-y divide-[var(--border-hairline)] text-xs">
                    {HEADER_CONF_FIELDS.map(({ key, label, mono, money }) => {
                      const rawVal = selected[key as keyof BillDetailOut];
                      const formatted = money
                        ? formatINR(rawVal as number | null)
                        : key.includes("date")
                          ? formatDate(rawVal as string | null)
                          : String(rawVal ?? "—");
                      const conf = selected.confidences?.[key];
                      return (
                        <div key={key} className="flex items-baseline justify-between gap-2 py-1.5">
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
                          </dd>
                        </div>
                      );
                    })}
                  </dl>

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
                                HSN <span className="font-mono-code">{item.hsn_code || "—"}</span> ·
                                Qty <span className="num-tabular">{item.quantity ?? "—"}</span> ·
                                GST <span className="num-tabular">{item.gst_rate ?? "—"}%</span>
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
  );
}
