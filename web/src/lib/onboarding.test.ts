import { describe, expect, it } from "vitest";
import type { OverviewOut } from "../api/types";
import { buildOnboardingSteps, shouldShowOnboarding } from "./onboarding";

function makeOverview(overrides: Partial<OverviewOut> = {}): OverviewOut {
  return {
    outstanding: 0,
    due_this_week_amount: 0,
    due_this_week_suppliers: 0,
    overdue_amount: 0,
    overdue_count: 0,
    open_findings_count: 0,
    findings_awaiting_decision: 0,
    as_of_date: "2026-08-15",
    suppliers_count: 0,
    bills_count: 0,
    ledger_entries_count: 0,
    findings_total_count: 0,
    is_demo_shop: false,
    ...overrides,
  };
}

describe("onboarding checklist helpers", () => {
  it("shows onboarding when a shop has zero bills and zero ledger entries", () => {
    expect(shouldShowOnboarding(makeOverview())).toBe(true);
    expect(shouldShowOnboarding(makeOverview({ suppliers_count: 2 }))).toBe(true);
  });

  it("hides onboarding once a bill or ledger entry exists", () => {
    expect(shouldShowOnboarding(makeOverview({ bills_count: 1 }))).toBe(false);
    expect(shouldShowOnboarding(makeOverview({ ledger_entries_count: 1 }))).toBe(false);
  });

  it("tracks completion state for each of the four onboarding steps", () => {
    const steps = buildOnboardingSteps(
      makeOverview({ suppliers_count: 1, bills_count: 0, ledger_entries_count: 0, findings_total_count: 0 })
    );
    expect(steps.map((s) => s.title)).toEqual([
      "Add a supplier",
      "Upload a bill",
      "Add ledger entries",
      "Run the check",
    ]);
    expect(steps[0].done).toBe(true);
    expect(steps[1].done).toBe(false);
    expect(steps[2].done).toBe(false);
    expect(steps[3].done).toBe(false);
  });
});
