import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  Send,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { AgentRunOut, AskOut } from "../api/types";
import { ErrorBanner, LoadingState } from "../components/StatusStates";
import { StatusBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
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

const SAMPLE_QUESTIONS = [
  "How much do we owe suppliers this week?",
  "What bill problems were found?",
  "What is the 180-day GST ITC payment rule?",
  "When should a bill charge IGST instead of CGST and SGST?",
];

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

  async function submitQuestion(rawQuestion: string) {
    const trimmed = rawQuestion.trim();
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

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    await submitQuestion(question);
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

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-[28px] font-bold leading-tight tracking-tight text-[var(--ink-primary)]">
              Ask about GST
            </h1>
            <span className="inline-flex items-center gap-1 rounded-full border border-[var(--accent)]/20 bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-bold text-[var(--accent)]">
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              Beta
            </span>
          </div>
          <p className="mt-0.5 text-sm text-[var(--ink-secondary)]">
            Ask about your supplier dues, bill problems, or Indian GST rules with citations.
          </p>
        </div>
      </header>

      {/* Sample Question Chips */}
      <div className="flex flex-wrap gap-2" aria-label="Sample questions">
        {SAMPLE_QUESTIONS.map((sample) => (
          <button
            key={sample}
            type="button"
            disabled={submitting}
            onClick={() => void submitQuestion(sample)}
            className="pressable rounded-full border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2 text-xs font-semibold text-[var(--ink-primary)] hover:border-[var(--accent)] hover:bg-[var(--accent-soft)] hover:text-[var(--accent)] disabled:opacity-50"
          >
            {sample}
          </button>
        ))}
      </div>

      {error && <ErrorBanner message={error} onRetry={() => void loadRuns()} />}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Chat Column */}
        <div className="space-y-4 lg:col-span-8">
          <div className="surface-card flex flex-col gap-4 p-5">
            {active ? (
              <div className="space-y-4">
                {/* User Message Bubble */}
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-[16px] rounded-br-[4px] bg-[var(--accent)] px-4 py-3 text-sm font-medium text-white shadow-xs">
                    {active.question}
                  </div>
                </div>

                {/* Assistant Bubble */}
                <div className="space-y-3 rounded-[16px] rounded-bl-[4px] border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[var(--ink-secondary)]">
                      FinPilot Assistant · <span className="uppercase">{active.route}</span>
                    </span>
                    <StatusBadge
                      tone={runStatusTone(active.status)}
                      label={runStatusLabel(active.status)}
                    />
                  </div>

                  {active.flags.includes("unverified_numbers") && (
                    <div
                      role="alert"
                      className="flex items-start gap-2 rounded-[10px] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)] px-3 py-2 text-xs font-medium text-[var(--status-warn-fg)]"
                    >
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>
                        Flagged as <strong>unverified_numbers</strong>. Verify amounts against your
                        source bills before approving.
                      </span>
                    </div>
                  )}

                  {active.status === "refused" && (
                    <div
                      role="status"
                      className="rounded-[10px] border border-[var(--status-neutral-border)] bg-[var(--status-neutral-bg)] px-3 py-2 text-xs text-[var(--status-neutral-fg)]"
                    >
                      <strong>Refused:</strong> Not enough supporting evidence in the GST corpus.
                    </div>
                  )}

                  {active.status === "unclear" && (
                    <div
                      role="status"
                      className="rounded-[10px] border border-[var(--accent)]/25 bg-[var(--accent-soft)] px-3 py-2 text-xs text-[var(--accent)]"
                    >
                      <strong>Clarification needed:</strong> Try tapping one of the sample
                      questions above.
                    </div>
                  )}

                  <div className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--ink-primary)]">
                    {active.report}
                  </div>

                  {active.citations.length > 0 && (
                    <div className="space-y-2 border-t border-[var(--border-hairline)] pt-3">
                      <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[var(--ink-secondary)]">
                        <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                        Citations ({active.citations.length})
                      </div>
                      <ol className="space-y-2 text-xs">
                        {active.citations.map((c, idx) => (
                          <li
                            key={`${c.document}-${c.page}-${idx}`}
                            className="rounded-[10px] border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-2.5"
                          >
                            <div className="font-semibold text-[var(--ink-primary)]">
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
                      <span className="text-xs font-semibold text-[var(--status-warn-fg)]">
                        Pending your approval — review before accepting.
                      </span>
                      <div className="flex gap-2">
                        <Button
                          variant="approve"
                          size="sm"
                          disabled={deciding}
                          onClick={() => void handleDecide("approve")}
                        >
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          Approve
                        </Button>
                        <Button
                          variant="reject"
                          size="sm"
                          disabled={deciding}
                          onClick={() => void handleDecide("reject")}
                        >
                          <XCircle className="h-4 w-4" aria-hidden="true" />
                          Reject
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center px-4 py-8 text-center">
                <svg
                  width="56"
                  height="56"
                  viewBox="0 0 64 64"
                  fill="none"
                  aria-hidden="true"
                  className="mb-3"
                >
                  <rect x="10" y="10" width="44" height="44" rx="14" fill="#E8EBFA" />
                  <rect
                    x="20"
                    y="20"
                    width="24"
                    height="24"
                    rx="6"
                    fill="#FFFFFF"
                    stroke="#2F3E9E"
                    strokeWidth="2"
                  />
                  <path d="M26 29H38" stroke="#2F3E9E" strokeWidth="2" strokeLinecap="round" />
                  <path d="M26 35H34" stroke="#4B5563" strokeWidth="2" strokeLinecap="round" />
                </svg>
                <h2 className="text-base font-bold text-[var(--ink-primary)]">
                  Ask your shop assistant
                </h2>
                <p className="mt-1 max-w-sm text-sm text-[var(--ink-secondary)]">
                  Tap a sample question above or type your own question about supplier dues, bill
                  checks, or GST rules.
                </p>
              </div>
            )}

            {/* Chat Composer */}
            <form
              onSubmit={(e) => void handleAsk(e)}
              className="flex flex-col gap-2.5 border-t border-[var(--border-hairline)] pt-4 sm:flex-row"
            >
              <label htmlFor="ask-question-input" className="sr-only">
                Type your question
              </label>
              <input
                id="ask-question-input"
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about supplier dues, bill errors, or GST rules..."
                className="min-h-[46px] flex-1 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 py-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)]"
              />
              <Button
                type="submit"
                variant="primary"
                size="md"
                disabled={submitting || !question.trim()}
                className="min-h-[46px]"
              >
                <Send className="h-4 w-4" aria-hidden="true" />
                {submitting ? "Asking..." : "Send"}
              </Button>
            </form>
          </div>
        </div>

        {/* Recent Questions Sidebar */}
        <div className="lg:col-span-4">
          <InspectorPanel title="Recent Questions" subtitle={`${runs.length} recorded`} sticky>
            {runsLoading ? (
              <LoadingState label="Loading history..." />
            ) : runs.length === 0 ? (
              <p className="text-sm text-[var(--ink-secondary)]">No questions asked yet.</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {runs.map((run) => {
                  const isSelected = active?.thread_id === run.thread_id;
                  return (
                    <li key={run.thread_id}>
                      <button
                        type="button"
                        onClick={() => selectRun(run)}
                        className={`pressable w-full rounded-[12px] border p-3 text-left transition-colors ${
                          isSelected
                            ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                            : "border-[var(--border-hairline)] bg-[var(--bg-surface)] hover:bg-[var(--bg-row-hover)]"
                        }`}
                      >
                        <div className="line-clamp-2 font-semibold text-[var(--ink-primary)]">
                          {run.question}
                        </div>
                        <div className="mt-2 flex items-center justify-between gap-2">
                          <StatusBadge
                            tone={runStatusTone(run.status)}
                            label={`${run.route} · ${runStatusLabel(run.status)}`}
                          />
                          <span className="inline-flex items-center gap-1 text-[11px] text-[var(--ink-secondary)]">
                            <Clock className="h-3 w-3" aria-hidden="true" />
                            {formatDate(run.created_at)}
                          </span>
                        </div>
                      </button>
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
