"use client";

import clsx from "clsx";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { Badge, Button, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { NAV } from "@/lib/nav";
import { ROLE_LABEL } from "@/lib/schemas";

export default function AppLayout({ children }: { children: ReactNode }) {
  const { me, loading, logout, can } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && !me) router.replace("/login");
  }, [loading, me, router]);

  if (loading || !me) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Checking your session" />
      </div>
    );
  }

  const items = NAV.filter((n) => can(n.perm));
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-white focus:p-2"
      >
        Skip to content
      </a>
      <aside className="border-b border-slate-200 bg-white md:w-60 md:border-b-0 md:border-r">
        <div className="p-4">
          <p className="text-lg font-bold text-indigo-700">AI Operations OS</p>
          <p className="truncate text-xs text-slate-500" title={me.tenant_name}>
            {me.tenant_name}
          </p>
        </div>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col md:pb-4">
          {items.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              aria-current={pathname.startsWith(n.href) ? "page" : undefined}
              className={clsx(
                "whitespace-nowrap rounded-lg px-3 py-2 text-sm",
                pathname.startsWith(n.href)
                  ? "bg-indigo-50 font-semibold text-indigo-700"
                  : "text-slate-700 hover:bg-slate-100",
              )}
            >
              {n.label}
            </Link>
          ))}
        </nav>
      </aside>
      <div className="flex-1">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-6 py-3">
          <div className="flex items-center gap-2">
            {me.is_demo ? <Badge tone="amber">Synthetic demo data</Badge> : null}
            <Badge tone="indigo">{ROLE_LABEL[me.role]}</Badge>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-sm text-slate-600">{me.full_name}</span>
            <Button
              variant="secondary"
              onClick={async () => {
                await logout();
                router.replace("/login");
              }}
            >
              Sign out
            </Button>
          </div>
        </header>
        <main id="main" className="mx-auto max-w-7xl p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
