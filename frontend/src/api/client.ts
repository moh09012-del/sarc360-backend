/**
 * PHEHSE 360 — API client.
 * JWT bearer auth with transparent refresh-token rotation on 401.
 */

const BASE = import.meta.env.VITE_API_BASE_URL || "";

export interface TokenBundle {
  access_token: string;
  refresh_token: string;
  user_id: string;
  tenant_id: string;
  roles: string[];
  user_type: string;
}

const LS_KEY = "phehse360.auth";

export function loadTokens(): TokenBundle | null {
  try {
    const raw = localStorage.getItem(LS_KEY);
    return raw ? (JSON.parse(raw) as TokenBundle) : null;
  } catch {
    return null;
  }
}

export function saveTokens(t: TokenBundle | null) {
  if (t) localStorage.setItem(LS_KEY, JSON.stringify(t));
  else localStorage.removeItem(LS_KEY);
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }
}

let refreshing: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  const tokens = loadTokens();
  if (!tokens?.refresh_token) return false;
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${BASE}/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: tokens.refresh_token }),
        });
        if (!res.ok) return false;
        const data = await res.json();
        saveTokens({ ...tokens, ...data });
        return true;
      } catch {
        return false;
      } finally {
        refreshing = null;
      }
    })();
  }
  return refreshing;
}

export async function api<T = unknown>(
  path: string,
  options: RequestInit & { json?: unknown; raw?: boolean } = {},
): Promise<T> {
  const { json, raw, ...init } = options;
  const doFetch = async (): Promise<Response> => {
    const tokens = loadTokens();
    const headers: Record<string, string> = {
      ...(init.headers as Record<string, string>),
    };
    if (tokens?.access_token) headers.Authorization = `Bearer ${tokens.access_token}`;
    if (json !== undefined) headers["Content-Type"] = "application/json";
    return fetch(`${BASE}${path}`, {
      ...init,
      headers,
      body: json !== undefined ? JSON.stringify(json) : init.body,
    });
  };

  let res = await doFetch();
  if (res.status === 401 && !path.startsWith("/auth/")) {
    if (await tryRefresh()) {
      res = await doFetch();
    } else {
      saveTokens(null);
      window.dispatchEvent(new Event("phehse360:logout"));
    }
  }
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? body;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  if (raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export function qs(params: Record<string, unknown>): string {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : "";
}
