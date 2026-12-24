import { useCallback, useEffect, useState, type FormEvent, type KeyboardEvent } from "react";
import { api } from "../api/client";
import type { AgentRunOut, AskOut } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { TextInput } from "../components/ui/Input";
import { InspectorPanel } from "../components/ui/Panel";
import { formatDate } from "../lib/format";

type ActiveResult = {
  thread_id: string;
  question: string;
  route: string;
  report: string;
  citations: AskOut["citations"];
  flags: string[];
  status: AgentRunOut["status"];
};

function runStatusTone(status: AgentRunOut["status"]): "ok" | "error" | "warn" | "neutral" {
  if (status === "approved") return "ok";
  if (status === "rejected") return "error";
  if (status === "pending_approval") return "warn";
  return "neutral";
}

function runStatusLabel(status: AgentRunOut["status"]): string {
  return status.replace(/_/g, " ");
}

export function AskScreen() {
  const [question, setQuestion] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [active, setActive] = useState<ActiveResult | null>(null);
  const [runs, setRuns] = useState<AgentRunOut[]>([]);
  const [runsLoading, setRunsLoading] = useState(true);

  const loadRuns = useCallback(async () => {
    setRunsLoading(true);
    try {
      const res = await api.getRuns(50, 0);
      setRuns(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load history.");
    } finally {
      setRunsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.ask(trimmed);
      setActive({
        thread_id: res.thread_id,
        question: trimmed,
        route: res.route,
        report: res.report,
        citations: res.citations,
        flags: res.flags,
        status: res.status,
      });
      setQuestion("");
      await loadRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ask request failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDecide(decision: "approve" | "reject") {
    if (!active) return;
    setDeciding(true);
    setError(null);
    try {
      const res = await api.decideRun(active.thread_id, decision);
      setActive({ ...active, status: res.status });
      await loadRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record decision.");
    } finally {
      setDeciding(false);
    }
  }

  function selectRun(run: AgentRunOut) {
    setActive({
      thread_id: run.thread_id,
      question: run.question,
      route: run.route,
      report: run.report,
      citations: run.citations,
      flags: run.flags,
      status: run.status,
    });
  }

  function handleRunKeyDown(e: KeyboardEvent<HTMLLIElement>, run: AgentRunOut) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      selectRun(run);
    }
  }

  return (
    <div className="space-y-5">
      <div className="border-b border-[var(--border-hairline)] pb-4">
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">
          Ask about GST
        </h1>
        <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
          Query supplier balances, audit findings, or Indian GST compliance rules with citations.
        </p>
      </div>

      <form
        onSubmit={(e) => void handleAsk(e)}
        className="flex flex-col gap-2 sm:flex-row sm:items-end"
      >
        <TextInput
          id="ask-question-input"
          label="Question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g., How much do we owe suppliers this week? or What is the 180-day ITC rule?"
        />
        <Button type="submit" variant="primary" disabled={submitting || !question.trim()}>
          {submitting ? "Asking..." : "Ask"}
        </Button>
      </form>

      {error && <ErrorBanner message={error} onRetry={() => void loadRuns()} />}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8">
          {active ? (
            <section
              aria-label="Current answer"
              className="space-y-4 rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-3">
                <div className="text-xs text-[var(--ink-secondary)]">
                  Route: <strong className="text-[var(--ink-primary)]">{active.route}</strong> ·
                  Thread <span className="font-mono-code">{active.thread_id}</span>
                </div>
                <StatusBadge
                  tone={runStatusTone(active.status)}
                  label={runStatusLabel(active.status)}
                />
              </div>

              <h2 className="text-base font-semibold text-[var(--ink-primary)]">
                {active.question}
              </h2>

              {active.flags.includes("unverified_numbers") && (
                <div
                  role="alert"
                  className="rounded-[var(--radius-sm)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] px-3 py-2 text-xs text-[var(--status-warn-fg)]"
                >
                  <strong aria-hidden="true" className="mr-1">
                    ▲
                  </strong>
                  Flagged as <strong>unverified_numbers</strong>. Verify amounts against source
                  records before approving.
                </div>
              )}

              {active.status === "refused" && (
                <div
                  role="status"
                  className="rounded-[var(--radius-sm)] border border-[var(--status-neutral-border)] bg-[var(--status-neutral-bg)] px-3 py-2 text-xs text-[var(--status-neutral-fg)]"
                >
                  <strong aria-hidden="true" className="mr-1">
                    ●
                  </strong>
                  <strong>Refused:</strong> Not enough supporting evidence in the GST corpus.
                </div>
              )}

              {active.status === "unclear" && (
                <div
                  role="status"
                  className="rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--accent-soft)] px-3 py-2 text-xs text-[var(--accent)]"
                >
                  <strong>Clarification needed:</strong> Try rephrasing using one of the examples
                  below.
                </div>
              )}

              <div className="whitespace-pre-wrap rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-sm text-[var(--ink-primary)]">
                {active.report}
              </div>

              {active.citations.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
                    Citations ({active.citations.length})
                  </h3>
                  <ol className="space-y-2 text-xs">
                    {active.citations.map((c, idx) => (
                      <li
                        key={`${c.document}-${c.page}-${idx}`}
                        className="rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-2.5"
                      >
                        <div className="font-medium text-[var(--ink-primary)]">
                          <span className="font-mono-code">[{idx + 1}]</span> {c.document} —{" "}
                          {c.section} (p. <span className="num-tabular">{c.page}</span>)
                        </div>
                        <p className="mt-1 text-[var(--ink-secondary)]">{c.excerpt}</p>
                      </li>
                    ))}
                  </ol>
                </div>
              )}

              {active.status === "pending_approval" && (
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-hairline)] pt-3">
                  <span className="text-xs font-medium text-[var(--status-warn-fg)]">
                    ▲ Pending human approval — review before accepting.
                  </span>
                  <div className="flex gap-2">
                    <Button
                      variant="approve"
                      size="sm"
                      disabled={deciding}
                      onClick={() => void handleDecide("approve")}
                    >
                      Approve Report
                    </Button>
                    <Button
                      variant="reject"
                      size="sm"
                      disabled={deciding}
                      onClick={() => void handleDecide("reject")}
                    >
                      Reject Report
                    </Button>
                  </div>
                </div>
              )}
            </section>
          ) : (
            <EmptyState message="Submit a question above or select a previous run from the history list." />
          )}
        </div>

        <div className="lg:col-span-4">
          <InspectorPanel title="Recent Runs" subtitle={`${runs.length} recorded`} sticky>
            {runsLoading ? (
              <LoadingState label="Loading history..." />
            ) : runs.length === 0 ? (
              <p className="text-sm text-[var(--ink-secondary)]">No previous runs yet.</p>
            ) : (
              <ul className="divide-y divide-[var(--border-hairline)] text-xs">
                {runs.map((run) => {
                  const isSelected = active?.thread_id === run.thread_id;
                  return (
                    <li
                      key={run.thread_id}
                      tabIndex={0}
                      aria-selected={isSelected}
                      onClick={() => selectRun(run)}
                      onKeyDown={(e) => handleRunKeyDown(e, run)}
                      className={`cursor-pointer px-2 py-2.5 transition-colors ${
                        isSelected
                          ? "bg-[var(--bg-row-selected)]"
                          : "hover:bg-[var(--bg-row-hover)]"
                      }`}
                    >
                      <div className="line-clamp-2 font-medium text-[var(--ink-primary)]">
                        {run.question}
                      </div>
                      <div className="mt-1.5 flex items-center justify-between gap-2">
                        <StatusBadge
                          tone={runStatusTone(run.status)}
                          label={`${run.route} · ${runStatusLabel(run.status)}`}
                        />
                        <span className="text-[var(--ink-muted)]">
                          {formatDate(run.created_at)}
                        </span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </InspectorPanel>
        </div>
      </div>
    </div>
  );
}
