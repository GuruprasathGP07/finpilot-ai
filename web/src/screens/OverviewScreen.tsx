import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { MetaOut, OverviewOut } from "../api/types";
import { ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { formatINR } from "../lib/format";
import { formatLongDateInTimezone, getGreetingInTimezone } from "../lib/greeting";
import { buildOnboardingSteps, shouldShowOnboarding } from "../lib/onboarding";

export function OverviewScreen() {
  const [meta, setMeta] = useState<MetaOut | null>(null);
  const [overview, setOverview] = useState<OverviewOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [metaRes, overviewRes] = await Promise.all([api.getMeta(), api.getOverview()]);
      setMeta(metaRes);
      setOverview(overviewRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  if (loading) {
    return <LoadingState label="Loading shop overview..." />;
  }

  if (error || !meta || !overview) {
    return (
      <ErrorBanner
        message={error || "Overview data is currently unavailable."}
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
      <header className="border-b border-[var(--border-hairline)] pb-5">
        <p className="text-xs font-medium uppercase tracking-wider text-[var(--ink-muted)]">
          {todayLabel} · {meta.shop_name}
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--ink-primary)]">
          {greeting}, {meta.first_name}
        </h1>
        {showOnboarding ? (
          <p className="mt-2 text-sm text-[var(--ink-secondary)]">
            Your shop ledger is empty. Complete the four steps below to start checking supplier
            bills and credit balances.
          </p>
        ) : (
          <p className="mt-2 text-sm text-[var(--ink-secondary)]">
            Total outstanding is{" "}
            <strong className="num-tabular text-[var(--ink-primary)]">
              {formatINR(overview.outstanding)}
            </strong>
            , with{" "}
            <strong className="num-tabular text-[var(--ink-primary)]">
              {formatINR(overview.due_this_week_amount)}
            </strong>{" "}
            due this week across{" "}
            <strong className="num-tabular text-[var(--ink-primary)]">
              {overview.due_this_week_suppliers}
            </strong>{" "}
            {overview.due_this_week_suppliers === 1 ? "supplier" : "suppliers"}, and{" "}
            <strong className="num-tabular text-[var(--ink-primary)]">
              {overview.findings_awaiting_decision}
            </strong>{" "}
            {overview.findings_awaiting_decision === 1 ? "finding" : "findings"} awaiting your
            decision.
          </p>
        )}
      </header>

      {overview.is_demo_shop && (
        <div
          role="status"
          className="rounded-[var(--radius-md)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] px-4 py-2.5 text-sm text-[var(--status-warn-fg)]"
        >
          <strong aria-hidden="true" className="mr-1.5">
            ▲
          </strong>
          Ledger dates are as of <strong className="font-mono-code">{overview.as_of_date}</strong>{" "}
          (demo data)
        </div>
      )}

      {showOnboarding ? (
        <section aria-labelledby="onboarding-heading" className="space-y-3">
          <h2
            id="onboarding-heading"
            className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-secondary)]"
          >
            Get started checklist
          </h2>
          <ol className="divide-y divide-[var(--border-hairline)] rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
            {onboardingSteps.map((step, idx) => (
              <li
                key={step.id}
                className="flex flex-wrap items-center justify-between gap-4 px-4 py-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-[var(--ink-primary)]">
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
                  className="rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm font-medium text-[var(--accent)] hover:bg-[var(--bg-subtle)]"
                >
                  {step.ctaLabel} →
                </Link>
              </li>
            ))}
          </ol>
        </section>
      ) : (
        <section aria-labelledby="attention-heading" className="space-y-3">
        <h2
          id="attention-heading"
          className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-secondary)]"
        >
          Needs your attention
        </h2>

        <div className="divide-y divide-[var(--border-hairline)] rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
          <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-[var(--ink-primary)]">
                  1. Bills due this week
                </span>
                <StatusBadge
                  tone={overview.due_this_week_amount > 0 ? "warn" : "ok"}
                  label={
                    overview.due_this_week_suppliers > 0
                      ? `${overview.due_this_week_suppliers} suppliers`
                      : "None due"
                  }
                />
              </div>
              <p className="text-sm text-[var(--ink-secondary)]">
                <span className="num-tabular font-medium text-[var(--ink-primary)]">
                  {formatINR(overview.due_this_week_amount)}
                </span>{" "}
                due within 7 days of{" "}
                <span className="font-mono-code">{overview.as_of_date}</span>.
              </p>
            </div>
            <Link
              to="/balances"
              className="rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm font-medium text-[var(--accent)] hover:bg-[var(--bg-subtle)]"
            >
              Open What I owe →
            </Link>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-[var(--ink-primary)]">
                  2. Overdue unpaid bills
                </span>
                <StatusBadge
                  tone={overview.overdue_count > 0 ? "error" : "ok"}
                  label={
                    overview.overdue_count > 0
                      ? `${overview.overdue_count} overdue`
                      : "None overdue"
                  }
                />
              </div>
              <p className="text-sm text-[var(--ink-secondary)]">
                <span className="num-tabular font-medium text-[var(--ink-primary)]">
                  {formatINR(overview.overdue_amount)}
                </span>{" "}
                past due across{" "}
                <span className="num-tabular font-medium text-[var(--ink-primary)]">
                  {overview.overdue_count}
                </span>{" "}
                {overview.overdue_count === 1 ? "bill" : "bills"}.
              </p>
            </div>
            <Link
              to="/balances"
              className="rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm font-medium text-[var(--accent)] hover:bg-[var(--bg-subtle)]"
            >
              Review overdue →
            </Link>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-semibold text-[var(--ink-primary)]">
                  3. Audit findings awaiting decision
                </span>
                <StatusBadge
                  tone={overview.open_findings_count > 0 ? "warn" : "ok"}
                  label={`${overview.open_findings_count} open`}
                />
              </div>
              <p className="text-sm text-[var(--ink-secondary)]">
                <span className="num-tabular font-medium text-[var(--ink-primary)]">
                  {overview.findings_awaiting_decision}
                </span>{" "}
                validator findings require your approve or reject decision.
              </p>
            </div>
            <Link
              to="/issues"
              className="rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm font-medium text-[var(--accent)] hover:bg-[var(--bg-subtle)]"
            >
              Open Needs checking →
            </Link>
          </div>
        </div>
      </section>
      )}
    </div>
  );
}
