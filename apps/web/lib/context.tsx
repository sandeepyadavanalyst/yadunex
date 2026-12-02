"use client";

import type { MeContext } from "@yadunex/api-client";
import { createContext, useContext } from "react";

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
