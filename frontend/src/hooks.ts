import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api/client";

export interface Loadable<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  updatedAt: number | null;
  reload: () => void;
}

/** GET with loading / error / last-updated state; optional polling. Keeps the old data while reloading. */
export function useApi<T>(path: string | null, pollMs = 0): Loadable<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const seq = useRef(0);

  const reload = useCallback(() => {
    if (!path) return;
    const n = ++seq.current;
    setLoading(true);
    api<T>(path)
      .then((d) => { if (n === seq.current) { setData(d); setError(null); setUpdatedAt(Date.now()); } })
      .catch((e: ApiError) => { if (n === seq.current) setError(e); })
      .finally(() => { if (n === seq.current) setLoading(false); });
  }, [path]);

  useEffect(() => {
    setData(null);
    reload();
    if (!pollMs) return;
    const id = setInterval(reload, pollMs);
    return () => clearInterval(id);
  }, [reload, pollMs]);

  return { data, error, loading, updatedAt, reload };
}

/** Re-render every `ms` so "updated N s ago" and stale markers stay current. */
export function useTick(ms = 5000) {
  const [, set] = useState(0);
  useEffect(() => {
    const id = setInterval(() => set((x) => x + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
}
