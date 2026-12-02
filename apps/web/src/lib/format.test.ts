import { describe, expect, it } from "vitest";

import { fmtMoney, fmtPct, fmtProb } from "./format";
import { KpiSchema, MeSchema } from "./schemas";

describe("formatters", () => {
  it("formats percentages with sign", () => {
    expect(fmtPct(12.345)).toBe("+12.3%");
    expect(fmtPct(-3)).toBe("-3.0%");
    expect(fmtPct(null)).toBe("—");
  });
  it("formats probabilities and money", () => {
    expect(fmtProb(0.842)).toBe("84%");
    expect(fmtMoney(1840000)).toContain("18,40,000");
  });
});

describe("API contract schemas", () => {
  it("rejects an unknown role", () => {
    const base = {
      user_id: "u",
      email: "e",
      full_name: "n",
      tenant_id: "t",
      tenant_name: "x",
      is_demo: true,
      permissions: [],
    };
    expect(MeSchema.safeParse({ ...base, role: "owner" }).success).toBe(true);
    expect(MeSchema.safeParse({ ...base, role: "superadmin" }).success).toBe(false);
  });
  it("accepts an empty-tenant KPI payload", () => {
    const empty = {
      as_of: null,
      window_days: 30,
      revenue: 0,
      revenue_prev: 0,
      revenue_change_pct: null,
      orders: 0,
      units: 0,
      active_customers: 0,
      products: 0,
      customers: 0,
    };
    expect(KpiSchema.parse(empty).as_of).toBeNull();
  });
});
