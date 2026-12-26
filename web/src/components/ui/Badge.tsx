import { AlertTriangle, CheckCircle2, Circle, XCircle } from "lucide-react";

type BadgeTone = "ok" | "warn" | "error" | "neutral";

interface StatusBadgeProps {
  tone: BadgeTone;
  label: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  ok: "bg-[var(--status-ok-bg)] text-[var(--status-ok-fg)] border-[var(--status-ok-border)]",
  warn: "bg-[var(--status-warn-bg)] text-[var(--status-warn-fg)] border-[var(--status-warn-border)]",
  error: "bg-[var(--status-err-bg)] text-[var(--status-err-fg)] border-[var(--status-err-border)]",
  neutral:
    "bg-[var(--status-neutral-bg)] text-[var(--status-neutral-fg)] border-[var(--status-neutral-border)]",
};

function ToneIcon({ tone }: { tone: BadgeTone }) {
  const props = { className: "h-3.5 w-3.5 shrink-0", "aria-hidden": true as const };
  if (tone === "ok") return <CheckCircle2 {...props} />;
  if (tone === "warn") return <AlertTriangle {...props} />;
  if (tone === "error") return <XCircle {...props} />;
  return <Circle {...props} />;
}

/** Semantic chip always pairing an icon with a clear text label (never colour alone). */
export function StatusBadge({ tone, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold ${TONE_CLASSES[tone]}`}
    >
      <ToneIcon tone={tone} />
      <span>{label}</span>
    </span>
  );
}
