/** Thin typed fetch wrapper. All backend calls go through here (never hardcode URLs ad hoc). */
export const API_BASE = '/api/v1';

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown, message?: string) {
    super(message ?? (typeof detail === 'string' ? detail : `HTTP ${status}`));
    this.status = status;
    this.detail = detail;
  }
}

/**
 * Token handling (audit item 95).
 *
 * The access token lives ONLY in memory: a successful XSS cannot read it back
 * out of storage, and it disappears when the tab closes. The refresh token is
 * never exposed to JavaScript at all — the backend sets it as an httpOnly,
 * SameSite=Strict cookie scoped to /api/v1/auth, and refreshes are done with
 * `credentials: 'include'`.
 */
let accessToken: string | null = null;

export const tokenStore = {
  get: () => accessToken,
  set(access: string) { accessToken = access; },
  clear() { accessToken = null; },
};

async function parseBody(res: Response) {
  const text = await res.text();
  if (!text) return null;
  try { return JSON.parse(text); } catch { return text; }
}

// Single in-flight refresh shared by every request that hits 401 at the same
// moment. Refresh tokens rotate server-side, so parallel refreshes would revoke
// each other and log the user out.
let refreshInFlight: Promise<boolean> | null = null;

export async function refreshSession(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',   // httpOnly refresh cookie
      });
      if (!res.ok) return false;
      const body = (await res.json()) as { access_token: string };
      tokenStore.set(body.access_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null; // callers already awaiting keep their reference
    }
  })();
  return refreshInFlight;
}

export async function api<T = unknown>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  };
  const token = tokenStore.get();
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: 'include' });
  if (res.status === 401 && retry && !path.startsWith('/auth/')) {
    if (await refreshSession()) return api<T>(path, options, false);
    tokenStore.clear();
    window.dispatchEvent(new Event('raksha:unauthorized'));
  }
  const body = await parseBody(res);
  if (!res.ok) {
    const detail = body && typeof body === 'object' ? (body as { detail?: unknown }).detail ?? body : body;
    throw new ApiError(res.status, detail);
  }
  return body as T;
}

export const get = <T>(p: string) => api<T>(p);
export const post = <T>(p: string, body?: unknown) =>
  api<T>(p, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });
export const patch = <T>(p: string, body?: unknown) =>
  api<T>(p, { method: 'PATCH', body: body === undefined ? undefined : JSON.stringify(body) });
