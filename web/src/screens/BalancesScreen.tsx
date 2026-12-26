import {
  ArrowLeft,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  FileText,
  IndianRupee,
  MessageCircle,
  Search,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type {
  BillSummaryOut,
  DueThisWeekOut,
  FindingOut,
  LedgerEntryOut,
  MetaOut,
  PaymentOut,
  SupplierBalanceOut,
} from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { SupplierAvatar } from "../components/ui/SupplierAvatar";
import { formatDate, formatINR } from "../lib/format";
import { buildWhatsAppDueLink } from "../lib/whatsapp";

type TimelineItem = {
  id: string;
  date: string;
  kind: "bill" | "payment";
  title: string;
  subtitle: string;
  amount: number;
};

export function BalancesScreen() {
  const [searchParams, setSearchParams] = useSearchParams();
  const selectedSupplierId = searchParams.get("supplier");

  const [meta, setMeta] = useState<MetaOut | null>(null);
  const [balances, setBalances] = useState<SupplierBalanceOut[]>([]);
  const [dueItems, setDueItems] = useState<DueThisWeekOut[]>([]);
  const [overdueFindings, setOverdueFindings] = useState<FindingOut[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Per-supplier detail state (timeline + reconciliation)
  const [supBills, setSupBills] = useState<BillSummaryOut[]>([]);
  const [supLedger, setSupLedger] = useState<LedgerEntryOut[]>([]);
  const [supPayments, setSupPayments] = useState<PaymentOut[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [metaRes, balRes, dueRes, overdueRes] = await Promise.all([
        api.getMeta(),
        api.getBalances({ limit: 200 }),
        api.getDueThisWeek({ limit: 200 }),
        api.getFindings({ error_type: "overdue_unpaid_bill", limit: 200 }),
      ]);
      setMeta(metaRes);
      setBalances(balRes.items);
      setDueItems(dueRes.items);
      setOverdueFindings(overdueRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load supplier dues.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (!selectedSupplierId) {
      setSupBills([]);
      setSupLedger([]);
      setSupPayments([]);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    Promise.all([
      api.getBills({ supplier_id: selectedSupplierId, limit: 200 }),
      api.getLedgerEntries({ supplier_id: selectedSupplierId, limit: 200 }),
      api.getPayments({ supplier_id: selectedSupplierId, limit: 200 }),
    ])
      .then(([billsRes, ledRes, payRes]) => {
        if (cancelled) return;
        setSupBills(billsRes.items);
        setSupLedger(ledRes.items);
        setSupPayments(payRes.items);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load supplier timeline.");
        }
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSupplierId]);

  const overdueRecordIds = useMemo(
    () => new Set(overdueFindings.flatMap((f) => f.record_ids)),
    [overdueFindings]
  );

  const soonestDueBySupplier = useMemo(() => {
    const map = new Map<string, number>();
    for (const d of dueItems) {
      if (!d.supplier_id) continue;
      const prev = map.get(d.supplier_id);
      if (prev === undefined || d.days_until_due < prev) {
        map.set(d.supplier_id, d.days_until_due);
      }
    }
    return map;
  }, [dueItems]);

  const selectedBalance = useMemo(
    () => balances.find((b) => b.supplier_id === selectedSupplierId) ?? null,
    [balances, selectedSupplierId]
  );

  const timeline = useMemo<TimelineItem[]>(() => {
    const items: TimelineItem[] = [];
    for (const b of supBills) {
      items.push({
        id: `bill-${b.bill_id}`,
        date: b.bill_date || "",
        kind: "bill",
        title: `Bill ${b.invoice_number || b.bill_id}`,
        subtitle: b.due_date ? `Due ${formatDate(b.due_date)}` : b.bill_id,
        amount: b.grand_total ?? 0,
      });
    }
    for (const p of supPayments) {
      items.push({
        id: `pay-${p.payment_id}`,
        date: p.payment_date,
        kind: "payment",
        title: `Payment via ${p.mode}`,
        subtitle: p.reference ? `Ref ${p.reference}` : p.bill_id || "On account",
        amount: p.amount,
      });
    }
    return items.sort((a, b) => b.date.localeCompare(a.date));
  }, [supBills, supPayments]);

  const filteredBalances = useMemo(() => {
    const q = search.trim().toLowerCase();
    return [...balances]
      .filter((b) => !q || b.supplier_name.toLowerCase().includes(q) || b.supplier_id.toLowerCase().includes(q))
      .sort((a, b) => b.outstanding_balance - a.outstanding_balance);
  }, [balances, search]);

  const totalOutstanding = balances.reduce((acc, b) => acc + b.outstanding_balance, 0);
  const totalDueWeek = dueItems.reduce((acc, d) => acc + d.remaining_due, 0);

  // --- SUPPLIER DETAIL VIEW (Timeline + Reconciliation) ---
  if (selectedSupplierId && selectedBalance) {
    const billsSum = supBills.reduce((s, b) => s + (b.grand_total ?? 0), 0);
    const ledgerSum = supLedger.reduce((s, l) => s + l.amount, 0);
    const paymentsSum = supPayments.reduce((s, p) => s + p.amount, 0);
    const billsVsLedgerDiff = Math.round((billsSum - ledgerSum) * 100) / 100;
    const settled = selectedBalance.outstanding_balance <= 0;
    const waHref = buildWhatsAppDueLink({
      supplierName: selectedBalance.supplier_name,
      amount: selectedBalance.outstanding_balance,
      shopName: meta?.shop_name || "Our Shop",
    });

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setSearchParams({})}
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            All suppliers
          </Button>
          <div className="flex flex-wrap gap-2">
            {!settled && (
              <a
                href={waHref}
                target="_blank"
                rel="noopener noreferrer"
                className="pressable inline-flex min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] px-3.5 py-1.5 text-xs font-semibold text-[var(--status-ok-fg)]"
              >
                <MessageCircle className="h-4 w-4" aria-hidden="true" />
                Share on WhatsApp
              </a>
            )}
            <Link
              to="/records?tab=ledger"
              className="pressable inline-flex min-h-[38px] items-center gap-1.5 rounded-[10px] bg-[var(--accent)] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-hover)]"
            >
              <IndianRupee className="h-3.5 w-3.5" aria-hidden="true" />
              Record payment
            </Link>
          </div>
        </div>

        {/* Supplier Header Card */}
        <section className="surface-card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <SupplierAvatar name={selectedBalance.supplier_name} size="lg" />
              <div>
                <h1 className="text-xl font-bold text-[var(--ink-primary)] sm:text-2xl">
                  {selectedBalance.supplier_name}
                </h1>
                <p className="font-mono-code text-xs text-[var(--ink-secondary)]">
                  {selectedBalance.supplier_id} · {selectedBalance.open_records.length} open bills
                </p>
              </div>
            </div>
            <div className="text-left sm:text-right">
              <div className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                {settled ? "Account status" : "You owe"}
              </div>
              <div className="num-tabular text-[28px] font-bold text-[var(--ink-primary)]">
                {formatINR(selectedBalance.outstanding_balance)}
              </div>
            </div>
          </div>

          {/* Reconciliation Summary Strip */}
          <div className="mt-5 grid gap-3 border-t border-[var(--border-hairline)] pt-5 sm:grid-cols-4">
            <div className="rounded-[12px] bg-[var(--bg-canvas)] p-3.5">
              <div className="text-xs font-medium text-[var(--ink-secondary)]">Bills total</div>
              <div className="num-tabular mt-1 text-base font-bold text-[var(--ink-primary)]">
                {formatINR(billsSum)}
              </div>
              <div className="text-[11px] text-[var(--ink-secondary)]">{supBills.length} bills</div>
            </div>
            <div className="rounded-[12px] bg-[var(--bg-canvas)] p-3.5">
              <div className="text-xs font-medium text-[var(--ink-secondary)]">Dues ledger total</div>
              <div className="num-tabular mt-1 text-base font-bold text-[var(--ink-primary)]">
                {formatINR(ledgerSum)}
              </div>
              <div className="text-[11px] text-[var(--ink-secondary)]">
                {supLedger.length} entries
              </div>
            </div>
            <div className="rounded-[12px] bg-[var(--bg-canvas)] p-3.5">
              <div className="text-xs font-medium text-[var(--ink-secondary)]">Payments made</div>
              <div className="num-tabular mt-1 text-base font-bold text-[var(--status-ok-fg)]">
                {formatINR(paymentsSum)}
              </div>
              <div className="text-[11px] text-[var(--ink-secondary)]">
                {supPayments.length} payments
              </div>
            </div>
            <div className="rounded-[12px] bg-[var(--bg-canvas)] p-3.5">
              <div className="text-xs font-medium text-[var(--ink-secondary)]">
                Bills vs Dues check
              </div>
              <div className="mt-1">
                {Math.abs(billsVsLedgerDiff) < 1 ? (
                  <StatusBadge tone="ok" label="Matched" />
                ) : (
                  <StatusBadge
                    tone="warn"
                    label={`Diff ${formatINR(Math.abs(billsVsLedgerDiff))}`}
                  />
                )}
              </div>
              <div className="mt-1 text-[11px] text-[var(--ink-secondary)]">
                Reconciliation status
              </div>
            </div>
          </div>
        </section>

        {/* Timeline of Bills & Payments */}
        <section aria-labelledby="timeline-heading" className="space-y-3">
          <h2 id="timeline-heading" className="text-lg font-bold text-[var(--ink-primary)]">
            Bills &amp; payments timeline ({timeline.length})
          </h2>

          {detailLoading ? (
            <LoadingState label="Loading supplier timeline..." />
          ) : timeline.length === 0 ? (
            <EmptyState
              title="No bills or payments yet"
              message="Upload a bill or record a payment to start tracking this supplier."
              actionLabel="Record payment"
              actionTo="/records?tab=ledger"
            />
          ) : (
            <ol className="surface-card divide-y divide-[var(--border-hairline)] overflow-hidden">
              {timeline.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5"
                >
                  <div className="flex items-center gap-3">
                    <span
                      className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] ${
                        item.kind === "payment"
                          ? "bg-[var(--status-ok-bg)] text-[var(--status-ok-fg)]"
                          : "bg-[var(--accent-soft)] text-[var(--accent)]"
                      }`}
                    >
                      {item.kind === "payment" ? (
                        <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                      ) : (
                        <FileText className="h-5 w-5" aria-hidden="true" />
                      )}
                    </span>
                    <div>
                      <div className="text-sm font-bold text-[var(--ink-primary)]">
                        {item.title}
                      </div>
                      <div className="text-xs text-[var(--ink-secondary)]">
                        {formatDate(item.date)} · {item.subtitle}
                      </div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div
                      className={`num-tabular text-base font-bold ${
                        item.kind === "payment"
                          ? "text-[var(--status-ok-fg)]"
                          : "text-[var(--ink-primary)]"
                      }`}
                    >
                      {item.kind === "payment" ? "−" : "+"}
                      {formatINR(item.amount)}
                    </div>
                    <div className="text-[11px] font-medium text-[var(--ink-secondary)]">
                      {item.kind === "payment" ? "Paid" : "Billed"}
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>
    );
  }

  // --- SUPPLIER DUES LIST VIEW ---
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[var(--ink-primary)]">
            Dues
          </h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            Tap any supplier to see their bills, payments timeline, and reconciliation.
          </p>
        </div>

        {!loading && balances.length > 0 && (
          <div className="flex flex-wrap gap-3">
            <div className="surface-card px-4 py-2.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                Total you owe
              </div>
              <div className="num-tabular text-xl font-bold text-[var(--ink-primary)]">
                {formatINR(totalOutstanding)}
              </div>
            </div>
            <div className="surface-card px-4 py-2.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                Due this week
              </div>
              <div className="num-tabular text-xl font-bold text-[var(--accent)]">
                {formatINR(totalDueWeek)}
              </div>
            </div>
          </div>
        )}
      </header>

      {meta && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative flex-1 sm:max-w-sm">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[var(--ink-secondary)]"
              aria-hidden="true"
            />
            <input
              type="search"
              aria-label="Search suppliers"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search supplier name..."
              className="min-h-[42px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] py-2 pr-3.5 pl-10 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)]"
            />
          </div>
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-secondary)]">
            <CalendarClock className="h-4 w-4" aria-hidden="true" />
            As of <strong className="font-mono-code">{meta.as_of_date}</strong>
          </span>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={() => void loadData()} />}

      {loading ? (
        <LoadingState label="Loading supplier dues..." />
      ) : filteredBalances.length === 0 ? (
        <EmptyState
          title="No suppliers found"
          message="Add a supplier in Records to start tracking what you owe."
          actionLabel="Add supplier"
          actionTo="/records"
        />
      ) : (
        <div className="surface-card divide-y divide-[var(--border-hairline)] overflow-hidden">
          {filteredBalances.map((b) => {
            const overdueCount = b.open_records.filter((id) => overdueRecordIds.has(id)).length;
            const daysUntil = soonestDueBySupplier.get(b.supplier_id);
            const settled = b.outstanding_balance <= 0;

            const badge = settled
              ? { tone: "ok" as const, label: "Settled" }
              : overdueCount > 0
                ? { tone: "error" as const, label: `${overdueCount} overdue` }
                : daysUntil !== undefined
                  ? {
                      tone: "warn" as const,
                      label: daysUntil === 0 ? "Due today" : `Due in ${daysUntil}d`,
                    }
                  : { tone: "neutral" as const, label: `${b.open_records.length} open` };

            const waHref = buildWhatsAppDueLink({
              supplierName: b.supplier_name,
              amount: b.outstanding_balance,
              shopName: meta?.shop_name || "Our Shop",
              dueLabel: badge.label,
            });

            return (
              <div
                key={b.supplier_id}
                className="flex flex-col gap-3 px-4 py-4 transition-colors hover:bg-[var(--bg-row-hover)] sm:flex-row sm:items-center sm:justify-between"
              >
                <button
                  type="button"
                  onClick={() => setSearchParams({ supplier: b.supplier_id })}
                  className="flex min-w-0 flex-1 items-center gap-3 text-left"
                >
                  <SupplierAvatar name={b.supplier_name} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-base font-bold text-[var(--ink-primary)]">
                        {b.supplier_name}
                      </span>
                      <ArrowUpRight
                        className="h-4 w-4 shrink-0 text-[var(--ink-secondary)]"
                        aria-hidden="true"
                      />
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2">
                      <StatusBadge tone={badge.tone} label={badge.label} />
                      <span className="text-xs text-[var(--ink-secondary)]">
                        Paid {formatINR(b.total_paid)} of {formatINR(b.total_billed)}
                      </span>
                    </div>
                  </div>
                </button>

                <div className="flex items-center justify-between gap-3 border-t border-[var(--border-hairline)] pt-2.5 sm:justify-end sm:border-t-0 sm:pt-0">
                  <div className="sm:text-right">
                    <div className="num-tabular text-lg font-bold text-[var(--ink-primary)]">
                      {formatINR(b.outstanding_balance)}
                    </div>
                    <div className="text-[11px] font-medium text-[var(--ink-secondary)]">
                      {settled ? "Settled" : "You owe"}
                    </div>
                  </div>

                  {!settled && (
                    <a
                      href={waHref}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`Share dues with ${b.supplier_name} on WhatsApp`}
                      className="pressable inline-flex min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] px-3 py-1.5 text-xs font-semibold text-[var(--status-ok-fg)]"
                    >
                      <MessageCircle className="h-4 w-4" aria-hidden="true" />
                      <span>WhatsApp</span>
                    </a>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
