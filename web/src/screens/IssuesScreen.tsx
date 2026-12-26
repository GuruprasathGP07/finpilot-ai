import { CheckCircle2, ChevronRight, RefreshCw, XCircle } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { BillDetailOut, FindingOut, FindingStatus } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { BottomSheet } from "../components/ui/BottomSheet";
import { Button } from "../components/ui/Button";
import { ConfirmDialog } from "../components/ui/Dialog";
import { SelectInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import {
  getFindingPlainCopy,
  SEVERITY_META,
  SEVERITY_ORDER,
  type FindingSeverity,
} from "../lib/findingsCopy";
import { formatDate, formatErrorTypeLabel, formatINR } from "../lib/format";

function findingStatusTone(status: FindingStatus): "ok" | "error" | "warn" {
  if (status === "approved") return "ok";
  if (status === "rejected") return "error";
  return "warn";
}

export function IssuesScreen() {
  const [findings, setFindings] = useState<FindingOut[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState<FindingStatus | "">("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runningAudit, setRunningAudit] = useState(false);

  const [selected, setSelected] = useState<FindingOut | null>(null);
  const [mobileSheetOpen, setMobileSheetOpen] = useState(false);
  const [sourceBill, setSourceBill] = useState<BillDetailOut | null>(null);
  const [pendingDecision, setPendingDecision] = useState<"approve" | "reject" | null>(null);
  const [deciding, setDeciding] = useState(false);

  const loadFindings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getFindings({
        status: statusFilter || undefined,
        limit: 200,
      });
      setFindings(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load items needing checking.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    void loadFindings();
  }, [loadFindings]);

  async function handleSelectFinding(finding: FindingOut) {
    setSelected(finding);
    setMobileSheetOpen(true);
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
      setError(err instanceof Error ? err.message : "Check failed.");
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

  const grouped = useMemo(() => {
    const groups: Record<FindingSeverity, FindingOut[]> = { high: [], medium: [], low: [] };
    for (const f of findings) {
      const sev = getFindingPlainCopy(f.error_type).severity;
      groups[sev].push(f);
    }
    return groups;
  }, [findings]);

  const evidenceBody = selected ? (
    <div className="space-y-4 text-sm">
      {(() => {
        const copy = getFindingPlainCopy(selected.error_type);
        const sevMeta = SEVERITY_META[copy.severity];
        return (
          <div className="space-y-2 rounded-[12px] bg-[var(--bg-canvas)] p-3.5">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={sevMeta.tone} label={sevMeta.label} />
              <StatusBadge tone={findingStatusTone(selected.status)} label={selected.status} />
            </div>
            <div className="text-base font-bold text-[var(--ink-primary)]">{copy.title}</div>
            <p className="text-xs font-medium text-[var(--ink-secondary)]">
              <strong className="text-[var(--ink-primary)]">What to do:</strong> {copy.whatToDo}
            </p>
          </div>
        );
      })()}

      <div>
        <h3 className="mb-1.5 text-xs font-bold uppercase tracking-wider text-[var(--ink-secondary)]">
          Technical summary
        </h3>
        <p className="rounded-[10px] border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 text-xs text-[var(--ink-primary)]">
          {selected.evidence.summary}
        </p>
      </div>

      <div>
        <h3 className="mb-1.5 text-xs font-bold uppercase tracking-wider text-[var(--ink-secondary)]">
          Compared values
        </h3>
        <dl className="divide-y divide-[var(--border-hairline)] rounded-[10px] border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-xs">
          {Object.entries(selected.evidence.values_compared || {}).map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2 py-2">
              <dt className="text-[var(--ink-secondary)]">{k}</dt>
              <dd className="font-mono-code num-tabular text-right font-medium text-[var(--ink-primary)]">
                {String(v)}
              </dd>
            </div>
          ))}
        </dl>
      </div>

      {sourceBill && (
        <div className="rounded-[12px] border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-xs">
          <div className="font-bold text-[var(--ink-primary)]">
            Source Bill: <span className="font-mono-code">{sourceBill.bill_id}</span>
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
              <span className="num-tabular font-bold text-[var(--ink-primary)]">
                {formatINR(sourceBill.grand_total)}
              </span>
            </div>
          </div>
        </div>
      )}

      {selected.status === "open" ? (
        <div className="flex gap-2.5 border-t border-[var(--border-hairline)] pt-4">
          <Button
            variant="approve"
            size="md"
            className="flex-1"
            onClick={() => setPendingDecision("approve")}
          >
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            Approve
          </Button>
          <Button
            variant="reject"
            size="md"
            className="flex-1"
            onClick={() => setPendingDecision("reject")}
          >
            <XCircle className="h-4 w-4" aria-hidden="true" />
            Reject
          </Button>
        </div>
      ) : (
        <div className="flex items-center justify-between border-t border-[var(--border-hairline)] pt-3 text-xs">
          <StatusBadge tone={findingStatusTone(selected.status)} label={selected.status} />
          {selected.decided_at && (
            <span className="text-[var(--ink-secondary)]">
              Decided {formatDate(selected.decided_at)}
            </span>
          )}
        </div>
      )}
    </div>
  ) : null;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[var(--ink-primary)]">
            Needs checking
          </h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            <span className="num-tabular font-semibold text-[var(--ink-primary)]">{total}</span>{" "}
            items grouped by priority. Nothing is accepted without your confirmation.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-3">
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

          <Button
            variant="primary"
            disabled={runningAudit}
            onClick={() => void handleRunInvestigate()}
          >
            <RefreshCw
              className={`h-4 w-4 ${runningAudit ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            {runningAudit ? "Checking..." : "Run check"}
          </Button>
        </div>
      </header>

      {error && <ErrorBanner message={error} onRetry={() => void loadFindings()} />}

      {loading ? (
        <LoadingState label="Checking your bills and dues..." />
      ) : findings.length === 0 ? (
        <EmptyState
          title="Nothing needs checking"
          message="No items match the current filter. Run the check anytime after uploading new bills."
          actionLabel="Run check"
          onAction={() => void handleRunInvestigate()}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-7">
            {SEVERITY_ORDER.map((sev) => {
              const items = grouped[sev];
              if (items.length === 0) return null;
              const meta = SEVERITY_META[sev];
              return (
                <section key={sev} className="space-y-2.5">
                  <div className="flex items-center gap-2">
                    <StatusBadge tone={meta.tone} label={meta.label} />
                    <span className="num-tabular text-xs font-semibold text-[var(--ink-secondary)]">
                      {items.length} {items.length === 1 ? "item" : "items"}
                    </span>
                  </div>

                  <div className="space-y-2.5">
                    {items.map((f) => {
                      const copy = getFindingPlainCopy(f.error_type);
                      const isSelected = selected?.id === f.id;
                      return (
                        <button
                          key={f.id}
                          type="button"
                          onClick={() => void handleSelectFinding(f)}
                          className={`surface-card surface-card-interactive pressable flex w-full items-start justify-between gap-3 p-4 text-left ${
                            isSelected ? "ring-2 ring-[var(--accent)]" : ""
                          }`}
                        >
                          <div className="min-w-0 space-y-1.5">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-sm font-bold text-[var(--ink-primary)]">
                                {copy.title}
                              </span>
                              <StatusBadge tone={findingStatusTone(f.status)} label={f.status} />
                            </div>
                            <p className="text-xs text-[var(--ink-secondary)]">{copy.whatToDo}</p>
                            <div className="font-mono-code text-[11px] text-[var(--ink-secondary)]">
                              #{f.id} · {f.record_ids.join(", ")}
                            </div>
                          </div>
                          <ChevronRight
                            className="mt-1 h-5 w-5 shrink-0 text-[var(--ink-secondary)]"
                            aria-hidden="true"
                          />
                        </button>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </div>

          {/* Desktop sticky side panel */}
          <div className="hidden lg:col-span-5 lg:block">
            <InspectorPanel
              title="Technical Evidence"
              subtitle={
                selected
                  ? `Item #${selected.id} · ${formatErrorTypeLabel(selected.error_type)}`
                  : "Select any item to view compared values"
              }
              sticky
            >
              {evidenceBody ?? (
                <p className="text-sm text-[var(--ink-secondary)]">
                  Click an item on the left to inspect compared values, check the source bill, and
                  approve or reject it.
                </p>
              )}
            </InspectorPanel>
          </div>
        </div>
      )}

      {/* Mobile bottom sheet for technical evidence */}
      <BottomSheet
        open={Boolean(selected && mobileSheetOpen)}
        title={selected ? `Item #${selected.id} Evidence` : "Evidence"}
        subtitle={selected ? formatErrorTypeLabel(selected.error_type) : undefined}
        onClose={() => setMobileSheetOpen(false)}
      >
        {evidenceBody}
      </BottomSheet>

      <ConfirmDialog
        open={Boolean(selected && pendingDecision)}
        title={
          pendingDecision === "approve"
            ? `Approve Item #${selected?.id}?`
            : `Reject Item #${selected?.id}?`
        }
        description={
          <p>
            You are about to mark item{" "}
            <span className="font-mono-code font-medium">#{selected?.id}</span> as{" "}
            <strong>{pendingDecision === "approve" ? "approved" : "rejected"}</strong>. Decisions
            are final and preserved across future checks.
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
