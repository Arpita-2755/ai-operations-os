"use client";

/**
 * Charts follow the dataviz method: one y-axis, thin 2px lines, recessive grid, legend for >= 2 series, crosshair
 * tooltip, and a table view for accessibility. Palette = reference slots 1 (blue) and 2 (orange), validated with
 * scripts/validate_palette.js (orange is < 3:1 on white -> legend + tooltip + table relief).
 */
import { useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export const SERIES_1 = "#257de0";
export const SERIES_2 = "#f47230";
const GRID = "#e5e7eb";
const AXIS = { fontSize: 11, fill: "#64748b" };

const compact = new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 });

function TableToggle({ children, table }: { children: React.ReactNode; table: React.ReactNode }) {
  const [show, setShow] = useState(false);
  return (
    <div>
      {show ? table : children}
      <button
        type="button"
        onClick={() => setShow((s) => !s)}
        className="mt-1 text-xs text-indigo-700 underline-offset-2 hover:underline"
      >
        {show ? "Show chart" : "Show as table"}
      </button>
    </div>
  );
}

function DataTable({ cols, rows }: { cols: string[]; rows: (string | number)[][] }) {
  return (
    <div className="max-h-64 overflow-auto">
      <table className="w-full text-xs">
        <thead className="sticky top-0 bg-white">
          <tr>
            {cols.map((c) => (
              <th key={c} className="px-2 py-1 text-left font-semibold text-slate-600">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-slate-100">
              {r.map((v, j) => (
                <td key={j} className="px-2 py-1 text-slate-800">
                  {typeof v === "number" ? v.toLocaleString("en-IN", { maximumFractionDigits: 1 }) : v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TrendChart({
  data,
}: {
  data: { week: string; revenue: number; revenue_last_year: number | null }[];
}) {
  return (
    <TableToggle
      table={
        <DataTable
          cols={["Week", "Revenue (₹)", "Same week last year (₹)"]}
          rows={data.map((d) => [d.week, d.revenue, d.revenue_last_year ?? "—"])}
        />
      }
    >
      <div
        className="h-64"
        role="img"
        aria-label="Weekly revenue this year compared with the same week last year"
      >
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="week" tick={AXIS} tickFormatter={(v: string) => v.slice(5)} minTickGap={24} />
            <YAxis tick={AXIS} tickFormatter={(v: number) => compact.format(v)} width={48} />
            <Tooltip
              formatter={(v) => `₹${Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Line
              type="monotone"
              dataKey="revenue"
              name="This year"
              stroke={SERIES_1}
              strokeWidth={2}
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="revenue_last_year"
              name="Same week last year"
              stroke={SERIES_2}
              strokeWidth={2}
              strokeDasharray="4 3"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </TableToggle>
  );
}

export interface ForecastPoint {
  week: string;
  actual?: number;
  forecast?: number;
  band?: [number, number];
}

export function ForecastChart({ data }: { data: ForecastPoint[] }) {
  return (
    <TableToggle
      table={
        <DataTable
          cols={["Week ending", "Actual units", "Forecast", "80% interval"]}
          rows={data.map((d) => [
            d.week,
            d.actual ?? "—",
            d.forecast ?? "—",
            d.band ? `${d.band[0].toFixed(0)}–${d.band[1].toFixed(0)}` : "—",
          ])}
        />
      }
    >
      <div
        className="h-72"
        role="img"
        aria-label="Weekly unit history and forecast with 80% prediction interval"
      >
        <ResponsiveContainer>
          <ComposedChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="week" tick={AXIS} tickFormatter={(v: string) => v.slice(5)} minTickGap={24} />
            <YAxis tick={AXIS} width={44} />
            <Tooltip
              formatter={(v, name) =>
                Array.isArray(v)
                  ? [`${Number(v[0]).toFixed(0)} – ${Number(v[1]).toFixed(0)}`, name]
                  : [Number(v).toFixed(1), name]
              }
            />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Area dataKey="band" name="80% interval" stroke="none" fill={SERIES_1} fillOpacity={0.15} />
            <Line
              type="monotone"
              dataKey="actual"
              name="Actual units"
              stroke="#334155"
              strokeWidth={2}
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="forecast"
              name="Forecast"
              stroke={SERIES_1}
              strokeWidth={2}
              dot={{ r: 4 }}
              strokeDasharray="5 3"
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </TableToggle>
  );
}

export function SimpleLine({
  data,
  x,
  y,
  name,
  format = (v: number) => compact.format(v),
}: {
  data: Record<string, unknown>[];
  x: string;
  y: string;
  name: string;
  format?: (v: number) => string;
}) {
  const first = String(data[0]?.[x] ?? "");
  const last = String(data[data.length - 1]?.[x] ?? "");
  // daily/weekly data within one year -> show MM-DD; longer spans -> YYYY-MM
  const short = first.slice(0, 4) === last.slice(0, 4) && data.length > 12;
  return (
    <TableToggle table={<DataTable cols={[x, name]} rows={data.map((d) => [String(d[x]), Number(d[y])])} />}>
      <div className="h-52" role="img" aria-label={name}>
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey={x}
              tick={AXIS}
              tickFormatter={(v: string) => String(v).slice(short ? 5 : 0, short ? 10 : 7)}
              minTickGap={20}
            />
            <YAxis tick={AXIS} tickFormatter={format} width={48} />
            <Tooltip formatter={(v) => [format(Number(v)), name]} />
            <Line type="monotone" dataKey={y} name={name} stroke={SERIES_1} strokeWidth={2} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </TableToggle>
  );
}
