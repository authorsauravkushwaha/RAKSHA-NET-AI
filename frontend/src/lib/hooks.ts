import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';

/** Minimal data-fetching hook with polling. Equivalent to react-query for this app's needs. */
export function useApi<T>(path: string, intervalMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const pathRef = useRef(path);
  pathRef.current = path;

  const refresh = useCallback(async () => {
    try {
      const res = await api<T>(pathRef.current);
      setData(res);
      setError(null);
    } catch (e) {
      setError(e as Error);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setLoading(true);
    refresh();
    if (intervalMs > 0) {
      const id = window.setInterval(refresh, intervalMs);
      return () => window.clearInterval(id);
    }
  }, [refresh, intervalMs, path]);

  return { data, error, loading, refresh };
}
