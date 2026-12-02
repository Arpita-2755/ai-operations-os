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

const Factor = z
  .object({
    feature: z.string(),
    value: z.unknown().optional(),
    contribution: z.number().optional(),
    effect: z.string().optional(),
  })
  .passthrough();
export type FactorT = z.infer<typeof Factor>;

export const PredictionSchema = z.object({
  kind: z.string(),
  entity_type: z.string(),
  entity_id: z.string(),
  target_date: z.string().nullable(),
  value: z.number(),
  lower: z.number().nullable(),
  upper: z.number().nullable(),
  confidence: z.number().nullable(),
  label: z.string().nullable(),
  factors: z.array(Factor).nullable(),
  supporting: z.record(z.string(), z.unknown()).nullable(),
  model_name: z.string(),
  model_version: z.string(),
  data_timestamp: z.string(),
});
export type Prediction = z.infer<typeof PredictionSchema>;
export const PredictionList = z.array(PredictionSchema);

export const ExceptionsSchema = z.object({
  stockout_high: z.number(),
  excess_stock: z.number(),
  churn_high: z.number(),
  supplier_late_or_overdue: z.number(),
  anomalies: z.number(),
  open_actions: z.number(),
  data_timestamp: z.string().nullable(),
  model_versions: z.record(z.string(), z.string()),
});

export const TrendSchema = z.array(
  z.object({
    week: z.string(),
    revenue: z.number(),
    units: z.number(),
    orders: z.number(),
    revenue_last_year: z.number().nullable(),
  }),
);

export const TopSchema = z.array(
  z.object({
    key: z.string(),
    label: z.string(),
    revenue: z.number(),
    revenue_prev: z.number(),
    change_pct: z.number().nullable(),
    units: z.number(),
  }),
);

export const ActionSchema = z.object({
  id: z.string(),
  kind: z.string(),
  entity_type: z.string(),
  entity_id: z.string(),
  entity_label: z.string(),
  title: z.string(),
  why: z.string(),
  factors: z.array(Factor).nullable(),
  expected_impact: z.string().nullable(),
  impact_value: z.number().nullable(),
  recommendation: z.string(),
  priority: z.number(),
  confidence: z.number().nullable(),
  consequential: z.boolean(),
  status: z.string(),
  snoozed_until: z.string().nullable(),
  decided_by: z.string().nullable(),
  decided_at: z.string().nullable(),
  decision_note: z.string().nullable(),
  model_version: z.string().nullable(),
  data_timestamp: z.string().nullable(),
  created_at: z.string(),
  can_decide: z.boolean(),
});
export type Action = z.infer<typeof ActionSchema>;
export const ActionList = z.array(ActionSchema);

export const ForecastSeriesSchema = z.object({
  sku: z.string(),
  name: z.string(),
  category: z.string().nullable(),
  history: z.array(z.object({ week_end: z.string(), units: z.number(), revenue: z.number() })),
  forecast: PredictionList,
});

export const SkuListSchema = z.array(
  z.object({
    sku: z.string(),
    name: z.string(),
    category: z.string().nullable(),
    next_4_weeks_units: z.number(),
    model_version: z.string().nullable(),
  }),
);

export const AnyRecord = z.record(z.string(), z.unknown());
export const AnyList = z.array(AnyRecord);
