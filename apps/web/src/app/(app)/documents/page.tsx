"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Search, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { z } from "zod";

import { PageHeader, StatusBadge } from "@/components/intel";
import { Badge, Button, Card, CardTitle, EmptyNote, ErrorNote, Spinner } from "@/components/ui";
import { API_URL, api, tokenStore } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const Doc = z.object({
  id: z.string(),
  filename: z.string(),
  doc_type: z.string(),
  size_bytes: z.number(),
  pages: z.number().nullable(),
  extraction_status: z.string(),
  extraction_method: z.string().nullable(),
  extracted: z.record(z.string(), z.unknown()).nullable(),
  created_at: z.string(),
  chunks: z.number(),
});
const SearchOut = z.object({
  mode: z.string(),
  hits: z.array(
    z.object({
      filename: z.string(),
      doc_type: z.string(),
      page: z.number().nullable(),
      content: z.string(),
      score: z.number(),
      via: z.array(z.string()),
    }),
  ),
});
const TYPES = ["", "invoice", "purchase_order", "agreement", "policy", "other"];

async function download(id: string, name: string) {
  const r = await fetch(`${API_URL}/documents/${id}/download`, {
    headers: { Authorization: `Bearer ${tokenStore.access ?? ""}` },
  });
  if (!r.ok) return;
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export default function DocumentsPage() {
  const { can } = useAuth();
  const qc = useQueryClient();
  const [type, setType] = useState("");
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const docs = useQuery({
    queryKey: ["docs", type],
    queryFn: () => api(`/documents?limit=400${type ? `&doc_type=${type}` : ""}`, z.array(Doc)),
  });
  const search = useQuery({
    queryKey: ["docsearch", submitted],
    queryFn: () => api(`/documents/search?k=5&q=${encodeURIComponent(submitted)}`, SearchOut),
    enabled: submitted.length > 1,
  });
  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file as File);
      return api("/documents", Doc, { method: "POST", form: fd });
    },
    onSuccess: () => {
      setFile(null);
      void qc.invalidateQueries({ queryKey: ["docs"] });
    },
  });
  const onSearch = (e: FormEvent) => {
    e.preventDefault();
    setSubmitted(query.trim());
  };
  return (
    <div className="space-y-6">
      <PageHeader
        title="Documents"
        subtitle="Invoices, purchase orders, supplier agreements and policies — parsed, field-extracted and searchable (hybrid vector + keyword)"
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardTitle>Search documents</CardTitle>
          <form onSubmit={onSearch} className="flex gap-2" aria-label="Search documents">
            <label htmlFor="dq" className="sr-only">
              Search query
            </label>
            <input
              id="dq"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. late delivery penalty SUP003"
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <Button type="submit">
              <Search className="h-4 w-4" /> Search
            </Button>
          </form>
          {search.isFetching ? <Spinner /> : null}
          {search.data ? (
            <ul className="mt-3 space-y-3">
              <li className="text-xs text-slate-500">Retrieval mode: {search.data.mode}</li>
              {search.data.hits.map((h, i) => (
                <li key={i} className="rounded-lg border border-slate-200 p-2 text-sm">
                  <p className="font-medium">
                    {h.filename}{" "}
                    <span className="text-xs text-slate-500">
                      p.{h.page} · via {h.via.join(" + ")}
                    </span>
                  </p>
                  <p className="line-clamp-4 whitespace-pre-wrap text-xs text-slate-700">{h.content}</p>
                </li>
              ))}
            </ul>
          ) : null}
        </Card>
        {can("manage_documents") ? (
          <Card>
            <CardTitle hint="PDF only, max 2 MB">Upload a document</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <label htmlFor="docfile" className="sr-only">
                PDF file
              </label>
              <input
                id="docfile"
                type="file"
                accept="application/pdf"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="text-sm"
              />
              <Button disabled={!file || upload.isPending} onClick={() => upload.mutate()}>
                <Upload className="h-4 w-4" /> {upload.isPending ? "Processing…" : "Upload"}
              </Button>
            </div>
            <p className="mt-2 text-xs text-slate-500">
              The file is checked (PDF signature, size), its text is extracted and chunked for search, and
              invoice / PO / agreement fields are extracted and validated.
            </p>
            {upload.error ? <ErrorNote error={upload.error} /> : null}
            {upload.data ? (
              <p className="mt-2 text-sm">
                Added {upload.data.filename} ({upload.data.doc_type}, {upload.data.chunks} chunks, extraction{" "}
                {upload.data.extraction_status}).
              </p>
            ) : null}
          </Card>
        ) : null}
      </div>
      <Card className="overflow-x-auto">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <CardTitle>{docs.data ? `${docs.data.length} documents` : "Documents"}</CardTitle>
          <label className="text-xs text-slate-600">
            Type{" "}
            <select
              value={type}
              onChange={(e) => setType(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1 text-sm"
            >
              {TYPES.map((t) => (
                <option key={t} value={t}>
                  {t || "all"}
                </option>
              ))}
            </select>
          </label>
        </div>
        {docs.isLoading ? <Spinner /> : null}
        {docs.data && !docs.data.length ? <EmptyNote>No documents.</EmptyNote> : null}
        {docs.data?.length ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                <th className="py-1 font-medium">File</th>
                <th className="py-1 font-medium">Type</th>
                <th className="py-1 font-medium">Extraction</th>
                <th className="py-1 font-medium">Key fields</th>
              </tr>
            </thead>
            <tbody>
              {docs.data.slice(0, 150).map((d) => (
                <tr key={d.id} className="border-t border-slate-100 align-top">
                  <td className="py-1.5">
                    <button
                      type="button"
                      className="flex items-center gap-1 text-indigo-700 hover:underline"
                      onClick={() => void download(d.id, d.filename)}
                    >
                      <FileText aria-hidden className="h-3.5 w-3.5" /> {d.filename}
                    </button>
                  </td>
                  <td className="py-1.5">
                    <Badge>{d.doc_type}</Badge>
                  </td>
                  <td className="py-1.5">
                    {d.extraction_status === "ok" ? (
                      <StatusBadge status="good">ok · {d.extraction_method}</StatusBadge>
                    ) : d.extraction_status === "failed" ? (
                      <StatusBadge status="critical">failed</StatusBadge>
                    ) : (
                      <span className="text-xs text-slate-500">n/a</span>
                    )}
                  </td>
                  <td className="py-1.5 font-mono text-xs text-slate-600">
                    {d.extracted
                      ? Object.entries(d.extracted)
                          .slice(0, 4)
                          .map(([k, v]) => `${k}=${String(v)}`)
                          .join(" · ")
                      : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </Card>
    </div>
  );
}
