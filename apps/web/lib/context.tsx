"use client";

import type { MeContext } from "@yadunex/api-client";
import { createContext, useContext, useEffect } from "react";

export interface AppState {
  me: MeContext;
  campusId: string | null;
  setCampus: (id: string | null) => void;
  can: (permission: string) => boolean;
  reload: () => Promise<void>;
}

export const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside the app shell");
  return ctx;
}

/** Lets a detail page name its last breadcrumb (e.g. the student's name instead of "Details"). */
export const CrumbContext = createContext<(label: string | null) => void>(() => undefined);

export function usePageCrumb(label: string | null | undefined) {
  const set = useContext(CrumbContext);
  useEffect(() => {
    set(label ?? null);
    return () => set(null);
  }, [label, set]);
}
