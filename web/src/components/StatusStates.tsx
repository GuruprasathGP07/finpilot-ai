interface ErrorBannerProps {
  message: string;
  onRetry?: () => void;
}

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="rounded border border-gray-200 bg-white p-6 text-sm text-gray-600">
      {label}
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="rounded border border-dashed border-gray-300 bg-white p-6 text-sm text-gray-600">
      {message}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800"
    >
      <span>{message}</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded border border-red-400 bg-white px-3 py-1 text-xs font-medium text-red-800 hover:bg-red-100"
        >
          Retry
        </button>
      )}
    </div>
  );
}
