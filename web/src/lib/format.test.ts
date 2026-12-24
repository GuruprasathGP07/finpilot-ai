import { describe, expect, it } from "vitest";
import {
  formatDate,
  formatINR,
  isPossiblyMisread,
  validateUploadFile,
} from "./format";

describe("formatINR", () => {
  it("formats small amounts without commas", () => {
    expect(formatINR(0)).toBe("₹0.00");
    expect(formatINR(999.5)).toBe("₹999.50");
  });

  it("uses Indian 2-2-3 digit grouping", () => {
    expect(formatINR(1234.56)).toBe("₹1,234.56");
    expect(formatINR(34931.95)).toBe("₹34,931.95");
    expect(formatINR(123456.78)).toBe("₹1,23,456.78");
    expect(formatINR(12345678.9)).toBe("₹1,23,45,678.90");
  });

  it("handles negative and nullish values", () => {
    expect(formatINR(-150000)).toBe("-₹1,50,000.00");
    expect(formatINR(null)).toBe("—");
    expect(formatINR(undefined)).toBe("—");
  });
});

describe("formatDate", () => {
  it("formats ISO dates and timestamps cleanly", () => {
    expect(formatDate("2026-08-15")).toBe("15 Aug 2026");
    expect(formatDate("2026-05-04T10:20:30Z")).toBe("04 May 2026");
  });

  it("handles empty or non-ISO values safely", () => {
    expect(formatDate(null)).toBe("—");
    expect(formatDate("")).toBe("—");
    expect(formatDate("custom")).toBe("custom");
  });
});

describe("isPossiblyMisread", () => {
  it("returns false for valid 15-char GSTIN with confidence >= 0.9", () => {
    expect(isPossiblyMisread("33AABCS1429B1Z1", 0.99)).toBe(false);
    expect(isPossiblyMisread("33AABCS1429B1Z1", 0.9)).toBe(false);
  });

  it("returns true when GSTIN length != 15", () => {
    expect(isPossiblyMisread("29YJFF2698P6Z7", 0.98)).toBe(true);
    expect(isPossiblyMisread("", 1.0)).toBe(true);
    expect(isPossiblyMisread(null, 1.0)).toBe(true);
  });

  it("returns true when confidence < 0.9", () => {
    expect(isPossiblyMisread("33AABCS1429B1Z1", 0.89)).toBe(true);
    expect(isPossiblyMisread("33AABCS1429B1Z1", 0.0)).toBe(true);
  });
});

describe("validateUploadFile", () => {
  it("accepts valid PDF/PNG/JPG within 10 MB", () => {
    expect(validateUploadFile({ name: "bill.pdf", type: "application/pdf", size: 2048 })).toBeNull();
    expect(validateUploadFile({ name: "scan.png", type: "image/png", size: 4096 })).toBeNull();
    expect(validateUploadFile({ name: "photo.JPG", type: "image/jpeg", size: 4096 })).toBeNull();
  });

  it("rejects empty, oversized, and unsupported files", () => {
    expect(validateUploadFile({ name: "a.pdf", type: "application/pdf", size: 0 })).toContain("empty");
    expect(
      validateUploadFile({ name: "big.pdf", type: "application/pdf", size: 10 * 1024 * 1024 + 1 })
    ).toContain("10 MB");
    expect(validateUploadFile({ name: "notes.txt", type: "text/plain", size: 100 })).toContain(
      "Only PNG, JPG, or PDF"
    );
  });
});
