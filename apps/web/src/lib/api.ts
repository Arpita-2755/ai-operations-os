/**
 * Typed API client. Every response is validated with zod, so a backend contract change fails loudly
 * instead of rendering wrong numbers. Handles token refresh (rotating refresh tokens) and retries network
 * errors / 502-504 with backoff because free-tier serverless functions can cold-start.
 */
import { z } from "zod";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:7860").replace(/\/$/, "");

const ACCESS_KEY = "aiops.access";
const REFRESH_KEY = "aiops.refresh";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const TokenSchema = z.object({
  access_token: z.string(),
  refresh_token: z.string(),
  token_type: z.string(),
  expires_in: z.number(),
});

export const tokenStore = {
  get access(): string | null {
    return typeof window === "undefined" ? null : window.localStorage.getItem(ACCESS_KEY);
  },
  get refresh(): string | null {
    return typeof window === "undefined" ? null : window.localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh: string): void {
    window.localStorage.setItem(ACCESS_KEY, access);
    window.localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear(): void {
    window.localStorage.removeItem(ACCESS_KEY);
    window.localStorage.removeItem(REFRESH_KEY);
  },
};

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function fetchWithRetry(url: string, init: RequestInit, attempts = 3): Promise<Response> {
  let lastErr: unknown;
  for (let i = 0; i < attempts; i++) {
    try {
      const res = await fetch(url, init);
      if ([502, 503, 504].includes(res.status) && i < attempts - 1) {
        await sleep(800 * 2 ** i);
        continue;
      }
      return res;
    } catch (err) {
      lastErr = err;
      if (i < attempts - 1) await sleep(800 * 2 ** i);
    }
  }
  throw new ApiError(
    0,
    `Network error contacting the API (${String(lastErr)}). It may be waking up — retry.`,
  );
}

let refreshing: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  const refresh = tokenStore.refresh;
  if (!refresh) return false;
  refreshing ??= (async () => {
    try {
      const res = await fetchWithRetry(`${API_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (!res.ok) return false;
      const t = TokenSchema.parse(await res.json());
      tokenStore.set(t.access_token, t.refresh_token);
      return true;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  form?: FormData;
  auth?: boolean;
}

export async function api<T extends z.ZodType>(
  path: string,
  schema: T,
  opts: RequestOptions = {},
): Promise<z.infer<T>> {
  const { method = "GET", body, form, auth = true } = opts;
  const doFetch = () => {
    const headers: Record<string, string> = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (auth && tokenStore.access) headers.Authorization = `Bearer ${tokenStore.access}`;
    return fetchWithRetry(`${API_URL}${path}`, {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  };
  let res = await doFetch();
  if (res.status === 401 && auth && (await tryRefresh())) res = await doFetch();
  if (res.status === 401 && auth) {
    tokenStore.clear();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      // Not a component (no router here); a full reload after session loss is intended.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = "/login";
    }
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j: unknown = await res.json();
      if (j && typeof j === "object" && "detail" in j) detail = String((j as { detail: unknown }).detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return schema.parse(undefined);
  return schema.parse(await res.json());
}
