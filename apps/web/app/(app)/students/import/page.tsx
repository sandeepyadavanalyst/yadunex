"use client";

import { Banner, Button, Card, DataTable, PageHeader } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

const COLUMNS = ["first_name", "last_name", "date_of_birth", "gender", "email", "phone", "campus_code", "section",
  "admission_no", "guardian_first_name", "guardian_last_name", "guardian_email", "guardian_phone", "guardian_relationship"];

/** Minimal RFC-4180 CSV parser (quoted fields, escaped quotes, CRLF). */
function parseCsv(text: string): Record<string, string>[] {
  const rows: string[][] = [];
  let row: string[] = [], field = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(field); field = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(field); field = "";
      if (row.some((x) => x.trim())) rows.push(row);
      row = [];
    } else field += c;
  }
  row.push(field);
  if (row.some((x) => x.trim())) rows.push(row);
  const [header, ...body] = rows;
  if (!header) return [];
  const keys = header.map((h) => h.trim().toLowerCase());
  return body.map((r) => Object.fromEntries(keys.map((k, i) => [k, (r[i] ?? "").trim()])));
}

interface Result { rows: number; valid: boolean; errors: { row: number; field: string; message: string }[]; created: number }

export default function ImportStudents() {
  const [rows, setRows] = useState<Record<string, string>[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = async (mode: "preview" | "commit") => {
    setError(null);
    try {
      setResult(await api.post<Result>(`/students/imports:${mode}`, { rows }));
    } catch (e) {
      setError(errorText(e));
    }
  };
  return (
    <>
      <PageHeader title="Import students" subtitle="Upload a CSV. Nothing is saved unless every row is valid." />
      <Card>
        <p className="mb-2 text-sm text-text-muted">Columns: <code className="text-xs">{COLUMNS.join(", ")}</code></p>
        <input aria-label="CSV file" type="file" accept=".csv,text/csv" onChange={async (e) => {
          const f = e.target.files?.[0];
          setResult(null);
          setRows(f ? parseCsv(await f.text()) : []);
        }} />
        {rows.length ? <p className="mt-2 text-sm">{rows.length} rows read.</p> : null}
        <div className="mt-3 flex gap-2">
          <Button variant="secondary" disabled={!rows.length} onClick={() => void run("preview")}>Check file</Button>
          <Button disabled={!result?.valid} onClick={() => void run("commit")}>Import {rows.length} students</Button>
        </div>
      </Card>
      <div className="mt-4 flex flex-col gap-3">
        {error ? <Banner tone="danger">{error}</Banner> : null}
        {result?.created ? <Banner tone="success">Imported {result.created} students.</Banner> : null}
        {result && !result.valid ? (
          <DataTable caption="Problems" rows={result.errors} rowKey={(e) => `${e.row}-${e.field}`} empty=""
            columns={[
              { key: "row", header: "Row", render: (e) => e.row },
              { key: "field", header: "Column", render: (e) => <code className="text-xs">{e.field}</code> },
              { key: "msg", header: "Problem", render: (e) => e.message },
            ]} />
        ) : result?.valid && !result.created ? <Banner tone="success">All {result.rows} rows are valid.</Banner> : null}
      </div>
    </>
  );
}
