/** Pure formatting and validation helpers with unit test coverage. */

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const ALLOWED_UPLOAD_EXTENSIONS = [".png", ".jpg", ".jpeg", ".pdf"] as const;
export const ALLOWED_UPLOAD_MIMES = [
  "image/png",
  "image/jpeg",
  "application/pdf",
] as const;

/**
 * Format a numeric amount in Indian Rupee digit grouping (e.g. 1234567.8 -> "₹12,34,567.80").
 */
export function formatINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  const negative = amount < 0;
  const fixed = Math.abs(amount).toFixed(2);
  const [intPart, decPart] = fixed.split(".");

  let grouped = intPart;
  if (intPart.length > 3) {
    const lastThree = intPart.slice(-3);
    const rest = intPart.slice(0, -3);
    const restGrouped = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
    grouped = `${restGrouped},${lastThree}`;
  }
  return `${negative ? "-" : ""}₹${grouped}.${decPart}`;
}

/**
 * Format an ISO date or timestamp string (YYYY-MM-DD...) as "15 Aug 2026".
 */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value.trim());
  if (!match) return value;
  const year = match[1];
  const monthIdx = Number(match[2]) - 1;
  const day = Number(match[3]);
  if (monthIdx < 0 || monthIdx > 11 || Number.isNaN(day)) return value;
  return `${String(day).padStart(2, "0")} ${MONTHS[monthIdx]} ${year}`;
}

/**
 * Mirror the backend possibly_misread rule:
 * true when supplier GSTIN length is not 15 or GSTIN confidence < 0.9.
 */
export function isPossiblyMisread(
  supplierGstin: string | null | undefined,
  gstinConfidence: number | null | undefined
): boolean {
  const cleaned = (supplierGstin ?? "").trim();
  if (cleaned.length !== 15) {
    return true;
  }
  if (gstinConfidence !== null && gstinConfidence !== undefined && gstinConfidence < 0.9) {
    return true;
  }
  return false;
}

/**
 * Client-side pre-check for uploaded bill files (type and max 10 MB size).
 */
export function validateUploadFile(file: { name: string; type: string; size: number }): string | null {
  if (file.size <= 0) {
    return "File is empty.";
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return "File exceeds the 10 MB limit.";
  }
  const lowerName = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_UPLOAD_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  const hasAllowedMime =
    file.type === "" || (ALLOWED_UPLOAD_MIMES as readonly string[]).includes(file.type);
  if (!hasAllowedExt || !hasAllowedMime) {
    return "Only PNG, JPG, or PDF files are allowed.";
  }
  return null;
}

export function formatErrorTypeLabel(errorType: string): string {
  return errorType.replace(/_/g, " ");
}
