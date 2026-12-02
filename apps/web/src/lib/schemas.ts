/** zod schemas mirroring the FastAPI response models (contract tests: src/lib/schemas.test.ts). */
import { z } from "zod";

export const MeSchema = z.object({
  user_id: z.string(),
  email: z.string(),
  full_name: z.string(),
  role: z.enum(["owner", "ops_manager", "sales_manager", "analyst_admin"]),
  tenant_id: z.string(),
  tenant_name: z.string(),
  is_demo: z.boolean(),
  permissions: z.array(z.string()),
});
export type Me = z.infer<typeof MeSchema>;

export const KpiSchema = z.object({
  as_of: z.string().nullable(),
  window_days: z.number(),
  revenue: z.number(),
  revenue_prev: z.number(),
  revenue_change_pct: z.number().nullable(),
  orders: z.number(),
  units: z.number(),
  active_customers: z.number(),
  products: z.number(),
  customers: z.number(),
});
export type Kpis = z.infer<typeof KpiSchema>;

export const ROLE_LABEL: Record<Me["role"], string> = {
  owner: "Owner / Director",
  ops_manager: "Operations Manager",
  sales_manager: "Sales / Account Manager",
  analyst_admin: "Analyst / Admin",
};
