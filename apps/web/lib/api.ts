"use client";

import { createClient } from "@yadunex/api-client";

export const CAMPUS_KEY = "yx.activeCampus";

export const api = createClient({
  basePath: "/bff",
  headers: (): Record<string, string> => {
    const campus = typeof window !== "undefined" ? window.localStorage.getItem(CAMPUS_KEY) : null;
    return campus ? { "X-Campus-Id": campus } : {};
  },
  onUnauthorized: () => {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname)}`);
    }
  },
});
