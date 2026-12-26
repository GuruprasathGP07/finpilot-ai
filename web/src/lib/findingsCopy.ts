/** Deterministic plain-English titles, severity, and "what to do" guidance for all 13 checks (no LLM). */

export type FindingSeverity = "high" | "medium" | "low";

export interface FindingPlainCopy {
  severity: FindingSeverity;
  title: string;
  whatToDo: string;
}

export const FINDING_COPY_MAP: Record<string, FindingPlainCopy> = {
  exact_duplicate: {
    severity: "high",
    title: "Duplicate bill with same invoice number",
    whatToDo: "Check if you already paid this bill before releasing money twice.",
  },
  near_duplicate: {
    severity: "high",
    title: "Possible duplicate bill from same supplier",
    whatToDo: "Compare both bills side-by-side to confirm they are separate deliveries.",
  },
  payment_not_credited: {
    severity: "high",
    title: "Payment made but not reduced in dues",
    whatToDo: "Share your payment receipt (UTR) with the supplier and update their ledger.",
  },
  overdue_unpaid_bill: {
    severity: "high",
    title: "Bill is past its credit due date",
    whatToDo: "Pay or call the supplier to settle this overdue amount.",
  },
  wrong_gst_amount: {
    severity: "high",
    title: "GST math on this bill does not add up",
    whatToDo: "Ask the supplier for a corrected invoice before paying the extra tax.",
  },
  invalid_gstin: {
    severity: "high",
    title: "Supplier GSTIN number looks invalid",
    whatToDo: "Verify the 15-digit GSTIN on the bill or edit the extracted GSTIN if misread.",
  },
  tax_type_mixup: {
    severity: "medium",
    title: "Wrong GST type (CGST/SGST vs IGST)",
    whatToDo: "Same-state bills should use CGST+SGST; out-of-state bills should use IGST.",
  },
  bill_vs_ledger_mismatch: {
    severity: "medium",
    title: "Bill total does not match your dues entry",
    whatToDo: "Check whether a discount, return, or typing mistake caused the difference.",
  },
  amount_mismatch_against_gstr2b: {
    severity: "medium",
    title: "Bill amount differs from GSTR-2B",
    whatToDo: "Ask the supplier to amend their GSTR-1 so you do not lose input tax credit.",
  },
  bill_missing_from_gstr2b: {
    severity: "medium",
    title: "Bill not yet showing in GSTR-2B",
    whatToDo: "Follow up with the supplier to confirm they filed their GST return.",
  },
  bill_with_no_ledger_entry: {
    severity: "low",
    title: "Bill uploaded without a dues entry",
    whatToDo: "Add a matching entry in Records so your supplier dues stay accurate.",
  },
  ledger_entry_with_no_bill: {
    severity: "low",
    title: "Dues entry has no bill copy attached",
    whatToDo: "Upload a photo or PDF of the supplier's bill for your GST records.",
  },
  gstr2b_entry_with_no_bill: {
    severity: "low",
    title: "Invoice in GSTR-2B is missing from your bills",
    whatToDo: "Check if you missed uploading this bill or if the supplier billed you by mistake.",
  },
};

export function getFindingPlainCopy(errorType: string): FindingPlainCopy {
  return (
    FINDING_COPY_MAP[errorType] ?? {
      severity: "medium",
      title: errorType.replace(/_/g, " "),
      whatToDo: "Review the compared values and confirm with your supplier before paying.",
    }
  );
}

export const SEVERITY_ORDER: FindingSeverity[] = ["high", "medium", "low"];

export const SEVERITY_META: Record<
  FindingSeverity,
  { label: string; tone: "error" | "warn" | "neutral" }
> = {
  high: { label: "High priority", tone: "error" },
  medium: { label: "Medium priority", tone: "warn" },
  low: { label: "Low priority", tone: "neutral" },
};
