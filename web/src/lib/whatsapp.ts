import { formatINR } from "./format";

/** Build a safe wa.me share link for sharing a supplier's due summary on WhatsApp. */
export function buildWhatsAppDueLink(params: {
  supplierName: string;
  amount: number;
  shopName: string;
  dueLabel?: string;
}): string {
  const formatted = formatINR(params.amount);
  const timing = params.dueLabel ? ` (${params.dueLabel})` : "";
  const text = `Hello ${params.supplierName}, this is ${params.shopName}. Our current balance to settle is ${formatted}${timing}. Please share your latest statement to confirm.`;
  return `https://wa.me/?text=${encodeURIComponent(text)}`;
}
