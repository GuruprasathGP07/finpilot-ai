import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";

interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
}

export function TextInput({ label, id, className = "", ...rest }: TextInputProps) {
  return (
    <div className="flex flex-1 flex-col gap-1.5">
      {label && (
        <label htmlFor={id} className="text-xs font-semibold text-[var(--ink-secondary)]">
          {label}
        </label>
      )}
      <input
        id={id}
        className={`min-h-[42px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] transition-colors focus:border-[var(--accent)] ${className}`}
        {...rest}
      />
    </div>
  );
}

interface SelectInputProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  children: ReactNode;
}

export function SelectInput({ label, id, className = "", children, ...rest }: SelectInputProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-xs font-semibold text-[var(--ink-secondary)]">
        {label}
      </label>
      <select
        id={id}
        className={`min-h-[42px] rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-sm font-normal text-[var(--ink-primary)] transition-colors focus:border-[var(--accent)] ${className}`}
        {...rest}
      >
        {children}
      </select>
    </div>
  );
}
