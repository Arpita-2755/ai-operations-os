"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useState } from "react";
import { z } from "zod";

import { PageHeader, StatusBadge } from "@/components/intel";
import { Button, Card, CardTitle, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtNum } from "@/lib/format";

const UploadOut = z.object({
  id: z.string(),
  filename: z.string(),
  entity: z.string(),
  status: z.string(),
  rows_in: z.number().nullable(),
  rows_accepted: z.number().nullable(),
  rows_rejected: z.number().nullable(),
  dq_score: z.number().nullable(),
  report: z.record(z.string(), z.unknown()).nullable(),
  detected_columns: z.array(z.string()).nullable(),
  created_at: z.string(),
});
const Preview = UploadOut.extend({
  suggestion: z.object({
    entity: z.string(),
    mapping: z.record(z.string(), z.string()),
    confidence: z.record(z.string(), z.number()),
    missing_required: z.array(z.string()),
    unmapped_columns: z.array(z.string()),
  }),
  sample: z.array(z.record(z.string(), z.unknown())),
  fields: z.array(z.object({ name: z.string(), type: z.string(), required: z.boolean() })),
});
type PreviewT = z.infer<typeof Preview>;
const Rejected = z.array(
  z.object({ row_number: z.number(), reasons: z.array(z.string()), raw: z.record(z.string(), z.unknown()) }),
);
const ENTITIES = [
  "",
  "sales",
  "products",
  "customers",
  "suppliers",
  "inventory_snapshots",
  "purchase_orders",
];

export default function DataPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [entity, setEntity] = useState("");
  const [preview, setPreview] = useState<PreviewT | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const history = useQuery({ queryKey: ["uploads"], queryFn: () => api("/uploads", z.array(UploadOut)) });
  const send = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file as File);
      if (entity) fd.append("entity", entity);
      return api("/uploads", Preview, { method: "POST", form: fd });
    },
    onSuccess: (p) => {
      setPreview(p);
      setMapping(p.suggestion.mapping);
    },
  });
  const confirm = useMutation({
    mutationFn: () =>
      api(`/uploads/${preview?.id}/confirm`, UploadOut, {
        method: "POST",
        body: { entity: preview?.suggestion.entity, mapping },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["uploads"] }),
  });
  const result = confirm.data;
  const rejected = useQuery({
    queryKey: ["rejected", result?.id],
    queryFn: () => api(`/uploads/${result?.id}/rejected?limit=50`, Rejected),
    enabled: Boolean(result?.rows_rejected),
  });
  const rep = result?.report as Record<string, unknown> | undefined;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data hub"
        subtitle="Upload CSV or Excel exports. We detect the columns, you confirm the mapping, then rows are validated, cleaned and loaded with a data-quality report."
      />
      <Card>
        <CardTitle hint="max 10 MB · .csv .tsv .xlsx">1. Choose a file</CardTitle>
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="upfile" className="sr-only">
            File
          </label>
          <input
            id="upfile"
            type="file"
            accept=".csv,.tsv,.txt,.xlsx"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="text-sm"
          />
          <label className="text-xs text-slate-600">
            Data type{" "}
            <select
              value={entity}
              onChange={(e) => setEntity(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1 text-sm"
            >
              {ENTITIES.map((x) => (
                <option key={x} value={x}>
                  {x || "detect automatically"}
                </option>
              ))}
            </select>
          </label>
          <Button disabled={!file || send.isPending} onClick={() => send.mutate()}>
            <Upload className="h-4 w-4" /> {send.isPending ? "Reading…" : "Preview"}
          </Button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Synthetic sample files with deliberate errors:{" "}
          <a className="text-indigo-700 underline" href="/samples/messy_sales.csv" download>
            messy_sales.csv
          </a>{" "}
          ·{" "}
          <a className="text-indigo-700 underline" href="/samples/messy_sales.xlsx" download>
            messy_sales.xlsx
          </a>{" "}
          ·{" "}
          <a className="text-indigo-700 underline" href="/samples/messy_products.csv" download>
            messy_products.csv
          </a>
        </p>
        {send.error ? <ErrorNote error={send.error} /> : null}
      </Card>

      {preview ? (
        <Card>
          <CardTitle hint={`detected: ${preview.suggestion.entity} · ${fmtNum(preview.rows_in)} rows`}>
            2. Confirm the column mapping
          </CardTitle>
          <div className="grid gap-2 md:grid-cols-2">
            {preview.fields.map((f) => (
              <label key={f.name} className="flex items-center justify-between gap-2 text-sm">
                <span>
                  {f.name} {f.required ? <span className="text-rose-700">*</span> : null}
                  <span className="ml-1 text-xs text-slate-500">({f.type})</span>
                </span>
                <span className="flex items-center gap-2">
                  {preview.suggestion.confidence[f.name] !== undefined ? (
                    <span className="text-xs text-slate-500">
                      {Math.round((preview.suggestion.confidence[f.name] ?? 0) * 100)}%
                    </span>
                  ) : null}
                  <select
                    value={mapping[f.name] ?? ""}
                    onChange={(e) => {
                      const m = { ...mapping };
                      if (e.target.value) m[f.name] = e.target.value;
                      else delete m[f.name];
                      setMapping(m);
                    }}
                    className="w-48 rounded-lg border border-slate-300 px-2 py-1 text-sm"
                  >
                    <option value="">— not mapped —</option>
                    {(preview.detected_columns ?? []).map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </span>
              </label>
            ))}
          </div>
          <div className="mt-3 max-h-56 overflow-auto rounded-lg border border-slate-200">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-slate-50">
                <tr>
                  {(preview.detected_columns ?? []).map((c) => (
                    <th key={c} className="px-2 py-1 text-left font-semibold">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.sample.map((r, i) => (
                  <tr key={i} className="border-t border-slate-100">
                    {(preview.detected_columns ?? []).map((c) => (
                      <td key={c} className="px-2 py-1">
                        {String(r[c] ?? "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex items-center gap-3">
            <Button onClick={() => confirm.mutate()} disabled={confirm.isPending || Boolean(result)}>
              {confirm.isPending ? "Validating and loading…" : "3. Validate and load"}
            </Button>
            {confirm.error ? <ErrorNote error={confirm.error} /> : null}
          </div>
        </Card>
      ) : null}

      {result && rep ? (
        <Card>
          <CardTitle hint={result.filename}>Data-quality report</CardTitle>
          <div className="flex flex-wrap items-center gap-4">
            <p className="text-3xl font-semibold">{result.dq_score?.toFixed(1)}</p>
            <StatusBadge
              status={
                (result.dq_score ?? 0) >= 90 ? "good" : (result.dq_score ?? 0) >= 75 ? "warning" : "critical"
              }
            >
              DQ score / 100
            </StatusBadge>
            <span className="text-sm">
              {fmtNum(result.rows_in)} rows in · {fmtNum(result.rows_accepted)} loaded ·{" "}
              {fmtNum(result.rows_rejected)} rejected · {String(rep.duplicates_dropped)} duplicates dropped
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">{String(rep.formula)}</p>
          <div className="mt-3 grid gap-4 md:grid-cols-3 text-sm">
            <div>
              <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Components</p>
              {Object.entries((rep.components as Record<string, number>) ?? {}).map(([k, v]) => (
                <p key={k}>
                  {k}: {(v * 100).toFixed(1)}%
                </p>
              ))}
            </div>
            <div>
              <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Automatic fixes</p>
              {Object.entries((rep.coercions as Record<string, number>) ?? {}).map(([k, v]) => (
                <p key={k}>
                  {k}: {v}
                </p>
              ))}
            </div>
            <div>
              <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Rejection reasons</p>
              {Object.entries((rep.rejection_reasons as Record<string, number>) ?? {}).map(([k, v]) => (
                <p key={k}>
                  {k}: {v}
                </p>
              ))}
            </div>
          </div>
          {rejected.data?.length ? (
            <div className="mt-4 max-h-64 overflow-auto">
              <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Rejected rows (first 50)</p>
              <table className="w-full text-xs">
                <tbody>
                  {rejected.data.map((r) => (
                    <tr key={r.row_number} className="border-t border-slate-100">
                      <td className="py-1 pr-2 font-mono">row {r.row_number}</td>
                      <td className="py-1 text-rose-800">{r.reasons.join("; ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </Card>
      ) : null}

      <Card>
        <CardTitle>Upload history</CardTitle>
        {history.isLoading ? <Spinner /> : null}
        <table className="w-full text-sm">
          <tbody>
            {history.data?.map((u) => (
              <tr key={u.id} className="border-t border-slate-100">
                <td className="py-1.5">{u.filename}</td>
                <td className="py-1.5 text-xs">{u.entity}</td>
                <td className="py-1.5 text-xs">{u.status}</td>
                <td className="py-1.5 text-right text-xs">
                  {u.dq_score != null ? `DQ ${u.dq_score.toFixed(1)}` : ""}{" "}
                  {u.rows_accepted != null ? `· ${u.rows_accepted} loaded` : ""}
                </td>
                <td className="py-1.5 text-right text-xs text-slate-500">
                  {u.created_at.slice(0, 16).replace("T", " ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
