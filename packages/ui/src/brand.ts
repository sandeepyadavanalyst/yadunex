/** Tenant brand colour handling with WCAG contrast protection (docs/10 §2.1). */

const DARK_SURFACE = "#111827";

function parse(hex: string): number | null {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  return m && m[1] ? parseInt(m[1], 16) : null;
}

function luminance(hex: string): number {
  const n = parse(hex);
  if (n === null) return -1;
  const channel = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}

export function contrastRatio(a: string, b: string): number {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (l1 + 0.05) / (l2 + 0.05);
}

function mix(hex: string, target: number, amount: number): string {
  const n = parse(hex) ?? 0;
  const f = (c: number) => Math.max(0, Math.min(255, Math.round(c + (target - c) * amount)));
  return "#" + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => f(c).toString(16).padStart(2, "0")).join("");
}
const darken = (hex: string, amount: number) => mix(hex, 0, amount);
const lighten = (hex: string, amount: number) => mix(hex, 255, amount);

/**
 * CSS variables for a tenant colour in both themes:
 *  - light: darkened until white text on it reaches 4.5:1;
 *  - dark: lightened until it reaches 4.5:1 against the dark surface (dark text sits on it).
 * Apply them to <html> (applyBrand): the theme variables that consume them are declared on :root.
 */
export function brandVariables(primary?: string | null): Record<string, string> {
  if (!primary || parse(primary) === null) return {};
  let light = primary.startsWith("#") ? primary : `#${primary}`;
  for (let i = 0; i < 20 && contrastRatio(light, "#ffffff") < 4.5; i++) light = darken(light, 0.08);
  let dark = primary.startsWith("#") ? primary : `#${primary}`;
  for (let i = 0; i < 20 && contrastRatio(dark, DARK_SURFACE) < 4.5; i++) dark = lighten(dark, 0.1);
  return {
    "--brand-l": light,
    "--brand-strong-l": darken(light, 0.15),
    "--brand-soft-l": lighten(light, 0.85),
    "--brand-d": dark,
    "--brand-strong-d": lighten(dark, 0.2),
    "--brand-soft-d": darken(dark, 0.75),
  };
}

const BRAND_KEYS = ["--brand-l", "--brand-strong-l", "--brand-soft-l", "--brand-d", "--brand-strong-d", "--brand-soft-d"];

/** Applies (or with no colour, clears) the tenant brand on the document. Returns a cleanup function. */
export function applyBrand(primary?: string | null): () => void {
  if (typeof document === "undefined") return () => undefined;
  const root = document.documentElement;
  const vars = brandVariables(primary);
  for (const k of BRAND_KEYS) root.style.removeProperty(k);
  for (const [k, v] of Object.entries(vars)) root.style.setProperty(k, v);
  return () => {
    for (const k of BRAND_KEYS) root.style.removeProperty(k);
  };
}
