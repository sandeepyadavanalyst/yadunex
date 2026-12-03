"use client";

import type { ThemePreference } from "@yadunex/api-client";
import { applyTheme } from "@yadunex/ui/theme";

import { api } from "./api";

/** Applies at once and saves to the account so the choice follows the user to other devices. */
export function chooseTheme(theme: ThemePreference) {
  applyTheme(theme);
  void api.patch("/me/profile", { preferences: { theme } }).catch(() => undefined);
}
