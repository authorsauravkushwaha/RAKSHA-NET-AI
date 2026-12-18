import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, tokenStore } from '../lib/api';

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('session refresh', () => {
  beforeEach(() => { localStorage.clear(); tokenStore.set('old-access', 'refresh-1'); });
  afterEach(() => { vi.restoreAllMocks(); });

  it('stores the rotated refresh token and retries once', async () => {
    const calls: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(url);
      if (url.endsWith('/auth/refresh')) {
        expect(JSON.parse(String(init?.body)).refresh_token).toBe('refresh-1');
        return jsonResponse(200, { access_token: 'new-access', refresh_token: 'refresh-2' });
      }
      const auth = (init?.headers as Record<string, string>).Authorization;
      return auth === 'Bearer new-access' ? jsonResponse(200, { ok: true }) : jsonResponse(401, { detail: 'expired' });
    }));
    const out = await api<{ ok: boolean }>('/roads');
    expect(out.ok).toBe(true);
    expect(tokenStore.get()).toBe('new-access');
    expect(tokenStore.getRefresh()).toBe('refresh-2');
    expect(calls.filter((c) => c.endsWith('/auth/refresh'))).toHaveLength(1);
  });

  it('coalesces concurrent 401s into a single refresh', async () => {
    let refreshes = 0;
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/auth/refresh')) {
        refreshes++;
        await new Promise((r) => setTimeout(r, 10));
        return jsonResponse(200, { access_token: 'new-access', refresh_token: 'refresh-2' });
      }
      const auth = (init?.headers as Record<string, string>).Authorization;
      return auth === 'Bearer new-access' ? jsonResponse(200, { n: 1 }) : jsonResponse(401, { detail: 'expired' });
    }));
    await Promise.all([api('/a'), api('/b'), api('/c')]);
    expect(refreshes).toBe(1);
  });

  it('clears tokens and emits unauthorized when refresh fails', async () => {
    const seen = vi.fn();
    window.addEventListener('raksha:unauthorized', seen);
    vi.stubGlobal('fetch', vi.fn(async (url: string) =>
      url.endsWith('/auth/refresh') ? jsonResponse(401, { detail: 'revoked' }) : jsonResponse(401, { detail: 'expired' })));
    await expect(api('/roads')).rejects.toMatchObject({ status: 401 });
    expect(tokenStore.get()).toBeNull();
    expect(seen).toHaveBeenCalled();
  });
});
