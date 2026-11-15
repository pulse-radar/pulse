import { describe, expect, it } from "vitest";

import { formatDueDate } from "./TaskCard";

describe("formatDueDate", () => {
  it("omits the stored anchor time for date-only deadlines", () => {
    const out = formatDueDate("2026-11-20T15:00:00Z", false);
    expect(out).not.toMatch(/\d{2}:\d{2}/);
    expect(out).toMatch(/20/);
  });

  it("shows the time when the deadline has one", () => {
    expect(formatDueDate("2026-11-16T17:00:00Z", true)).toMatch(/\d{2}:\d{2}/);
  });
});
