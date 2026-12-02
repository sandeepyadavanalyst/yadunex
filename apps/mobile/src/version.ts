/** Compares dotted numeric versions ("1.10.0" > "1.9.3"). Non-numeric suffixes are ignored. */
export function compareVersions(a: string, b: string): number {
  const pa = a.split(".").map((p) => parseInt(p, 10) || 0);
  const pb = b.split(".").map((p) => parseInt(p, 10) || 0);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pa[i] ?? 0) - (pb[i] ?? 0);
    if (d !== 0) return d < 0 ? -1 : 1;
  }
  return 0;
}

/** The server's floor (from /me/context) decides; no floor or a malformed one never blocks. */
export function needsUpdate(current: string, minimum: string | null | undefined): boolean {
  if (!minimum || !/^\d+(\.\d+)*/.test(minimum)) return false;
  return compareVersions(current, minimum) < 0;
}
