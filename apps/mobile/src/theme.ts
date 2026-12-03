/** Mirrors packages/design-tokens/tokens.css (the brand colour is replaced per tenant at runtime). */
export const colors = {
  brand: "#1d4ed8",
  onBrand: "#ffffff",
  surface: "#ffffff",
  sunken: "#f8fafc",
  border: "#e2e8f0",
  text: "#0f172a",
  muted: "#475569",
  danger: "#b91c1c",
  dangerSoft: "#fee2e2",
  infoSoft: "#e0f2fe",
  info: "#0369a1",
  success: "#15803d",
  warning: "#b45309",
};

export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24 };
export const radius = 10;

/** Accept only plain hex brand colours from the server. */
export function safeBrand(value: string | undefined): string {
  return value && /^#[0-9a-fA-F]{6}$/.test(value) ? value : colors.brand;
}
