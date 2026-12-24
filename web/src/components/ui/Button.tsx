import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "approve" | "reject";
type ButtonSize = "sm" | "md";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  children: ReactNode;
}

const VARIANT_STYLES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--accent)] text-white border border-[var(--accent)] hover:bg-[var(--accent-hover)]",
  secondary:
    "bg-[var(--bg-surface)] text-[var(--ink-primary)] border border-[var(--border-strong)] hover:bg-[var(--bg-subtle)]",
  approve:
    "bg-[var(--status-ok-fg)] text-white border border-[var(--status-ok-fg)] hover:opacity-90",
  reject:
    "bg-[var(--status-err-fg)] text-white border border-[var(--status-err-fg)] hover:opacity-90",
};

const SIZE_STYLES: Record<ButtonSize, string> = {
  sm: "px-3 py-1.5 text-xs",
  md: "px-4 py-2 text-sm",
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
      className={`inline-flex items-center justify-center gap-1.5 rounded-[var(--radius-md)] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT_STYLES[variant]} ${SIZE_STYLES[size]} ${className}`}
      {...rest}
    />
  );
}
