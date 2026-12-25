/** Pure helper for deriving the new-shop onboarding checklist state from OverviewOut. */

import type { OverviewOut } from "../api/types";

export interface OnboardingStep {
  id: "supplier" | "bill" | "ledger" | "check";
  title: string;
  description: string;
  done: boolean;
  to: string;
  ctaLabel: string;
}

export function shouldShowOnboarding(overview: OverviewOut): boolean {
  return overview.bills_count === 0 && overview.ledger_entries_count === 0;
}

export function buildOnboardingSteps(overview: OverviewOut): OnboardingStep[] {
  return [
    {
      id: "supplier",
      title: "Add a supplier",
      description: "Enter your supplier's name, GSTIN, state code, and credit days (7 or 15).",
      done: overview.suppliers_count > 0,
      to: "/records",
      ctaLabel: "Add supplier",
    },
    {
      id: "bill",
      title: "Upload a bill",
      description: "Upload a supplier bill (PNG, JPG, or PDF) to extract and review its fields.",
      done: overview.bills_count > 0,
      to: "/bills",
      ctaLabel: "Upload bill",
    },
    {
      id: "ledger",
      title: "Add ledger entries",
      description: "Add ledger entries and payments manually or import them from a CSV template.",
      done: overview.ledger_entries_count > 0,
      to: "/records?tab=ledger",
      ctaLabel: "Add ledger entries",
    },
    {
      id: "check",
      title: "Run the check",
      description: "Run all 13 GST and supplier-credit checks and review any findings.",
      done: overview.findings_total_count > 0,
      to: "/issues",
      ctaLabel: "Open Needs checking",
    },
  ];
}
