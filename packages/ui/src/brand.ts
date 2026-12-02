/** Tenant brand colour handling with WCAG contrast protection (docs/10 §2.1). */

function luminance(hex: string): number {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m || !m[1]) return -1;
  const n = parseInt(m[1], 16);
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

function darken(hex: string, amount: number): string {
  const n = parseInt(hex.replace("#", ""), 16);
  const f = (c: number) => Math.max(0, Math.round(c * (1 - amount)));
  return "#" + [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => f(c).toString(16).padStart(2, "0")).join("");
}

/** Returns CSS variables for a tenant colour, darkened until white text reaches 4.5:1. */
export function brandVariables(primary?: string | null): Record<string, string> {
  if (!primary || luminance(primary) < 0) return {};
  let color = primary.startsWith("#") ? primary : `#${primary}`;
  for (let i = 0; i < 20 && contrastRatio(color, "#ffffff") < 4.5; i++) color = darken(color, 0.08);
  return { "--color-brand": color, "--color-brand-strong": darken(color, 0.15), "--color-on-brand": "#ffffff" };
}
