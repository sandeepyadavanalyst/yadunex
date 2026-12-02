"use client";

import { ApiError } from "@yadunex/api-client";
import { type DependencyList, useCallback, useEffect, useRef, useState } from "react";

export function useLoad<T>(fn: () => Promise<T>, deps: DependencyList) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(fn, deps);
  // Only the latest request may update state: an older, slower response must never overwrite a newer one
  // (e.g. switching sections quickly would otherwise show the previous section's data).
  const latest = useRef(0);
  const reload = useCallback(async () => {
    const id = ++latest.current;
    setLoading(true);
    try {
      const result = await load();
      if (id !== latest.current) return;
      setData(result);
      setError(null);
    } catch (e) {
      if (id !== latest.current) return;
      setError(e instanceof ApiError ? e : null);
      if (!(e instanceof ApiError)) throw e;
    } finally {
      if (id === latest.current) setLoading(false);
    }
  }, [load]);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { data, error, loading, reload };
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const fields = Object.values(e.fieldErrors());
    return fields.length ? fields.join(" ") : e.message;
  }
  return "Something went wrong. Please try again.";
}
