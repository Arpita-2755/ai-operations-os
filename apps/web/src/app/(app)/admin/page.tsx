"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { z } from "zod";

import { PageHeader } from "@/components/intel";
import { Button, Card, CardTitle, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ROLE_LABEL } from "@/lib/schemas";

const User = z.object({
  id: z.string(),
  email: z.string(),
  full_name: z.string(),
  role: z.string(),
  is_active: z.boolean(),
  last_login_at: z.string().nullable(),
});
const Audit = z.object({
  id: z.number(),
  created_at: z.string(),
  user_email: z.string().nullable(),
  action: z.string(),
  entity_type: z.string().nullable(),
  entity_id: z.string().nullable(),
  details: z.record(z.string(), z.unknown()).nullable(),
  request_id: z.string().nullable(),
});

export default function AdminPage() {
  const { can } = useAuth();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Administration"
        subtitle="Users and roles of this organisation, and the append-only audit log"
      />
      {can("manage_users") ? <Users /> : null}
      {can("view_audit") ? <AuditLog /> : null}
    </div>
  );
}

function Users() {
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api("/users", z.array(User)) });
  const [form, setForm] = useState({ email: "", full_name: "", role: "sales_manager", password: "" });
  const create = useMutation({
    mutationFn: () => api("/users", User, { method: "POST", body: form }),
    onSuccess: () => {
      setForm({ email: "", full_name: "", role: "sales_manager", password: "" });
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate();
  };
  return (
    <Card>
      <CardTitle>Users</CardTitle>
      {users.isLoading ? <Spinner /> : null}
      <table className="mb-4 w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-500">
            <th className="py-1 font-medium">Name</th>
            <th className="py-1 font-medium">Email</th>
            <th className="py-1 font-medium">Role</th>
            <th className="py-1 font-medium">Last login</th>
          </tr>
        </thead>
        <tbody>
          {users.data?.map((u) => (
            <tr key={u.id} className="border-t border-slate-100">
              <td className="py-1.5">{u.full_name}</td>
              <td className="py-1.5">{u.email}</td>
              <td className="py-1.5">{ROLE_LABEL[u.role as keyof typeof ROLE_LABEL] ?? u.role}</td>
              <td className="py-1.5 text-xs text-slate-500">
                {u.last_login_at?.slice(0, 16).replace("T", " ") ?? "never"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <form onSubmit={submit} className="grid gap-2 md:grid-cols-5" aria-label="Add user">
        {(
          [
            ["full_name", "Full name", "text"],
            ["email", "Email", "email"],
            ["password", "Temporary password (10+ chars)", "password"],
          ] as const
        ).map(([k, label, type]) => (
          <label key={k} className="text-xs text-slate-600">
            {label}
            <input
              required
              type={type}
              minLength={k === "password" ? 10 : 2}
              value={form[k]}
              onChange={(e) => setForm({ ...form, [k]: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            />
          </label>
        ))}
        <label className="text-xs text-slate-600">
          Role
          <select
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
          >
            {Object.entries(ROLE_LABEL).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-end">
          <Button type="submit" disabled={create.isPending} className="w-full">
            Add user
          </Button>
        </div>
      </form>
      {create.error ? <ErrorNote error={create.error} /> : null}
    </Card>
  );
}

function AuditLog() {
  const [filter, setFilter] = useState("");
  const q = useQuery({
    queryKey: ["audit", filter],
    queryFn: () => api(`/audit?limit=100${filter ? `&action=${filter}` : ""}`, z.array(Audit)),
  });
  return (
    <Card>
      <CardTitle hint="append-only; updates and deletes are blocked in the database">Audit log</CardTitle>
      <div className="mb-2 flex gap-2" role="group" aria-label="Filter audit events">
        {["", "action.", "auth.", "user.", "upload."].map((f) => (
          <Button
            key={f || "all"}
            variant={filter === f ? "primary" : "secondary"}
            onClick={() => setFilter(f)}
            aria-pressed={filter === f}
          >
            {f ? f.replace(".", "") : "all"}
          </Button>
        ))}
      </div>
      {q.isLoading ? <Spinner /> : null}
      <div className="max-h-[32rem] overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-white">
            <tr className="text-left text-xs text-slate-500">
              <th className="py-1 font-medium">Time (UTC)</th>
              <th className="py-1 font-medium">User</th>
              <th className="py-1 font-medium">Event</th>
              <th className="py-1 font-medium">Details</th>
            </tr>
          </thead>
          <tbody>
            {q.data?.map((a) => (
              <tr key={a.id} className="border-t border-slate-100 align-top">
                <td className="py-1.5 font-mono text-xs">{a.created_at.slice(0, 19).replace("T", " ")}</td>
                <td className="py-1.5 text-xs">{a.user_email ?? "—"}</td>
                <td className="py-1.5 text-xs">{a.action}</td>
                <td className="max-w-md py-1.5 text-xs text-slate-600">
                  {a.details
                    ? Object.entries(a.details)
                        .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
                        .join(" · ")
                    : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
