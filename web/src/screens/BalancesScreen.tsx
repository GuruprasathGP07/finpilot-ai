import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type {
  DueThisWeekOut,
  FindingOut,
  MetaOut,
  SupplierBalanceOut,
} from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { LedgerHead, LedgerRow, LedgerTable } from "../components/ui/Table";
import { formatDate, formatINR } from "../lib/format";

export function BalancesScreen() {
  const [meta, setMeta] = useState<MetaOut | null>(null);
  const [balances, setBalances] = useState<SupplierBalanceOut[]>([]);
  const [dueItems, setDueItems] = useState<DueThisWeekOut[]>([]);
  const [overdueFindings, setOverdueFindings] = useState<FindingOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
      setError(err instanceof Error ? err.message : "Failed to load balances.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const overdueRecordIds = new Set(overdueFindings.flatMap((f) => f.record_ids));
  const dueBySupplier = new Map<string, number>();
  for (const item of dueItems) {
    if (item.supplier_id) {
      dueBySupplier.set(
        item.supplier_id,
        (dueBySupplier.get(item.supplier_id) ?? 0) + item.remaining_due
      );
    }
  }

  const totalOutstanding = balances.reduce((acc, b) => acc + b.outstanding_balance, 0);
  const totalDueWeek = dueItems.reduce((acc, d) => acc + d.remaining_due, 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
            What I owe
          </h1>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            Supplier credit ledger — billed, paid, outstanding, overdue, and due within 7 days.
          </p>
        </div>

        {!loading && balances.length > 0 && (
          <div className="flex flex-wrap gap-6 text-right">
            <div>
              <div className="text-xs uppercase tracking-wider text-[var(--ink-muted)]">
                Total Outstanding
              </div>
              <div className="num-tabular text-lg font-semibold text-[var(--ink-primary)]">
                {formatINR(totalOutstanding)}
              </div>
            </div>
            <div>
              <div className="text-xs uppercase tracking-wider text-[var(--ink-muted)]">
                Due This Week
              </div>
              <div className="num-tabular text-lg font-semibold text-[var(--accent)]">
                {formatINR(totalDueWeek)}
              </div>
            </div>
          </div>
        )}
      </div>

      {meta && (
        <div
          role="status"
          className="rounded-[var(--radius-md)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] px-4 py-2.5 text-sm text-[var(--status-warn-fg)]"
        >
          <strong aria-hidden="true" className="mr-1.5">
            ▲
          </strong>
          Dates are as of <strong className="font-mono-code">{meta.as_of_date}</strong> (demo data)
          — {meta.shop_name}
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={() => void loadData()} />}

      {loading ? (
        <LoadingState label="Loading supplier balances..." />
      ) : (
        <>
          <section aria-labelledby="supplier-balances-heading" className="space-y-2.5">
            <h2
              id="supplier-balances-heading"
              className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-secondary)]"
            >
              Supplier Ledger ({balances.length})
            </h2>
            {balances.length === 0 ? (
              <EmptyState message="No supplier balance data available." />
            ) : (
              <LedgerTable caption="Per-supplier billed, paid, outstanding, and overdue balances">
                <LedgerHead>
                  <tr>
                    <th scope="col" className="px-3 py-2.5">
                      Supplier
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Billed
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Paid
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Outstanding
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Due This Week
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Overdue Status
                    </th>
                  </tr>
                </LedgerHead>
                <tbody>
                  {balances.map((b) => {
                    const overdueCount = b.open_records.filter((id) =>
                      overdueRecordIds.has(id)
                    ).length;
                    const dueWeekAmt = dueBySupplier.get(b.supplier_id) ?? 0;
                    return (
                      <LedgerRow key={b.supplier_id}>
                        <td className="px-3 py-2.5">
                          <div className="font-medium text-[var(--ink-primary)]">
                            {b.supplier_name}
                          </div>
                          <div className="font-mono-code text-xs text-[var(--ink-muted)]">
                            {b.supplier_id}
                          </div>
                        </td>
                        <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right">
                          {formatINR(b.total_billed)}
                        </td>
                        <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right text-[var(--ink-secondary)]">
                          {formatINR(b.total_paid)}
                        </td>
                        <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right font-semibold">
                          {formatINR(b.outstanding_balance)}
                        </td>
                        <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right">
                          {dueWeekAmt > 0 ? formatINR(dueWeekAmt) : "—"}
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-right">
                          {overdueCount > 0 ? (
                            <StatusBadge tone="error" label={`${overdueCount} overdue`} />
                          ) : (
                            <StatusBadge tone="ok" label="Current" />
                          )}
                        </td>
                      </LedgerRow>
                    );
                  })}
                </tbody>
              </LedgerTable>
            )}
          </section>

          <section aria-labelledby="due-this-week-heading" className="space-y-2.5">
            <h2
              id="due-this-week-heading"
              className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-secondary)]"
            >
              Due Within 7 Days ({dueItems.length})
            </h2>
            {dueItems.length === 0 ? (
              <EmptyState message="No unpaid bills due within 7 days of the reference date." />
            ) : (
              <LedgerTable caption="Unpaid bills due this week">
                <LedgerHead>
                  <tr>
                    <th scope="col" className="px-3 py-2.5">
                      Bill ID
                    </th>
                    <th scope="col" className="px-3 py-2.5">
                      Invoice #
                    </th>
                    <th scope="col" className="px-3 py-2.5">
                      Supplier
                    </th>
                    <th scope="col" className="px-3 py-2.5">
                      Due Date
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Days Left
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right">
                      Remaining Due
                    </th>
                  </tr>
                </LedgerHead>
                <tbody>
                  {dueItems.map((item) => (
                    <LedgerRow key={item.bill_id}>
                      <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs">
                        {item.bill_id}
                      </td>
                      <td className="font-mono-code whitespace-nowrap px-3 py-2.5 text-xs">
                        {item.invoice_number}
                      </td>
                      <td className="px-3 py-2.5 font-medium">{item.supplier_name}</td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-xs text-[var(--ink-secondary)]">
                        {formatDate(item.due_date)}
                      </td>
                      <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right">
                        {item.days_until_due}d
                      </td>
                      <td className="num-tabular whitespace-nowrap px-3 py-2.5 text-right font-semibold">
                        {formatINR(item.remaining_due)}
                      </td>
                    </LedgerRow>
                  ))}
                </tbody>
              </LedgerTable>
            )}
          </section>
        </>
      )}
    </div>
  );
}
