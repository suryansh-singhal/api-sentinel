import { describe, expect, it } from "vitest";
import { formatDuration, formatInterval, formatMs, formatPercent, formatRelative, parseTags } from "./format";

describe("formatDuration", () => {
  it("formats seconds, minutes, hours and days", () => {
    expect(formatDuration(0)).toBe("0s");
    expect(formatDuration(45)).toBe("45s");
    expect(formatDuration(125)).toBe("2m 5s");
    expect(formatDuration(3660)).toBe("1h 1m");
    expect(formatDuration(90000)).toBe("1d 1h");
  });
  it("clamps negatives", () => expect(formatDuration(-5)).toBe("0s"));
});

describe("formatMs / formatPercent", () => {
  it("handles null", () => {
    expect(formatMs(null)).toBe("—");
    expect(formatPercent(undefined)).toBe("—");
  });
  it("formats values", () => {
    expect(formatMs(123.4)).toBe("123 ms");
    expect(formatMs(2500)).toBe("2.50 s");
    expect(formatPercent(99.5)).toBe("99.50%");
  });
});

describe("formatInterval", () => {
  it("uses the largest exact unit", () => {
    expect(formatInterval(30)).toBe("30s");
    expect(formatInterval(60)).toBe("1m");
    expect(formatInterval(7200)).toBe("2h");
    expect(formatInterval(90)).toBe("90s");
  });
});

describe("formatRelative", () => {
  const now = new Date("2026-01-01T12:00:00Z").getTime();
  it("describes elapsed time", () => {
    expect(formatRelative(null, now)).toBe("never");
    expect(formatRelative("2026-01-01T11:59:58Z", now)).toBe("just now");
    expect(formatRelative("2026-01-01T11:59:00Z", now)).toBe("1m ago");
    expect(formatRelative("2026-01-01T09:00:00Z", now)).toBe("3h ago");
    expect(formatRelative("2025-12-30T12:00:00Z", now)).toBe("2d ago");
  });
});

describe("parseTags", () => {
  it("lowercases, trims and de-duplicates", () => {
    expect(parseTags(" Prod, api ,prod,,")).toEqual(["prod", "api"]);
  });
});
