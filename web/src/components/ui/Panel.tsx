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
      className={`surface-card p-5 ${sticky ? "lg:sticky lg:top-6 lg:self-start" : ""}`}
    >
      <div className="mb-4 border-b border-[var(--border-hairline)] pb-3">
        <h2 className="text-base font-bold text-[var(--ink-primary)]">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-[var(--ink-secondary)]">{subtitle}</p>}
      </div>
      {children}
    </aside>
  );
}
