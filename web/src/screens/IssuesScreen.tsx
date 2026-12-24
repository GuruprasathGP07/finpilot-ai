import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BillDetailOut, FindingOut, FindingStatus } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { formatDate, formatErrorTypeLabel, formatINR } from "../lib/format";

const ERROR_TYPES = [
  "exact_duplicate",
  "near_duplicate",
  "bill_vs_ledger_mismatch",
  "bill_with_no_ledger_entry",
  "ledger_entry_with_no_bill",
  "payment_not_credited",
  "overdue_unpaid_bill",
  "wrong_gst_amount",
  "tax_type_mixup",
  "invalid_gstin",
  "bill_missing_from_gstr2b",
  "gstr2b_entry_with_no_bill",
  "amount_mismatch_against_gstr2b",
];

export function IssuesScreen() {
  const [findings, setFindings] = useState<FindingOut[]>([]);
  const [total, setTotal] = useState(0);
  const [errorTypeFilter, setErrorTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<FindingStatus | "">("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runningAudit, setRunningAudit] = useState(false);

  const [selected, setSelected] = useState<FindingOut | null>(null);
  const [sourceBill, setSourceBill] = useState<BillDetailOut | null>(null);
  const [pendingDecision, setPendingDecision] = useState<"approve" | "reject" | null>(null);
  const [deciding, setDeciding] = useState(false);

  const loadFindings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getFindings({
        error_type: errorTypeFilter || undefined,
        status: statusFilter || undefined,
        limit: 200,
      });
      setFindings(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load findings.");
    } finally {
      setLoading(false);
    }
  }, [errorTypeFilter, statusFilter]);

  useEffect(() => {
    void loadFindings();
  }, [loadFindings]);

  async function handleSelectFinding(finding: FindingOut) {
    setSelected(finding);
    setPendingDecision(null);
    setSourceBill(null);
    const billId = finding.record_ids.find(
      (rid) => rid.startsWith("BILL-") || rid.startsWith("UPL-")
    );
    if (billId) {
      try {
        const bill = await api.getBill(billId);
        setSourceBill(bill);
      } catch {
        setSourceBill(null);
      }
    }
  }

  async function handleRunInvestigate() {
    setRunningAudit(true);
    setError(null);
    try {
      await api.investigate();
      await loadFindings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit failed.");
    } finally {
      setRunningAudit(false);
    }
  }

  async function handleConfirmDecision() {
    if (!selected || !pendingDecision) return;
    setDeciding(true);
    setError(null);
    try {
      const updated = await api.decideFinding(selected.id, pendingDecision);
      setSelected(updated);
      setPendingDecision(null);
      await loadFindings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save decision.");
    } finally {
      setDeciding(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Audit Issues</h1>
          <p className="text-sm text-gray-600">
            Deterministic validator findings ({total} matching). Every decision requires human
            confirmation.
          </p>
        </div>

        <button
          type="button"
          disabled={runningAudit}
          onClick={() => void handleRunInvestigate()}
          className="rounded bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
        >
          {runningAudit ? "Running Validators..." : "Run Validators"}
        </button>
      </div>

      <div className="flex flex-wrap gap-3 rounded border border-gray-200 bg-white p-3 text-sm">
        <label className="flex items-center gap-2">
          <span className="text-gray-600">Type:</span>
          <select
            value={errorTypeFilter}
            onChange={(e) => setErrorTypeFilter(e.target.value)}
            className="rounded border border-gray-300 px-2 py-1"
          >
            <option value="">All types</option>
            {ERROR_TYPES.map((t) => (
              <option key={t} value={t}>
                {formatErrorTypeLabel(t)}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2">
          <span className="text-gray-600">Status:</span>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as FindingStatus | "")}
            className="rounded border border-gray-300 px-2 py-1"
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </select>
        </label>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadFindings()} />}

      {loading ? (
        <LoadingState label="Loading audit issues..." />
      ) : findings.length === 0 ? (
        <EmptyState message="No findings match the current filter. Click 'Run Validators' to audit loaded bills." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="overflow-x-auto rounded border border-gray-200 bg-white lg:col-span-2">
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead className="bg-gray-50 text-left text-xs font-medium uppercase text-gray-500">
                <tr>
                  <th className="px-3 py-2">ID</th>
                  <th className="px-3 py-2">Error Type</th>
                  <th className="px-3 py-2">Records</th>
                  <th className="px-3 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {findings.map((f) => (
                  <tr
                    key={f.id}
                    onClick={() => void handleSelectFinding(f)}
                    className={`cursor-pointer hover:bg-gray-50 ${
                      selected?.id === f.id ? "bg-blue-50" : ""
                    }`}
                  >
                    <td className="px-3 py-2 font-mono text-xs">#{f.id}</td>
                    <td className="px-3 py-2">{formatErrorTypeLabel(f.error_type)}</td>
                    <td className="px-3 py-2 font-mono text-xs">{f.record_ids.join(", ")}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-xs font-medium ${
                          f.status === "approved"
                            ? "bg-green-100 text-green-800"
                            : f.status === "rejected"
                              ? "bg-red-100 text-red-800"
                              : "bg-gray-100 text-gray-800"
                        }`}
                      >
                        {f.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded border border-gray-200 bg-white p-4">
            <h2 className="mb-3 text-base font-semibold">Finding Detail</h2>
            {!selected ? (
              <p className="text-sm text-gray-600">Select a finding to inspect evidence.</p>
            ) : (
              <div className="space-y-4 text-sm">
                <div>
                  <div className="text-xs text-gray-500">
                    Finding #{selected.id} · {formatErrorTypeLabel(selected.error_type)}
                  </div>
                  <p className="mt-1 rounded bg-gray-50 p-2.5 text-gray-900">
                    {selected.evidence.summary}
                  </p>
                </div>

                <div>
                  <h3 className="mb-1 text-xs font-semibold uppercase text-gray-500">
                    Compared Values
                  </h3>
                  <dl className="divide-y divide-gray-100 text-xs">
                    {Object.entries(selected.evidence.values_compared || {}).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-2 py-1">
                        <dt className="text-gray-600">{k}</dt>
                        <dd className="font-mono text-right text-gray-900">{String(v)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>

                {sourceBill && (
                  <div className="rounded border border-gray-200 bg-gray-50 p-2.5 text-xs">
                    <div className="font-semibold text-gray-700">
                      Source Bill: {sourceBill.bill_id}
                    </div>
                    <div>Invoice: {sourceBill.invoice_number || "—"}</div>
                    <div>Supplier: {sourceBill.supplier_name || "—"}</div>
                    <div>GSTIN: {sourceBill.supplier_gstin || "—"}</div>
                    <div>
                      Date: {formatDate(sourceBill.bill_date)} · Total:{" "}
                      {formatINR(sourceBill.grand_total)}
                    </div>
                  </div>
                )}

                {selected.status === "open" ? (
                  <div className="space-y-2 border-t border-gray-200 pt-3">
                    {!pendingDecision ? (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => setPendingDecision("approve")}
                          className="flex-1 rounded bg-green-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-800"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => setPendingDecision("reject")}
                          className="flex-1 rounded bg-red-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-800"
                        >
                          Reject
                        </button>
                      </div>
                    ) : (
                      <div className="space-y-2 rounded border border-amber-300 bg-amber-50 p-3 text-xs">
                        <p>
                          Confirm <strong>{pendingDecision}</strong> for Finding #{selected.id}?
                          This cannot be undone.
                        </p>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={deciding}
                            onClick={() => void handleConfirmDecision()}
                            className="rounded bg-gray-900 px-3 py-1 text-white"
                          >
                            {deciding ? "Saving..." : "Confirm"}
                          </button>
                          <button
                            type="button"
                            disabled={deciding}
                            onClick={() => setPendingDecision(null)}
                            className="rounded border border-gray-300 bg-white px-3 py-1"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="rounded border border-gray-200 bg-gray-50 p-2.5 text-xs">
                    Decision: <strong className="uppercase">{selected.status}</strong>
                    {selected.decided_at && (
                      <span className="ml-2 text-gray-500">
                        on {formatDate(selected.decided_at)}
                      </span>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
