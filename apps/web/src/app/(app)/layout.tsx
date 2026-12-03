"use client";

import clsx from "clsx";
import { LogOut, Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Wordmark } from "@/components/brand";
import { ICONS } from "@/components/icons";
import { ThemeToggle } from "@/components/theme";
import { Badge, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { NAV } from "@/lib/nav";
import { ROLE_LABEL } from "@/lib/schemas";

export default function AppLayout({ children }: { children: ReactNode }) {
  const { me, loading, logout, can } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!loading && !me) router.replace("/login");
  }, [loading, me, router]);

  if (loading || !me) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Spinner label="Checking your session" />
      </div>
    );
  }

  const items = NAV.filter((n) => can(n.perm));
  const current = items.find((n) => pathname.startsWith(n.href));
  const initials = me.full_name
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-5 py-5">
        <Link href="/dashboard" aria-label="Dashboard">
          <Wordmark dark />
        </Link>
        <button
          type="button"
          className="text-slate-400 lg:hidden"
          onClick={() => setOpen(false)}
          aria-label="Close menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>
      <div className="mx-4 mb-4 rounded-xl bg-white/5 px-3 py-2.5 ring-1 ring-white/10">
        <p className="text-[11px] uppercase tracking-wider text-slate-400">Organisation</p>
        <p className="truncate text-sm font-medium text-white" title={me.tenant_name}>
          {me.tenant_name.replace(/\s*\(.*\)\s*$/, "")}
        </p>
      </div>
      <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {items.map((n) => {
          const Icon = ICONS[n.icon];
          const active = pathname.startsWith(n.href);
          return (
            <Link
              key={n.href}
              href={n.href}
              onClick={() => setOpen(false)}
              aria-current={active ? "page" : undefined}
              className={clsx(
                "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
                active
                  ? "bg-gradient-to-r from-indigo-500/90 to-indigo-500/60 font-medium text-white shadow"
                  : "text-slate-300 hover:bg-white/5 hover:text-white",
              )}
            >
              {Icon ? (
                <Icon
                  className={clsx("h-4 w-4", active ? "text-white" : "text-slate-400 group-hover:text-white")}
                />
              ) : null}
              {n.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-white/10 p-4">
        <div className="flex items-center gap-3">
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-cyan-400 text-sm font-semibold text-white">
            {initials}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">{me.full_name}</p>
            <p className="truncate text-xs text-slate-400">{ROLE_LABEL[me.role]}</p>
          </div>
          <button
            type="button"
            aria-label="Sign out"
            title="Sign out"
            onClick={async () => {
              await logout();
              router.replace("/login");
            }}
            className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-white focus:p-2"
      >
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 bg-slate-900 lg:block">{sidebar}</aside>
      {open ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-slate-900">{sidebar}</aside>
        </div>
      ) : null}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/80 px-4 py-3 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <p className="text-sm font-medium text-slate-500">{current?.label ?? "Kriyora"}</p>
          </div>
          <div className="flex items-center gap-2">
            {me.is_demo ? <Badge tone="amber">Synthetic demo data</Badge> : null}
            <Badge tone="indigo">{ROLE_LABEL[me.role]}</Badge>
            <ThemeToggle />
          </div>
        </header>
        <main id="main" className="mx-auto max-w-7xl p-4 sm:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
