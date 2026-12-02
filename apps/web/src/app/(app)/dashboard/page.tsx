"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { TrendChart } from "@/components/charts";
import { PageHeader, RiskBadge } from "@/components/intel";
import { Card, CardTitle, EmptyNote, ErrorNote, Spinner, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtMoney, fmtNum, fmtPct } from "@/lib/format";
import { ActionList, ExceptionsSchema, KpiSchema, TopSchema, TrendSchema } from "@/lib/schemas";

export default function DashboardPage() {
  const { can } = useAuth();
  const kpis = useQuery({
    queryKey: ["kpis"],
    queryFn: () => api("/analytics/kpis?window_days=30", KpiSchema),
  });
  const exc = useQuery({
    queryKey: ["exceptions"],
    queryFn: () => api("/analytics/exceptions", ExceptionsSchema),
  });
  const trend = useQuery({
    queryKey: ["trend"],
    queryFn: () => api("/analytics/trend?weeks=26", TrendSchema),
    enabled: can("view_sales"),
  });
  const cats = useQuery({
    queryKey: ["top", "category"],
    queryFn: () => api("/analytics/top?dimension=category&limit=6&window_days=90", TopSchema),
    enabled: can("view_sales"),
  });
  const decl = useQuery({
    queryKey: ["top", "customer", "decline"],
    queryFn: () => api("/analytics/top?dimension=customer&order=decline&limit=6&window_days=90", TopSchema),
    enabled: can("view_sales"),
  });
  const actions = useQuery({
    queryKey: ["actions", "top"],
    queryFn: () => api("/actions?limit=5", ActionList),
  });

  const k = kpis.data;
  const e = exc.data;
  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations dashboard"
        subtitle={
          k?.as_of
            ? `Last 30 days of data up to ${k.as_of} · synthetic demo data`
            : "Key metrics and exceptions"
        }
      />
      {kpis.isLoading ? <Spinner label="Loading KPIs" /> : null}
      {kpis.error ? <ErrorNote error={kpis.error} /> : null}
      {k && k.as_of === null ? (
        <EmptyNote>
          No sales data yet. An analyst/admin can upload CSV or Excel files on the Data page.
        </EmptyNote>
      ) : null}
      {k ? (
        <section aria-label="Key performance indicators" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat
            label="Revenue (30 days)"
            value={fmtMoney(k.revenue)}
            sub={`${fmtPct(k.revenue_change_pct)} vs previous 30 days`}
            tone={k.revenue_change_pct == null ? undefined : k.revenue_change_pct >= 0 ? "green" : "red"}
          />
          <Stat
            label="Orders (30 days)"
            value={fmtNum(k.orders)}
            sub={`${fmtNum(Math.round(k.units))} units`}
          />
          <Stat
            label="Active customers (30 days)"
            value={fmtNum(k.active_customers)}
            sub={`of ${fmtNum(k.customers)} total`}
          />
          <Stat label="Products (SKUs)" value={fmtNum(k.products)} />
        </section>
      ) : null}

      {e ? (
        <section aria-label="Exceptions" className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: "Stockout risks", v: e.stockout_high, href: "/inventory", perm: "view_inventory" },
            { label: "Excess stock", v: e.excess_stock, href: "/inventory?excess=1", perm: "view_inventory" },
            { label: "Customers at risk", v: e.churn_high, href: "/customers", perm: "view_customers" },
            {
              label: "Late / overdue POs",
              v: e.supplier_late_or_overdue,
              href: "/suppliers",
              perm: "view_suppliers",
            },
            { label: "Anomalies (60 days)", v: e.anomalies, href: "/anomalies", perm: "view_anomalies" },
            { label: "Open actions", v: e.open_actions, href: "/actions", perm: "view_actions" },
          ]
            .filter((x) => can(x.perm))
            .map((x) => (
              <Link
                key={x.label}
                href={x.href}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm hover:border-indigo-300"
              >
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{x.label}</p>
                <p className="mt-1 text-2xl font-semibold text-slate-900">{x.v}</p>
              </Link>
            ))}
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        {can("view_sales") ? (
          <Card className="lg:col-span-2">
            <CardTitle hint="weekly, last 26 weeks">Revenue trend vs last year</CardTitle>
            {trend.data ? <TrendChart data={trend.data} /> : <Spinner />}
          </Card>
        ) : null}
        <Card>
          <CardTitle hint="highest priority first">Top actions</CardTitle>
          {actions.data?.length ? (
            <ul className="space-y-3">
              {actions.data.map((a) => (
                <li key={a.id} className="text-sm">
                  <Link href="/actions" className="font-medium text-slate-900 hover:text-indigo-700">
                    {a.title}
                  </Link>
                  <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                    {a.confidence != null ? <RiskBadge p={a.confidence} /> : null} priority{" "}
                    {a.priority.toFixed(0)}
                  </div>
                </li>
              ))}
            </ul>
          ) : actions.isLoading ? (
            <Spinner />
          ) : (
            <EmptyNote>No open actions.</EmptyNote>
          )}
        </Card>
      </div>

      {can("view_sales") ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardTitle hint="last 90 days vs previous 90">Revenue by category</CardTitle>
            <RevenueTable rows={cats.data} />
          </Card>
          <Card>
            <CardTitle hint="largest revenue drop, 90 days">Customers driving decline</CardTitle>
            <RevenueTable rows={decl.data} linkBase={can("view_customers") ? "/customers?c=" : undefined} />
          </Card>
        </div>
      ) : null}
      {e ? (
        <p className="text-xs text-slate-500">
          Predictions computed from data up to {e.data_timestamp ?? "—"} · model versions:{" "}
          {Object.entries(e.model_versions)
            .map(([k2, v]) => `${k2} ${v}`)
            .join(" · ")}
        </p>
      ) : null}
    </div>
  );
}

function RevenueTable({
  rows,
  linkBase,
}: {
  rows?: { key: string; label: string; revenue: number; change_pct: number | null }[];
  linkBase?: string;
}) {
  if (!rows) return <Spinner />;
  if (!rows.length) return <EmptyNote>No data.</EmptyNote>;
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs text-slate-500">
          <th className="py-1 font-medium">Name</th>
          <th className="py-1 text-right font-medium">Revenue</th>
          <th className="py-1 text-right font-medium">Change</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.key} className="border-t border-slate-100">
            <td className="max-w-[16rem] truncate py-1.5">
              {linkBase ? (
                <Link
                  className="text-indigo-700 hover:underline"
                  href={`${linkBase}${encodeURIComponent(r.key)}`}
                >
                  {r.label}
                </Link>
              ) : (
                r.label
              )}
            </td>
            <td className="py-1.5 text-right">{fmtMoney(r.revenue)}</td>
            <td
              className={`py-1.5 text-right ${r.change_pct != null && r.change_pct < 0 ? "text-rose-700" : "text-emerald-700"}`}
            >
              {fmtPct(r.change_pct)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
