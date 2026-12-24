import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";

interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
}

export function TextInput({ label, id, className = "", ...rest }: TextInputProps) {
  return (
    <div className="flex flex-1 flex-col gap-1">
      {label && (
        <label htmlFor={id} className="text-xs font-medium text-[var(--ink-secondary)]">
          {label}
        </label>
      )}
      <input
        id={id}
        className={`w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 py-2 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] ${className}`}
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
    <label htmlFor={id} className="flex items-center gap-2 text-xs font-medium text-[var(--ink-secondary)]">
      <span>{label}</span>
      <select
        id={id}
        className={`rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-sm font-normal text-[var(--ink-primary)] ${className}`}
        {...rest}
      >
        {children}
      </select>
    </label>
  );
}
