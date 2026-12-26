import { AlertCircle, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Button } from "./ui/Button";

interface ErrorBannerProps {
  message: string;
  onRetry?: () => void;
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="surface-card flex items-center gap-3 px-5 py-6 text-sm font-medium text-[var(--ink-secondary)]"
    >
      <span
        aria-hidden="true"
        className="h-4 w-4 animate-spin rounded-full border-2 border-[var(--accent-soft)] border-t-[var(--accent)]"
      />
      <span>{label}</span>
    </div>
  );
}

interface EmptyStateProps {
  message: string;
  title?: string;
  actionLabel?: string;
  actionTo?: string;
  onAction?: () => void;
  icon?: ReactNode;
}

export function EmptyState({
  message,
  title,
  actionLabel,
  actionTo,
  onAction,
}: EmptyStateProps) {
  return (
    <div className="surface-card flex flex-col items-center justify-center px-6 py-10 text-center">
      <svg
        width="64"
        height="64"
        viewBox="0 0 64 64"
        fill="none"
        aria-hidden="true"
        className="mb-3"
      >
        <rect x="10" y="10" width="44" height="44" rx="14" fill="#E8EBFA" />
        <rect x="20" y="20" width="24" height="24" rx="6" fill="#FFFFFF" stroke="#2F3E9E" strokeWidth="2" />
        <path d="M26 29H38" stroke="#2F3E9E" strokeWidth="2" strokeLinecap="round" />
        <path d="M26 35H34" stroke="#4B5563" strokeWidth="2" strokeLinecap="round" />
      </svg>
      {title && <h3 className="text-base font-bold text-[var(--ink-primary)]">{title}</h3>}
      <p className="mt-1 max-w-sm text-sm text-[var(--ink-secondary)]">{message}</p>
      {actionLabel && actionTo && (
        <Link
          to={actionTo}
          className="pressable mt-4 inline-flex min-h-[42px] items-center justify-center rounded-[var(--radius-md)] bg-[var(--accent)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--accent-hover)]"
        >
          {actionLabel}
        </Link>
      )}
      {actionLabel && !actionTo && onAction && (
        <Button variant="primary" size="md" onClick={onAction} className="mt-4">
          {actionLabel}
        </Button>
      )}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--status-err-border)] bg-[var(--status-err-bg)] px-4 py-3 text-sm font-medium text-[var(--status-err-fg)]"
    >
      <span className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>{message}</span>
      </span>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </Button>
      )}
    </div>
  );
}
