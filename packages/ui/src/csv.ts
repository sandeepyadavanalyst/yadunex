/** Spreadsheet-safe CSV: quotes every cell and neutralises formula prefixes (CSV/formula injection, OWASP). */
export interface CsvColumn<T> {
  header: string;
  csv?: (row: T) => string | number | null | undefined;
}

export function csvCell(v: unknown): string {
  let s = v === null || v === undefined ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return `"${s.replace(/"/g, '""')}"`;
}

export function toCsv<T>(rows: T[], columns: CsvColumn<T>[]): string {
  const cols = columns.filter((c) => c.csv);
  const lines = [cols.map((c) => csvCell(c.header)).join(",")];
  for (const r of rows) lines.push(cols.map((c) => csvCell(c.csv!(r))).join(","));
  return lines.join("\r\n");
}
