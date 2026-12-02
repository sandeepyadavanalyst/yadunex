/** Light / dark / system theme. The choice lives in localStorage (instant, pre-paint) and in the user's server
 *  preferences (follows them across devices); the server value wins when it loads. */

export type ThemeChoice = "light" | "dark" | "system";
export const THEME_KEY = "yx.theme";

export function readTheme(): ThemeChoice {
  if (typeof window === "undefined") return "system";
  const v = window.localStorage.getItem(THEME_KEY);
  return v === "light" || v === "dark" || v === "system" ? v : "system";
}

export function resolveTheme(choice: ThemeChoice): "light" | "dark" {
  if (choice !== "system") return choice;
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(choice: ThemeChoice): void {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  window.localStorage.setItem(THEME_KEY, choice);
  root.classList.add("yx-theme-switching"); // no colour transitions while every token changes at once
  root.dataset.theme = resolveTheme(choice);
  root.dataset.themeChoice = choice;
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("yx-theme-switching")));
}

/** Inline in <head> before paint so a dark-theme user never sees a white flash. Static string: no user data. */
export const THEME_BOOT_SCRIPT = `(function(){try{var c=localStorage.getItem("${THEME_KEY}")||"system";var d=c==="dark"||(c==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light";document.documentElement.dataset.themeChoice=c;}catch(e){}})();`;

/** Keeps "system" in step with the OS setting while the page is open. */
export function watchSystemTheme(): () => void {
  if (typeof window === "undefined" || !window.matchMedia) return () => undefined;
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  const onChange = () => {
    if (readTheme() === "system") applyTheme("system");
  };
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}
