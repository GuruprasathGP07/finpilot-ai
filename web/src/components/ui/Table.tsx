import type { KeyboardEvent, ReactNode } from "react";

export function LedgerTable({
  caption,
  children,
}: {
  caption: string;
  children: ReactNode;
}) {
  return (
    <div className="overflow-x-auto rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
      <table className="min-w-full border-collapse text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        {children}
      </table>
    </div>
  );
}

export function LedgerHead({ children }: { children: ReactNode }) {
  return (
    <thead className="sticky top-0 z-10 border-b border-[var(--border-strong)] bg-[var(--bg-subtle)] text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
      {children}
    </thead>
  );
}

export function LedgerRow({
  selected = false,
  onActivate,
  children,
}: {
  selected?: boolean;
  onActivate?: () => void;
  children: ReactNode;
}) {
  function handleKeyDown(e: KeyboardEvent<HTMLTableRowElement>) {
    if (!onActivate) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onActivate();
    }
  }

  return (
    <tr
      tabIndex={onActivate ? 0 : undefined}
      aria-selected={onActivate ? selected : undefined}
      onClick={onActivate}
      onKeyDown={onActivate ? handleKeyDown : undefined}
      className={`border-b border-[var(--border-hairline)] last:border-b-0 ${
        onActivate ? "cursor-pointer transition-colors" : ""
      } ${
        selected
          ? "bg-[var(--bg-row-selected)]"
          : onActivate
            ? "hover:bg-[var(--bg-row-hover)]"
            : ""
      }`}
    >
      {children}
    </tr>
  );
}
