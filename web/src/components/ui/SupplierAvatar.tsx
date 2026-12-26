/** Deterministic initials avatar for suppliers with WCAG AA contrast pairs. */

const AVATAR_PALETTES = [
  "bg-[#E8EBFA] text-[#2F3E9E]",
  "bg-[#DCFCE7] text-[#15803D]",
  "bg-[#FEF3C7] text-[#B45309]",
  "bg-[#FEE2E2] text-[#B91C1C]",
  "bg-[#E0F2FE] text-[#0369A1]",
  "bg-[#F3E8FF] text-[#6B21A8]",
];

export function getInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

function hashName(name: string): number {
  let hash = 0;
  for (let i = 0; i < name.length; i += 1) {
    hash = (hash * 31 + name.charCodeAt(i)) | 0;
  }
  return Math.abs(hash);
}

interface SupplierAvatarProps {
  name: string;
  size?: "sm" | "md" | "lg";
}

const SIZE_CLASSES = {
  sm: "h-9 w-9 text-xs",
  md: "h-11 w-11 text-sm",
  lg: "h-12 w-12 text-base",
};

export function SupplierAvatar({ name, size = "md" }: SupplierAvatarProps) {
  const palette = AVATAR_PALETTES[hashName(name) % AVATAR_PALETTES.length];
  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center rounded-full font-bold tracking-tight ${palette} ${SIZE_CLASSES[size]}`}
    >
      {getInitials(name)}
    </span>
  );
}
