import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BillDetailOut, FindingOut, FindingStatus } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { ConfirmDialog } from "../components/ui/Dialog";
import { SelectInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import { LedgerHead, LedgerRow, LedgerTable } from "../components/ui/Table";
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

function findingStatusTone(status: FindingStatus): "ok" | "error" | "warn" {
  if (status === "approved") return "ok";
  if (status === "rejected") return "error";
  return "warn";
}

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
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
            Needs checking
          </h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            Deterministic validator findings (<span className="num-tabular font-medium">{total}</span>{" "}
            matching). Nothing is accepted without your confirmation.
          </p>
        </div>

        <Button
          variant="primary"
          disabled={runningAudit}
          onClick={() => void handleRunInvestigate()}
        >
          {runningAudit ? "Running Validators..." : "Run Validators"}
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-4 rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 py-3">
        <SelectInput
          id="filter-error-type"
          label="Type"
          value={errorTypeFilter}
          onChange={(e) => setErrorTypeFilter(e.target.value)}
        >
          <option value="">All types</option>
          {ERROR_TYPES.map((t) => (
            <option key={t} value={t}>
              {formatErrorTypeLabel(t)}
            </option>
          ))}
        </SelectInput>

        <SelectInput
          id="filter-status"
          label="Status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as FindingStatus | "")}
        >
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </SelectInput>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadFindings()} />}

      {loading ? (
        <LoadingState label="Loading audit issues..." />
      ) : findings.length === 0 ? (
        <EmptyState message="No findings match the current filter. Click 'Run Validators' to audit loaded bills." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="lg:col-span-8">
            <LedgerTable caption="Deterministic validation findings">
              <LedgerHead>
                <tr>
                  <th scope="col" className="px-3 py-2.5">
                    ID
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Error Type
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Records
                  </th>
                  <th scope="col" className="px-3 py-2.5">
                    Status
                  </th>
                </tr>
              </LedgerHead>
              <tbody>
                {findings.map((f) => (
                  <LedgerRow
                    key={f.id}
                    selected={selected?.id === f.id}
                    onActivate={() => void handleSelectFinding(f)}
                  >
                    <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs">
                      #{f.id}
                    </td>
                    <td className="px-3 py-2.5 font-medium text-[var(--ink-primary)]">
                      {formatErrorTypeLabel(f.error_type)}
                    </td>
                    <td className="font-mono-code px-3 py-2.5 text-xs text-[var(--ink-secondary)]">
                      {f.record_ids.join(", ")}
                    </td>
                    <td className="px-3 py-2.5">
                      <StatusBadge tone={findingStatusTone(f.status)} label={f.status} />
                    </td>
                  </LedgerRow>
                ))}
              </tbody>
            </LedgerTable>
          </div>

          <div className="lg:col-span-4">
            <InspectorPanel
              title="Finding Detail"
              subtitle={
                selected
                  ? `Finding #${selected.id} · ${formatErrorTypeLabel(selected.error_type)}`
                  : "Select a finding to inspect evidence"
              }
              sticky
            >
              {!selected ? (
                <p className="text-sm text-[var(--ink-secondary)]">
                  Click or press Enter on a finding to review compared values, inspect the source
                  bill, and record your decision.
                </p>
              ) : (
                <div className="space-y-4 text-sm">
                  <p className="rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-3 text-sm text-[var(--ink-primary)]">
                    {selected.evidence.summary}
                  </p>

                  <div>
                    <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                      Compared Values
                    </h3>
                    <dl className="divide-y divide-[var(--border-hairline)] text-xs">
                      {Object.entries(selected.evidence.values_compared || {}).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2 py-1.5">
                          <dt className="text-[var(--ink-secondary)]">{k}</dt>
                          <dd className="font-mono-code num-tabular text-right text-[var(--ink-primary)]">
                            {String(v)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </div>

                  {sourceBill && (
                    <div className="rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3 text-xs">
                      <div className="font-semibold text-[var(--ink-primary)]">
                        Source Bill:{" "}
                        <span className="font-mono-code">{sourceBill.bill_id}</span>
                      </div>
                      <div className="mt-1 space-y-0.5 text-[var(--ink-secondary)]">
                        <div>
                          Invoice:{" "}
                          <span className="font-mono-code text-[var(--ink-primary)]">
                            {sourceBill.invoice_number || "—"}
                          </span>
                        </div>
                        <div>Supplier: {sourceBill.supplier_name || "—"}</div>
                        <div>
                          GSTIN:{" "}
                          <span className="font-mono-code text-[var(--ink-primary)]">
                            {sourceBill.supplier_gstin || "—"}
                          </span>
                        </div>
                        <div>
                          Date: {formatDate(sourceBill.bill_date)} · Total:{" "}
                          <span className="num-tabular font-medium text-[var(--ink-primary)]">
                            {formatINR(sourceBill.grand_total)}
                          </span>
                        </div>
                      </div>
                    </div>
                  )}

                  {selected.status === "open" ? (
                    <div className="flex gap-2 border-t border-[var(--border-hairline)] pt-3">
                      <Button
                        variant="approve"
                        size="sm"
                        className="flex-1"
                        onClick={() => setPendingDecision("approve")}
                      >
                        Approve
                      </Button>
                      <Button
                        variant="reject"
                        size="sm"
                        className="flex-1"
                        onClick={() => setPendingDecision("reject")}
                      >
                        Reject
                      </Button>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between border-t border-[var(--border-hairline)] pt-3 text-xs">
                      <StatusBadge tone={findingStatusTone(selected.status)} label={selected.status} />
                      {selected.decided_at && (
                        <span className="text-[var(--ink-muted)]">
                          Decided {formatDate(selected.decided_at)}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              )}
            </InspectorPanel>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(selected && pendingDecision)}
        title={
          pendingDecision === "approve"
            ? `Approve Finding #${selected?.id}?`
            : `Reject Finding #${selected?.id}?`
        }
        description={
          <p>
            You are about to mark finding{" "}
            <span className="font-mono-code font-medium">#{selected?.id}</span> (
            {selected ? formatErrorTypeLabel(selected.error_type) : ""}) as{" "}
            <strong>{pendingDecision === "approve" ? "approved" : "rejected"}</strong>. Decisions
            are final and preserved across future validator runs.
          </p>
        }
        confirmLabel={pendingDecision === "approve" ? "Confirm Approve" : "Confirm Reject"}
        confirmVariant={pendingDecision === "approve" ? "approve" : "reject"}
        busy={deciding}
        onConfirm={() => void handleConfirmDecision()}
        onCancel={() => setPendingDecision(null)}
      />
    </div>
  );
}
