import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { api } from "../api/client";
import type { BillDetailOut, BillSummaryOut } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import {
  formatDate,
  formatINR,
  isPossiblyMisread,
  validateUploadFile,
} from "../lib/format";

const HEADER_CONF_FIELDS: Array<{ key: string; label: string }> = [
  { key: "invoice_number", label: "Invoice Number" },
  { key: "bill_date", label: "Bill Date" },
  { key: "due_date", label: "Due Date" },
  { key: "supplier_name", label: "Supplier Name" },
  { key: "supplier_gstin", label: "Supplier GSTIN" },
  { key: "subtotal", label: "Subtotal" },
  { key: "cgst_total", label: "CGST" },
  { key: "sgst_total", label: "SGST" },
  { key: "igst_total", label: "IGST" },
  { key: "tax_total", label: "Tax Total" },
  { key: "grand_total", label: "Grand Total" },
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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold">Supplier Bills</h1>
          <p className="text-sm text-gray-600">
            Showing {bills.length} of {total} bills
          </p>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 rounded bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800">
          <span>{uploading ? "Uploading..." : "Upload Bill (PNG / JPG / PDF)"}</span>
          <input
            type="file"
            accept=".png,.jpg,.jpeg,.pdf,image/png,image/jpeg,application/pdf"
            disabled={uploading}
            onChange={(e) => void handleFileChange(e)}
            className="hidden"
          />
        </label>
      </div>

      <div className="rounded border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs text-blue-900">
        <strong>Privacy notice:</strong> Uploaded bills are sent to the Gemini API for structured
        field extraction (PNG, JPG, or PDF, max 10 MB).
      </div>

      {uploadError && <ErrorBanner message={uploadError} />}
      {uploadNotice && (
        <div className="rounded border border-green-300 bg-green-50 px-4 py-2.5 text-sm text-green-900">
          {uploadNotice}
        </div>
      )}
      {error && <ErrorBanner message={error} onRetry={() => void loadBills()} />}

      {loading ? (
        <LoadingState label="Loading bills..." />
      ) : bills.length === 0 ? (
        <EmptyState message="No bills found. Load demo data or upload a supplier bill." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="overflow-x-auto rounded border border-gray-200 bg-white lg:col-span-2">
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead className="bg-gray-50 text-left text-xs font-medium uppercase text-gray-500">
                <tr>
                  <th className="px-3 py-2">Bill ID</th>
                  <th className="px-3 py-2">Invoice #</th>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2">Supplier</th>
                  <th className="px-3 py-2">GSTIN</th>
                  <th className="px-3 py-2 text-right">Grand Total</th>
                  <th className="px-3 py-2">Check</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {bills.map((bill) => {
                  const misread =
                    bill.possibly_misread ||
                    isPossiblyMisread(bill.supplier_gstin, bill.confidences?.supplier_gstin);
                  const active = selected?.bill_id === bill.bill_id;
                  return (
                    <tr
                      key={bill.bill_id}
                      onClick={() => void handleSelectBill(bill.bill_id)}
                      className={`cursor-pointer hover:bg-gray-50 ${
                        active ? "bg-blue-50" : ""
                      }`}
                    >
                      <td className="px-3 py-2 font-mono text-xs">{bill.bill_id}</td>
                      <td className="px-3 py-2 font-mono text-xs">{bill.invoice_number || "—"}</td>
                      <td className="px-3 py-2 whitespace-nowrap">{formatDate(bill.bill_date)}</td>
                      <td className="px-3 py-2">{bill.supplier_name || "—"}</td>
                      <td className="px-3 py-2 font-mono text-xs">{bill.supplier_gstin || "—"}</td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {formatINR(bill.grand_total)}
                      </td>
                      <td className="px-3 py-2">
                        {misread ? (
                          <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                            possibly misread
                          </span>
                        ) : (
                          <span className="text-xs text-gray-500">OK</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="rounded border border-gray-200 bg-white p-4">
            <h2 className="mb-3 text-base font-semibold">Extracted Fields &amp; Confidence</h2>
            {detailLoading ? (
              <p className="text-sm text-gray-600">Loading bill details...</p>
            ) : !selected ? (
              <p className="text-sm text-gray-600">Select a bill to inspect extracted fields.</p>
            ) : (
              <div className="space-y-4 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-medium">{selected.bill_id}</span>
                  {(selected.possibly_misread ||
                    isPossiblyMisread(
                      selected.supplier_gstin,
                      selected.confidences?.supplier_gstin
                    )) && (
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                      possibly misread
                    </span>
                  )}
                </div>

                <dl className="divide-y divide-gray-100 text-xs">
                  {HEADER_CONF_FIELDS.map(({ key, label }) => {
                    const rawVal = selected[key as keyof BillDetailOut];
                    const formatted =
                      typeof rawVal === "number"
                        ? formatINR(rawVal)
                        : key.includes("date")
                          ? formatDate(rawVal as string | null)
                          : String(rawVal ?? "—");
                    const conf = selected.confidences?.[key];
                    return (
                      <div key={key} className="flex items-center justify-between py-1.5">
                        <dt className="text-gray-600">{label}</dt>
                        <dd className="text-right">
                          <span className="font-medium text-gray-900">{formatted}</span>
                          {conf !== undefined && (
                            <span className="ml-2 text-gray-500">
                              ({Math.round(conf * 100)}%)
                            </span>
                          )}
                        </dd>
                      </div>
                    );
                  })}
                </dl>

                <div>
                  <h3 className="mb-1.5 text-xs font-semibold uppercase text-gray-500">
                    Line Items ({selected.items.length})
                  </h3>
                  {selected.items.length === 0 ? (
                    <p className="text-xs text-gray-500">No line items extracted.</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs">
                      {selected.items.map((item) => (
                        <li
                          key={item.id}
                          className="rounded border border-gray-100 bg-gray-50 p-2"
                        >
                          <div className="font-medium">{item.description || "Item"}</div>
                          <div className="text-gray-600">
                            HSN {item.hsn_code || "—"} · Qty {item.quantity ?? "—"} · GST{" "}
                            {item.gst_rate ?? "—"}% · Total {formatINR(item.line_total)}
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
