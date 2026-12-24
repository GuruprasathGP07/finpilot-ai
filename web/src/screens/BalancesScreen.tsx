import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type {
  DueThisWeekOut,
  FindingOut,
  MetaOut,
  SupplierBalanceOut,
} from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Supplier Balances</h1>
        <p className="text-sm text-gray-600">
          Total billed, paid, outstanding, overdue, and bills due within 7 days.
        </p>
      </div>

      {meta && (
        <div
          role="status"
          className="rounded border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-950"
        >
          Dates are as of <strong>{meta.as_of_date}</strong> (demo data) — {meta.shop_name}
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={() => void loadData()} />}

      {loading ? (
        <LoadingState label="Loading supplier balances..." />
      ) : (
        <>
          <section className="space-y-2">
            <h2 className="text-base font-semibold">Per-Supplier Balances</h2>
            {balances.length === 0 ? (
              <EmptyState message="No supplier balance data available." />
            ) : (
              <div className="overflow-x-auto rounded border border-gray-200 bg-white">
                <table className="min-w-full divide-y divide-gray-200 text-sm">
                  <thead className="bg-gray-50 text-left text-xs font-medium uppercase text-gray-500">
                    <tr>
                      <th className="px-3 py-2">Supplier</th>
                      <th className="px-3 py-2 text-right">Billed</th>
                      <th className="px-3 py-2 text-right">Paid</th>
                      <th className="px-3 py-2 text-right">Outstanding</th>
                      <th className="px-3 py-2 text-right">Due This Week</th>
                      <th className="px-3 py-2 text-right">Overdue Bills</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {balances.map((b) => {
                      const overdueCount = b.open_records.filter((id) =>
                        overdueRecordIds.has(id)
                      ).length;
                      const dueWeekAmt = dueBySupplier.get(b.supplier_id) ?? 0;
                      return (
                        <tr key={b.supplier_id}>
                          <td className="px-3 py-2">
                            <div className="font-medium">{b.supplier_name}</div>
                            <div className="font-mono text-xs text-gray-500">{b.supplier_id}</div>
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {formatINR(b.total_billed)}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {formatINR(b.total_paid)}
                          </td>
                          <td className="px-3 py-2 text-right font-medium tabular-nums">
                            {formatINR(b.outstanding_balance)}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {dueWeekAmt > 0 ? formatINR(dueWeekAmt) : "—"}
                          </td>
                          <td className="px-3 py-2 text-right tabular-nums">
                            {overdueCount > 0 ? (
                              <span className="rounded bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
                                {overdueCount} overdue
                              </span>
                            ) : (
                              <span className="text-xs text-gray-500">0</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-semibold">Due This Week ({dueItems.length})</h2>
            {dueItems.length === 0 ? (
              <EmptyState message="No unpaid bills due within 7 days of the reference date." />
            ) : (
              <div className="overflow-x-auto rounded border border-gray-200 bg-white">
                <table className="min-w-full divide-y divide-gray-200 text-sm">
                  <thead className="bg-gray-50 text-left text-xs font-medium uppercase text-gray-500">
                    <tr>
                      <th className="px-3 py-2">Bill ID</th>
                      <th className="px-3 py-2">Invoice #</th>
                      <th className="px-3 py-2">Supplier</th>
                      <th className="px-3 py-2">Due Date</th>
                      <th className="px-3 py-2 text-right">Days Left</th>
                      <th className="px-3 py-2 text-right">Remaining Due</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {dueItems.map((item) => (
                      <tr key={item.bill_id}>
                        <td className="px-3 py-2 font-mono text-xs">{item.bill_id}</td>
                        <td className="px-3 py-2 font-mono text-xs">{item.invoice_number}</td>
                        <td className="px-3 py-2">{item.supplier_name}</td>
                        <td className="px-3 py-2">{formatDate(item.due_date)}</td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {item.days_until_due}d
                        </td>
                        <td className="px-3 py-2 text-right font-medium tabular-nums">
                          {formatINR(item.remaining_due)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
