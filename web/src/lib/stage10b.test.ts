import { describe, expect, it } from "vitest";
import { getInitials } from "../components/ui/SupplierAvatar";
import { FINDING_COPY_MAP, getFindingPlainCopy } from "./findingsCopy";
import { buildWhatsAppDueLink } from "./whatsapp";

describe("Stage 10b-v2 helpers", () => {
  it("provides plain-English title and what-to-do guidance for all 13 validator error types", () => {
    const keys = Object.keys(FINDING_COPY_MAP);
    expect(keys.length).toBe(13);
    for (const k of keys) {
      const copy = getFindingPlainCopy(k);
      expect(copy.title.length).toBeGreaterThan(5);
      expect(copy.whatToDo.length).toBeGreaterThan(10);
      expect(["high", "medium", "low"]).toContain(copy.severity);
    }
    expect(getFindingPlainCopy("unknown_future_rule").severity).toBe("medium");
  });

  it("builds a valid wa.me share link with supplier name, shop name, and formatted INR", () => {
    const url = buildWhatsAppDueLink({
      supplierName: "Bharat Dairy & Foods",
      amount: 121329.4,
      shopName: "Shree Ganesh Kirana",
      dueLabel: "Due in 3d",
    });
    expect(url.startsWith("https://wa.me/?text=")).toBe(true);
    const decoded = decodeURIComponent(url.split("text=")[1]);
    expect(decoded).toContain("Bharat Dairy & Foods");
    expect(decoded).toContain("Shree Ganesh Kirana");
    expect(decoded).toContain("1,21,329.40");
    expect(decoded).toContain("Due in 3d");
  });

  it("extracts clean 2-letter supplier initials", () => {
    expect(getInitials("Bharat Dairy & Foods")).toBe("BD");
    expect(getInitials("Kaveri")).toBe("KA");
    expect(getInitials("")).toBe("?");
  });
});
