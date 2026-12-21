import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, tokenStore } from '../lib/api';
import type { RoleName, User } from '../lib/types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  otpLogin: (target: string, code: string) => Promise<User>;
  requestOtp: (target: string) => Promise<{ delivery: string; expires_in_seconds: number; dev_otp?: string }>;
  logout: () => void;
  hasRole: (...roles: RoleName[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    const onUnauthorized = () => setUser(null);
    window.addEventListener('raksha:unauthorized', onUnauthorized);
    // Session restoration: the access token is in memory only, so ask the server.
    // `api` transparently refreshes once from the httpOnly cookie on a 401.
    api<{ user: User }>('/auth/me')
      .then((res) => { if (mounted) setUser(res.user); })
      .catch(() => { tokenStore.clear(); })
      .finally(() => { if (mounted) setLoading(false); });
    return () => { mounted = false; window.removeEventListener('raksha:unauthorized', onUnauthorized); };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api<{ access_token: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    tokenStore.set(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const requestOtp = useCallback(async (target: string) => {
    return api<{ delivery: string; expires_in_seconds: number; dev_otp?: string }>('/auth/otp/request', {
      method: 'POST',
      body: JSON.stringify({ target }),
    });
  }, []);

  const otpLogin = useCallback(async (target: string, code: string) => {
    const res = await api<{ access_token: string; user: User }>('/auth/otp/verify', {
      method: 'POST',
      body: JSON.stringify({ target, code }),
    });
    tokenStore.set(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(() => {
    api('/auth/logout', { method: 'POST' }).catch(() => undefined);
    tokenStore.clear();
    setUser(null);
  }, []);

  const hasRole = useCallback((...roles: RoleName[]) => !!user?.role && roles.includes(user.role), [user]);

  const value = useMemo(() => ({ user, loading, login, logout, otpLogin, requestOtp, hasRole }),
    [user, loading, login, logout, otpLogin, requestOtp, hasRole]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}

export function homeRouteFor(role: RoleName | null | undefined): string {
  switch (role) {
    case 'DRIVER': return '/driver';
    case 'DISPATCHER':
    case 'PARAMEDIC': return '/emergency';
    case 'SYSTEM_ADMIN':
    case 'AUTHORITY': return '/authority/vehicle-pilot';
    default: return '/authority/overview';
  }
}
