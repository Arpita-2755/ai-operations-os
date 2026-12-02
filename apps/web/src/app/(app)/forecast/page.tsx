"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { z } from "zod";

import { ForecastChart, type ForecastPoint } from "@/components/charts";
import { FactorList, PageHeader, Provenance } from "@/components/intel";
import { Card, CardTitle, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtNum } from "@/lib/format";
import { ForecastSeriesSchema, SkuListSchema } from "@/lib/schemas";

const Metric = z.object({ MAE: z.number(), RMSE: z.number(), WAPE: z.number(), bias: z.number() });
const SummarySchema = z.object({
  skus_forecast: z.number(),
  next_week_units_total: z.number(),
  model_version: z.string().nullable(),
  data_timestamp: z.string().nullable(),
  evaluation: z
    .object({
      protocol: z.string(),
      metrics: z.record(z.string(), Metric),
      best_baseline: z.string(),
      interval: z.object({ nominal: z.number(), empirical_coverage: z.number() }).passthrough(),
      diebold_mariano: z.object({ p_value: z.number() }).passthrough(),
      lightgbm_vs_best_baseline_wape_improvement_pct: z.number(),
    })
    .nullable(),
});

const MODEL_LABEL: Record<string, string> = {
  naive: "Naive (last week)",
  seasonal_naive: "Seasonal naive (same week last year)",
  moving_avg_4: "Moving average (4 weeks)",
  ets_damped_holt: "ETS damped Holt",
  lightgbm_global: "LightGBM global (selected)",
};

export default function ForecastPage() {
  const [q, setQ] = useState("");
  const [sku, setSku] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["skus", q],
    queryFn: () => api(`/forecasts/skus?limit=40&q=${encodeURIComponent(q)}`, SkuListSchema),
  });
  const summary = useQuery({
    queryKey: ["fsummary"],
    queryFn: () => api("/forecasts/summary", SummarySchema),
  });
  const active = sku ?? list.data?.[0]?.sku ?? null;
  const series = useQuery({
    queryKey: ["fseries", active],
    queryFn: () => api(`/forecasts/${encodeURIComponent(active ?? "")}?weeks=52`, ForecastSeriesSchema),
    enabled: Boolean(active),
  });

  const chart = useMemo<ForecastPoint[]>(() => {
    if (!series.data) return [];
    const pts: ForecastPoint[] = series.data.history.map((h) => ({ week: h.week_end, actual: h.units }));
    const last = pts[pts.length - 1];
    if (last) last.forecast = last.actual; // join the forecast line to the last actual
    for (const f of series.data.forecast) {
      pts.push({
        week: f.target_date ?? "",
        forecast: f.value,
        band: [f.lower ?? f.value, f.upper ?? f.value],
      });
    }
    return pts;
  }, [series.data]);

  const s = summary.data;
  const h1 = series.data?.forecast[0];
  return (
    <div className="space-y-6">
      <PageHeader
        title="Demand forecast"
        subtitle="Weekly unit forecasts for the next 4 weeks per SKU with an 80% prediction interval"
      />
      <div className="grid gap-6 lg:grid-cols-4">
        <Card className="lg:col-span-1">
          <label htmlFor="sku-search" className="text-xs font-semibold text-slate-600">
            Find a SKU
          </label>
          <input
            id="sku-search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="SKU or name"
            className="mb-2 mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
          />
          {list.isLoading ? <Spinner /> : null}
          <ul className="max-h-[28rem] space-y-0.5 overflow-auto" aria-label="SKUs by forecast volume">
            {list.data?.map((p) => (
              <li key={p.sku}>
                <button
                  type="button"
                  onClick={() => setSku(p.sku)}
                  aria-pressed={active === p.sku}
                  className={`w-full rounded-md px-2 py-1 text-left text-sm ${active === p.sku ? "bg-indigo-50 text-indigo-800" : "hover:bg-slate-50"}`}
                >
                  <span className="font-mono text-xs">{p.sku}</span>{" "}
                  <span className="text-slate-600">{p.name}</span>
                  <span className="block text-xs text-slate-500">
                    next 4 weeks: {fmtNum(p.next_4_weeks_units)} units
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-6 lg:col-span-3">
          <Card>
            <CardTitle hint={series.data?.category ?? undefined}>
              {series.data ? `${series.data.sku} · ${series.data.name}` : "Forecast"}
            </CardTitle>
            {series.isLoading ? <Spinner /> : null}
            {series.error ? <ErrorNote error={series.error} /> : null}
            {series.data ? <ForecastChart data={chart} /> : null}
            {h1 ? (
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <div className="text-sm">
                  <p>
                    Next week: <strong>{fmtNum(h1.value)}</strong> units (80% interval {fmtNum(h1.lower)}–
                    {fmtNum(h1.upper)})
                  </p>
                  <p className="text-xs text-slate-500">
                    Interval = LightGBM quantile models (10th/90th) widened by conformal calibration on recent
                    weeks.
                  </p>
                  <Provenance model={h1.model_name} version={h1.model_version} ts={h1.data_timestamp} />
                </div>
                <FactorList factors={h1.factors} title="Drivers of next week's forecast (SHAP, units)" />
              </div>
            ) : null}
          </Card>
          <Card>
            <CardTitle hint="measured offline on the synthetic demo dataset">
              Model comparison (baselines vs ML)
            </CardTitle>
            {s?.evaluation ? (
              <>
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs text-slate-500">
                      <th className="py-1 font-medium">Model</th>
                      <th className="py-1 text-right font-medium">WAPE</th>
                      <th className="py-1 text-right font-medium">MAE</th>
                      <th className="py-1 text-right font-medium">RMSE</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(s.evaluation.metrics).map(([name, m]) => (
                      <tr key={name} className="border-t border-slate-100">
                        <td className="py-1.5">{MODEL_LABEL[name] ?? name}</td>
                        <td className="py-1.5 text-right font-mono">{m.WAPE.toFixed(3)}</td>
                        <td className="py-1.5 text-right font-mono">{m.MAE.toFixed(1)}</td>
                        <td className="py-1.5 text-right font-mono">{m.RMSE.toFixed(1)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-2 text-xs text-slate-600">
                  {s.evaluation.protocol}. LightGBM vs best baseline (
                  {MODEL_LABEL[s.evaluation.best_baseline]}): WAPE{" "}
                  {s.evaluation.lightgbm_vs_best_baseline_wape_improvement_pct}% better, Diebold–Mariano p ={" "}
                  {s.evaluation.diebold_mariano.p_value.toFixed(2)} (
                  {s.evaluation.diebold_mariano.p_value < 0.05
                    ? "significant"
                    : "not statistically significant"}{" "}
                  at the 5% level). 80% interval empirical coverage{" "}
                  {(s.evaluation.interval.empirical_coverage * 100).toFixed(1)}%.
                </p>
              </>
            ) : (
              <Spinner />
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
