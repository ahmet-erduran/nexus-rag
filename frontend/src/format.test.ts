import { expect, test } from "vitest";

import { fillDays, formatCost, formatCount } from "./format";

test("an unknown cost is not shown as free", () => {
  expect(formatCost(null)).toBe("unknown");
  expect(formatCost(0)).toBe("$0");
  expect(formatCost(0.00012)).toBe("$0.00012");
});

test("counts agree with their noun", () => {
  expect(formatCount(1, "passage")).toBe("1 passage");
  expect(formatCount(1200, "passage")).toBe("1,200 passages");
});

test("days without questions appear as zero", () => {
  const days = fillDays(3, [{ day: "2026-03-01", questions: 4 }], new Date("2026-03-02T23:00:00Z"));
  expect(days).toEqual([
    { day: "2026-02-28", value: 0 },
    { day: "2026-03-01", value: 4 },
    { day: "2026-03-02", value: 0 },
  ]);
});
