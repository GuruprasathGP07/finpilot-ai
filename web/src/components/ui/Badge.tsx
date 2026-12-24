type BadgeTone = "ok" | "warn" | "error" | "neutral";

interface StatusBadgeProps {
  tone: BadgeTone;
  label: string;
}

const MARKERS: Record<BadgeTone, string> = {
  ok: "✓",
  warn: "▲",
  error: "✕",
  neutral: "●",
};

const TONE_CLASSES: Record<BadgeTone, string> = {
  ok: "bg-[var(--status-ok-bg)] text-[var(--status-ok-fg)] border-[var(--status-ok-border)]",
  warn: "bg-[var(--status-warn-bg)] text-[var(--status-warn-fg)] border-[var(--status-warn-border)]",
  error: "bg-[var(--status-err-bg)] text-[var(--status-err-fg)] border-[var(--status-err-border)]",
  neutral:
    "bg-[var(--status-neutral-bg)] text-[var(--status-neutral-fg)] border-[var(--status-neutral-border)]",
};

/** Status badge always pairs a geometric marker with a text label (never colour alone). */
export function StatusBadge({ tone, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-[var(--radius-sm)] border px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      <span aria-hidden="true" className="text-[10px] leading-none">
        {MARKERS[tone]}
      </span>
      <span>{label}</span>
    </span>
  );
}
