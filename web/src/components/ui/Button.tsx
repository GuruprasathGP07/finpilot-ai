import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "approve" | "reject" | "ghost";
type ButtonSize = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  children: ReactNode;
}

const VARIANT_STYLES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--accent)] text-white border border-[var(--accent)] hover:bg-[var(--accent-hover)] shadow-xs",
  secondary:
    "bg-[var(--bg-surface)] text-[var(--ink-primary)] border border-[var(--border-strong)] hover:bg-[var(--bg-subtle)]",
  approve:
    "bg-[var(--status-ok-fg)] text-white border border-[var(--status-ok-fg)] hover:opacity-95",
  reject:
    "bg-[var(--status-err-fg)] text-white border border-[var(--status-err-fg)] hover:opacity-95",
  ghost:
    "bg-transparent text-[var(--ink-secondary)] border border-transparent hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]",
};

const SIZE_STYLES: Record<ButtonSize, string> = {
  sm: "min-h-[36px] px-3 py-1.5 text-xs",
  md: "min-h-[42px] px-4 py-2 text-sm",
  lg: "min-h-[48px] px-5 py-2.5 text-base",
};

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`pressable inline-flex items-center justify-center gap-2 rounded-[var(--radius-md)] font-semibold disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT_STYLES[variant]} ${SIZE_STYLES[size]} ${className}`}
      {...rest}
    />
  );
}
