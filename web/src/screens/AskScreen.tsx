import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { AgentRunOut, AskOut } from "../api/types";
import { EmptyState, ErrorBanner, LoadingState } from "../components/StatusStates";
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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">Ask FinPilot</h1>
        <p className="text-sm text-gray-600">
          Ask about supplier balances, audit problems, or Indian GST compliance rules.
        </p>
      </div>

      <form onSubmit={(e) => void handleAsk(e)} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g., How much do we owe suppliers this week? or What is the 180-day ITC rule?"
          aria-label="Ask a question"
          className="flex-1 rounded border border-gray-300 bg-white px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={submitting || !question.trim()}
          className="rounded bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-800 disabled:opacity-50"
        >
          {submitting ? "Asking..." : "Ask"}
        </button>
      </form>

      {error && <ErrorBanner message={error} onRetry={() => void loadRuns()} />}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          {active ? (
            <div className="space-y-4 rounded border border-gray-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs text-gray-500">
                  Route: <strong>{active.route}</strong> · Thread{" "}
                  <span className="font-mono">{active.thread_id}</span>
                </div>
                <span
                  className={`rounded px-2 py-0.5 text-xs font-medium ${
                    active.status === "approved"
                      ? "bg-green-100 text-green-800"
                      : active.status === "rejected"
                        ? "bg-red-100 text-red-800"
                        : active.status === "pending_approval"
                          ? "bg-amber-100 text-amber-900"
                          : "bg-gray-100 text-gray-800"
                  }`}
                >
                  {active.status}
                </span>
              </div>

              <div className="text-sm font-medium text-gray-900">{active.question}</div>

              {active.flags.includes("unverified_numbers") && (
                <div className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950">
                  Warning: Flagged as <strong>unverified_numbers</strong>. Verify amounts against
                  source records before approving.
                </div>
              )}

              {active.status === "refused" && (
                <div className="rounded border border-gray-300 bg-gray-50 px-3 py-2 text-xs text-gray-800">
                  <strong>Refused:</strong> Not enough supporting evidence in the GST corpus.
                </div>
              )}

              {active.status === "unclear" && (
                <div className="rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                  <strong>Clarification needed:</strong> Try rephrasing using one of the examples
                  below.
                </div>
              )}

              <div className="whitespace-pre-wrap rounded bg-gray-50 p-3 text-sm text-gray-900">
                {active.report}
              </div>

              {active.citations.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase text-gray-500">
                    Citations ({active.citations.length})
                  </h3>
                  <ul className="space-y-2 text-xs">
                    {active.citations.map((c, idx) => (
                      <li
                        key={`${c.document}-${c.page}-${idx}`}
                        className="rounded border border-gray-200 bg-gray-50 p-2.5"
                      >
                        <div className="font-medium text-gray-900">
                          [{idx + 1}] {c.document} — {c.section} (p. {c.page})
                        </div>
                        <p className="mt-1 text-gray-600">{c.excerpt}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {active.status === "pending_approval" && (
                <div className="flex items-center justify-between gap-3 border-t border-gray-200 pt-3">
                  <span className="text-xs text-amber-900">
                    Pending human approval — review before accepting.
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={deciding}
                      onClick={() => void handleDecide("approve")}
                      className="rounded bg-green-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-800 disabled:opacity-50"
                    >
                      Approve Report
                    </button>
                    <button
                      type="button"
                      disabled={deciding}
                      onClick={() => void handleDecide("reject")}
                      className="rounded bg-red-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-800 disabled:opacity-50"
                    >
                      Reject Report
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <EmptyState message="Submit a question above or select a previous run from the history list." />
          )}
        </div>

        <div className="rounded border border-gray-200 bg-white p-4">
          <h2 className="mb-3 text-base font-semibold">Recent Runs ({runs.length})</h2>
          {runsLoading ? (
            <LoadingState label="Loading history..." />
          ) : runs.length === 0 ? (
            <p className="text-sm text-gray-600">No previous runs yet.</p>
          ) : (
            <ul className="divide-y divide-gray-100 text-xs">
              {runs.map((run) => (
                <li
                  key={run.thread_id}
                  onClick={() =>
                    setActive({
                      thread_id: run.thread_id,
                      question: run.question,
                      route: run.route,
                      report: run.report,
                      citations: run.citations,
                      flags: run.flags,
                      status: run.status,
                    })
                  }
                  className="cursor-pointer py-2.5 hover:bg-gray-50"
                >
                  <div className="line-clamp-2 font-medium text-gray-900">{run.question}</div>
                  <div className="mt-1 flex items-center justify-between text-gray-500">
                    <span>
                      {run.route} · {run.status}
                    </span>
                    <span>{formatDate(run.created_at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
