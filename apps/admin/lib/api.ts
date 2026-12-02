"use client";

import { createClient } from "@yadunex/api-client";

export const api = createClient({
  basePath: "/bff",
  onUnauthorized: () => {
    const p = window.location.pathname;
    if (!p.startsWith("/login") && !p.startsWith("/mfa-setup")) window.location.assign("/login");
  },
});
