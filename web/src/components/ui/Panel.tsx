import type { ReactNode } from "react";

interface PanelProps {
  title: string;
  subtitle?: string;
  sticky?: boolean;
  children: ReactNode;
}

export function InspectorPanel({ title, subtitle, sticky = false, children }: PanelProps) {
  return (
    <aside
      aria-label={title}
      className={`rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 ${
        sticky ? "lg:sticky lg:top-6 lg:self-start" : ""
      }`}
    >
      <div className="mb-3 border-b border-[var(--border-hairline)] pb-2.5">
        <h2 className="text-sm font-semibold text-[var(--ink-primary)]">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-[var(--ink-muted)]">{subtitle}</p>}
      </div>
      {children}
    </aside>
  );
}
