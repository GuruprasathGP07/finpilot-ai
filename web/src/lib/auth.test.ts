import { describe, expect, it, vi } from "vitest";
import {
  buildAuthHeaders,
  clearAccessToken,
  getAccessToken,
  notifySessionExpired,
  setAccessToken,
  setSessionExpiredListener,
} from "./authToken";
import { getGreetingForHour, getGreetingInTimezone } from "./greeting";

describe("greeting by hour", () => {
  it("returns morning, afternoon, and evening across 24 hours", () => {
    expect(getGreetingForHour(0)).toBe("Good morning");
    expect(getGreetingForHour(9)).toBe("Good morning");
    expect(getGreetingForHour(11)).toBe("Good morning");
    expect(getGreetingForHour(12)).toBe("Good afternoon");
    expect(getGreetingForHour(16)).toBe("Good afternoon");
    expect(getGreetingForHour(17)).toBe("Good evening");
    expect(getGreetingForHour(23)).toBe("Good evening");
  });

  it("computes greeting in Asia/Kolkata timezone", () => {
    // 04:00 UTC == 09:30 IST -> Good morning
    expect(getGreetingInTimezone("2026-08-15T04:00:00Z", "Asia/Kolkata")).toBe("Good morning");
    // 08:30 UTC == 14:00 IST -> Good afternoon
    expect(getGreetingInTimezone("2026-08-15T08:30:00Z", "Asia/Kolkata")).toBe("Good afternoon");
    // 14:00 UTC == 19:30 IST -> Good evening
    expect(getGreetingInTimezone("2026-08-15T14:00:00Z", "Asia/Kolkata")).toBe("Good evening");
  });
});

describe("in-memory token helper", () => {
  it("stores, reads, formats header, and clears token in memory only", () => {
    clearAccessToken();
    expect(getAccessToken()).toBeNull();
    expect(buildAuthHeaders()).toEqual({});

    setAccessToken("abc.def.ghi");
    expect(getAccessToken()).toBe("abc.def.ghi");
    expect(buildAuthHeaders()).toEqual({ Authorization: "Bearer abc.def.ghi" });

    const listener = vi.fn();
    setSessionExpiredListener(listener);
    notifySessionExpired();
    expect(getAccessToken()).toBeNull();
    expect(listener).toHaveBeenCalledTimes(1);
    setSessionExpiredListener(null);
  });
});
