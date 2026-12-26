import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  FilePlus2,
  IndianRupee,
  MessageCircle,
  MessageSquare,
  PlusCircle,
  ShieldAlert,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type {
  DueThisWeekOut,
  MetaOut,
  OverviewOut,
  SupplierBalanceOut,
} from "../api/types";
import { ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { CountUpAmount } from "../components/ui/CountUpAmount";
import { SupplierAvatar } from "../components/ui/SupplierAvatar";
import { formatDate, formatINR } from "../lib/format";
import { formatLongDateInTimezone, getGreetingInTimezone } from "../lib/greeting";
import { buildOnboardingSteps, shouldShowOnboarding } from "../lib/onboarding";
import { buildWhatsAppDueLink } from "../lib/whatsapp";

const QUICK_ACTIONS = [
  {
    to: "/bills",
    label: "Add bill",
    sublabel: "Upload & extract",
    icon: FilePlus2,
    tint: "bg-[#E8EBFA] text-[#2F3E9E]",
  },
  {
    to: "/records?tab=ledger",
    label: "Record payment",
    sublabel: "Log UPI / NEFT",
    icon: IndianRupee,
    tint: "bg-[#DCFCE7] text-[#15803D]",
  },
  {
    to: "/records?tab=ledger",
    label: "Add entry",
    sublabel: "New credit due",
    icon: PlusCircle,
    tint: "bg-[#FEF3C7] text-[#B45309]",
  },
  {
    to: "/ask",
    label: "Ask",
    sublabel: "GST & dues help",
    icon: MessageSquare,
    tint: "bg-[#E8EBFA] text-[#2F3E9E]",
  },
];

export function OverviewScreen() {
  const [meta, setMeta] = useState<MetaOut | null>(null);
  const [overview, setOverview] = useState<OverviewOut | null>(null);
  const [balances, setBalances] = useState<SupplierBalanceOut[]>([]);
  const [dueThisWeek, setDueThisWeek] = useState<DueThisWeekOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [metaRes, overviewRes, balRes, dueRes] = await Promise.all([
        api.getMeta(),
        api.getOverview(),
        api.getBalances({ limit: 100, offset: 0 }),
        api.getDueThisWeek({ window_days: 7, limit: 100, offset: 0 }),
      ]);
      setMeta(metaRes);
      setOverview(overviewRes);
      setBalances(balRes.items);
      setDueThisWeek(dueRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load home summary.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Earliest due-in-N-days per supplier for supplier chips
  const soonestDueBySupplier = useMemo(() => {
    const map = new Map<string, number>();
    for (const d of dueThisWeek) {
      if (!d.supplier_id) continue;
      const prev = map.get(d.supplier_id);
      if (prev === undefined || d.days_until_due < prev) {
        map.set(d.supplier_id, d.days_until_due);
      }
    }
    return map;
  }, [dueThisWeek]);

  // Chart 1: Top 6 suppliers by outstanding balance
  const topSupplierChartData = useMemo(() => {
    return [...balances]
      .filter((b) => b.outstanding_balance > 0)
      .sort((a, b) => b.outstanding_balance - a.outstanding_balance)
      .slice(0, 6)
      .map((b) => ({
        name:
          b.supplier_name.length > 14
            ? `${b.supplier_name.slice(0, 13)}…`
            : b.supplier_name,
        amount: Math.round(b.outstanding_balance),
      }));
  }, [balances]);

  // Chart 2: Due amount grouped by due_date over the next 7 days
  const dueByDateChartData = useMemo(() => {
    const grouped = new Map<string, number>();
    for (const item of dueThisWeek) {
      grouped.set(item.due_date, (grouped.get(item.due_date) ?? 0) + item.remaining_due);
    }
    return [...grouped.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([dueDate, amount]) => ({
        date: formatDate(dueDate).replace(/,\s*\d{4}$/, ""),
        amount: Math.round(amount),
      }));
  }, [dueThisWeek]);

  const sortedSuppliers = useMemo(() => {
    return [...balances]
      .sort((a, b) => b.outstanding_balance - a.outstanding_balance)
      .slice(0, 8);
  }, [balances]);

  if (loading) {
    return <LoadingState label="Loading your shop summary..." />;
  }

  if (error || !meta || !overview) {
    return (
      <ErrorBanner
        message={error || "Home summary is currently unavailable."}
        onRetry={() => void loadData()}
      />
    );
  }

  const greeting = getGreetingInTimezone(meta.server_time, meta.timezone);
  const todayLabel = formatLongDateInTimezone(meta.server_time, meta.timezone);
  const showOnboarding = shouldShowOnboarding(overview);
  const onboardingSteps = buildOnboardingSteps(overview);

  return (
    <div className="space-y-6">
      {/* Greeting Header */}
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
            {todayLabel} · {meta.shop_name}
          </p>
          <h1 className="mt-1 text-[28px] font-bold leading-tight tracking-tight text-[var(--ink-primary)]">
            {greeting}, {meta.first_name}
          </h1>
        </div>
        {overview.is_demo_shop && (
          <StatusBadge tone="warn" label={`Demo data · as of ${overview.as_of_date}`} />
        )}
      </header>

      {/* Hero Money Card */}
      <section
        aria-label="Total amount you owe"
        className="rounded-[var(--radius-lg)] bg-[var(--accent)] p-5 text-white shadow-[var(--shadow-hero)] sm:p-7"
      >
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2">
            <p className="text-sm font-medium text-white/85">You owe</p>
            <div className="text-[36px] font-bold leading-none tracking-tight sm:text-[40px]">
              <CountUpAmount value={overview.outstanding} />
            </div>

            <div className="flex flex-wrap gap-3 pt-2">
              <div className="rounded-[12px] bg-white/14 px-3.5 py-2 ring-1 ring-white/20">
                <div className="text-xs text-white/80">Due this week</div>
                <div className="num-tabular text-base font-bold text-white">
                  {formatINR(overview.due_this_week_amount)}
                  <span className="ml-1.5 text-xs font-medium text-white/80">
                    · {overview.due_this_week_suppliers}{" "}
                    {overview.due_this_week_suppliers === 1 ? "supplier" : "suppliers"}
                  </span>
                </div>
              </div>

              <div className="rounded-[12px] bg-white/14 px-3.5 py-2 ring-1 ring-white/20">
                <div className="text-xs text-white/80">Overdue</div>
                <div className="num-tabular text-base font-bold text-white">
                  {formatINR(overview.overdue_amount)}
                  <span className="ml-1.5 text-xs font-medium text-white/80">
                    · {overview.overdue_count} {overview.overdue_count === 1 ? "bill" : "bills"}
                  </span>
                </div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-3">
            <Link
              to="/balances"
              className="pressable inline-flex min-h-[48px] items-center justify-center gap-2 rounded-[var(--radius-md)] bg-white px-5 py-2.5 text-sm font-bold text-[var(--accent)] shadow-xs hover:bg-[#E8EBFA]"
            >
              <span>View supplier dues</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </section>

      {/* Quick Actions Row */}
      <section aria-label="Quick actions" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {QUICK_ACTIONS.map((action) => {
          const Icon = action.icon;
          return (
            <Link
              key={action.label}
              to={action.to}
              className="surface-card surface-card-interactive pressable flex flex-col items-start gap-2.5 p-3.5 sm:min-h-[76px] sm:flex-row sm:items-center sm:gap-3 sm:p-4"
            >
              <span
                className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] sm:h-11 sm:w-11 ${action.tint}`}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <div className="text-sm font-bold leading-snug text-[var(--ink-primary)]">
                  {action.label}
                </div>
                <div className="text-xs text-[var(--ink-secondary)]">
                  {action.sublabel}
                </div>
              </div>
            </Link>
          );
        })}
      </section>

      {showOnboarding ? (
        /* New-shop onboarding checklist */
        <section aria-labelledby="onboarding-heading" className="space-y-3">
          <div className="flex items-center justify-between">
            <h2
              id="onboarding-heading"
              className="text-lg font-bold text-[var(--ink-primary)]"
            >
              Get your shop set up
            </h2>
            <span className="text-xs font-semibold text-[var(--ink-secondary)]">
              {onboardingSteps.filter((s) => s.done).length} of {onboardingSteps.length} done
            </span>
          </div>
          <ol className="space-y-3">
            {onboardingSteps.map((step, idx) => (
              <li
                key={step.id}
                className="surface-card flex flex-wrap items-center justify-between gap-4 p-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-[var(--ink-primary)]">
                      {idx + 1}. {step.title}
                    </span>
                    <StatusBadge
                      tone={step.done ? "ok" : "neutral"}
                      label={step.done ? "Done" : "To do"}
                    />
                  </div>
                  <p className="text-sm text-[var(--ink-secondary)]">{step.description}</p>
                </div>
                <Link
                  to={step.to}
                  className="pressable inline-flex min-h-[40px] items-center gap-1.5 rounded-[var(--radius-md)] bg-[var(--accent-soft)] px-3.5 py-2 text-sm font-semibold text-[var(--accent)] hover:bg-[var(--accent)] hover:text-white"
                >
                  <span>{step.ctaLabel}</span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ol>
        </section>
      ) : (
        <>
          {/* Needs Your Attention */}
          <section aria-labelledby="attention-heading" className="space-y-3">
            <h2 id="attention-heading" className="text-lg font-bold text-[var(--ink-primary)]">
              Needs your attention
            </h2>

            <div className="grid gap-3 md:grid-cols-3">
              <Link
                to="/balances"
                className="surface-card surface-card-interactive pressable flex flex-col justify-between gap-3 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-[12px] bg-[var(--status-err-bg)] text-[var(--status-err-fg)]">
                    <AlertTriangle className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <StatusBadge
                    tone={overview.overdue_count > 0 ? "error" : "ok"}
                    label={
                      overview.overdue_count > 0
                        ? `${overview.overdue_count} overdue`
                        : "Settled"
                    }
                  />
                </div>
                <div>
                  <div className="text-sm font-bold text-[var(--ink-primary)]">Overdue bills</div>
                  <div className="num-tabular mt-1 text-xl font-bold text-[var(--ink-primary)]">
                    {formatINR(overview.overdue_amount)}
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--ink-secondary)]">
                    Pay overdue suppliers first to protect credit terms.
                  </p>
                </div>
              </Link>

              <Link
                to="/balances"
                className="surface-card surface-card-interactive pressable flex flex-col justify-between gap-3 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-[12px] bg-[var(--status-warn-bg)] text-[var(--status-warn-fg)]">
                    <CalendarClock className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <StatusBadge
                    tone={overview.due_this_week_amount > 0 ? "warn" : "ok"}
                    label={
                      overview.due_this_week_suppliers > 0
                        ? `${overview.due_this_week_suppliers} suppliers`
                        : "Clear"
                    }
                  />
                </div>
                <div>
                  <div className="text-sm font-bold text-[var(--ink-primary)]">Due this week</div>
                  <div className="num-tabular mt-1 text-xl font-bold text-[var(--ink-primary)]">
                    {formatINR(overview.due_this_week_amount)}
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--ink-secondary)]">
                    Scheduled within 7 days of {overview.as_of_date}.
                  </p>
                </div>
              </Link>

              <Link
                to="/issues"
                className="surface-card surface-card-interactive pressable flex flex-col justify-between gap-3 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-[12px] bg-[var(--status-warn-bg)] text-[var(--status-warn-fg)]">
                    <ShieldAlert className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <StatusBadge
                    tone={overview.open_findings_count > 0 ? "warn" : "ok"}
                    label={
                      overview.open_findings_count > 0
                        ? `${overview.open_findings_count} to check`
                        : "All checked"
                    }
                  />
                </div>
                <div>
                  <div className="text-sm font-bold text-[var(--ink-primary)]">
                    Needs checking
                  </div>
                  <div className="num-tabular mt-1 text-xl font-bold text-[var(--ink-primary)]">
                    {overview.findings_awaiting_decision} items
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--ink-secondary)]">
                    Bill, GST, and GSTR-2B issues waiting for your approval.
                  </p>
                </div>
              </Link>
            </div>
          </section>

          {/* Two Charts: Top Supplier Dues & 7-Day Due Schedule */}
          <section aria-label="Dues charts" className="grid gap-4 lg:grid-cols-2">
            <div className="surface-card p-5">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[var(--ink-primary)]">
                    Top supplier dues
                  </h2>
                  <p className="text-xs text-[var(--ink-secondary)]">
                    Highest unpaid balances right now
                  </p>
                </div>
              </div>
              {topSupplierChartData.length === 0 ? (
                <div className="flex h-52 items-center justify-center text-sm text-[var(--ink-secondary)]">
                  <CheckCircle2 className="mr-2 h-4 w-4 text-[var(--status-ok-fg)]" />
                  All suppliers settled
                </div>
              ) : (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={topSupplierChartData}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 8, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E6F0" horizontal={false} />
                      <XAxis
                        type="number"
                        tickFormatter={(v: number) => `₹${Math.round(v / 1000)}k`}
                        tick={{ fontSize: 12, fill: "#4B5563" }}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={112}
                        tick={{ fontSize: 11, fill: "#111827" }}
                      />
                      <Tooltip
                        formatter={(val) => [formatINR(Number(val ?? 0)), "You owe"]}
                        contentStyle={{
                          borderRadius: 12,
                          border: "1px solid #E2E6F0",
                          fontSize: 12,
                        }}
                      />
                      <Bar
                        dataKey="amount"
                        fill="#2F3E9E"
                        radius={[0, 8, 8, 0]}
                        barSize={20}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="surface-card p-5">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[var(--ink-primary)]">
                    Due this week by day
                  </h2>
                  <p className="text-xs text-[var(--ink-secondary)]">
                    Upcoming bills in the next 7 days
                  </p>
                </div>
              </div>
              {dueByDateChartData.length === 0 ? (
                <div className="flex h-52 items-center justify-center text-sm text-[var(--ink-secondary)]">
                  <CheckCircle2 className="mr-2 h-4 w-4 text-[var(--status-ok-fg)]" />
                  No bills due in the next 7 days
                </div>
              ) : (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={dueByDateChartData}
                      margin={{ top: 4, right: 12, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E6F0" vertical={false} />
                      <XAxis dataKey="date" tick={{ fontSize: 12, fill: "#4B5563" }} />
                      <YAxis
                        tickFormatter={(v: number) => `₹${Math.round(v / 1000)}k`}
                        tick={{ fontSize: 12, fill: "#4B5563" }}
                      />
                      <Tooltip
                        formatter={(val) => [formatINR(Number(val ?? 0)), "Due"]}
                        contentStyle={{
                          borderRadius: 12,
                          border: "1px solid #E2E6F0",
                          fontSize: 12,
                        }}
                      />
                      <Bar
                        dataKey="amount"
                        fill="#B45309"
                        radius={[8, 8, 0, 0]}
                        barSize={28}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </section>

          {/* Supplier Dues List with Avatars, Due-in-N-Days Chips, and WhatsApp Share */}
          <section aria-labelledby="supplier-dues-heading" className="space-y-3">
            <div className="flex items-center justify-between">
              <h2
                id="supplier-dues-heading"
                className="text-lg font-bold text-[var(--ink-primary)]"
              >
                Supplier dues
              </h2>
              <Link
                to="/balances"
                className="inline-flex items-center gap-1 text-sm font-semibold text-[var(--accent)] hover:underline"
              >
                <span>See all ({balances.length})</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>

            <div className="surface-card divide-y divide-[var(--border-hairline)] overflow-hidden">
              {sortedSuppliers.map((sup) => {
                const daysUntil = soonestDueBySupplier.get(sup.supplier_id);
                const settled = sup.outstanding_balance <= 0;
                const dueLabel = settled
                  ? "Settled"
                  : daysUntil !== undefined
                    ? daysUntil === 0
                      ? "Due today"
                      : `Due in ${daysUntil}d`
                    : `${sup.open_records.length} open`;
                const tone = settled
                  ? "ok"
                  : daysUntil !== undefined && daysUntil <= 3
                    ? "error"
                    : daysUntil !== undefined
                      ? "warn"
                      : "neutral";

                const waHref = buildWhatsAppDueLink({
                  supplierName: sup.supplier_name,
                  amount: sup.outstanding_balance,
                  shopName: meta.shop_name,
                  dueLabel,
                });

                return (
                  <div
                    key={sup.supplier_id}
                    className="flex flex-col gap-3 px-4 py-3.5 transition-colors hover:bg-[var(--bg-row-hover)] sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <SupplierAvatar name={sup.supplier_name} />
                      <div className="min-w-0 flex-1">
                        <Link
                          to={`/balances?supplier=${encodeURIComponent(sup.supplier_id)}`}
                          className="block truncate text-sm font-bold text-[var(--ink-primary)] hover:text-[var(--accent)]"
                        >
                          {sup.supplier_name}
                        </Link>
                        <div className="mt-1 flex flex-wrap items-center gap-2">
                          <StatusBadge tone={tone} label={dueLabel} />
                          <span className="text-xs text-[var(--ink-secondary)]">
                            Paid {formatINR(sup.total_paid)} of {formatINR(sup.total_billed)}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-3 border-t border-[var(--border-hairline)] pt-2.5 sm:justify-end sm:border-t-0 sm:pt-0">
                      <div className="sm:text-right">
                        <div className="num-tabular text-base font-bold text-[var(--ink-primary)]">
                          {formatINR(sup.outstanding_balance)}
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
                          aria-label={`Share due summary with ${sup.supplier_name} on WhatsApp`}
                          className="pressable inline-flex min-h-[38px] items-center gap-1.5 rounded-[10px] border border-[var(--status-ok-border)] bg-[var(--status-ok-bg)] px-3 py-1.5 text-xs font-semibold text-[var(--status-ok-fg)] hover:opacity-90"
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
          </section>
        </>
      )}
    </div>
  );
}
