"use client";

import type { AuditEntry, Page } from "@yadunex/api-client";
import { Banner, Button, DataTable, Input, PageHeader } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

function renderChanges(changes: AuditEntry["changes"]) {
  const entries = Object.entries(changes);
  if (!entries.length) return <span className="text-text-muted">—</span>;
  return (
    <ul className="text-xs">
      {entries.map(([k, v]) => (
        <li key={k}>
          <span className="font-mono">{k}</span>:{" "}
          {Array.isArray(v) && v.length === 2 ? `${JSON.stringify(v[0])} → ${JSON.stringify(v[1])}` : JSON.stringify(v)}
        </li>
      ))}
    </ul>
  );
}

export default function Audit() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const [applied, setApplied] = useState("");
  const { data, error, loading } = useLoad(
    () => api.get<Page<AuditEntry>>("/audit/logs", { page, page_size: 50, action: applied }),
    [page, applied],
  );
  return (
    <>
      <PageHeader title="Audit log" subtitle="Every change in your institute, tamper-evident and append-only." />
      <form className="mb-4 flex max-w-md gap-2" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(action); }}>
        <Input aria-label="Filter by action" placeholder="Filter by action, e.g. campus.update" value={action}
          onChange={(e) => setAction(e.target.value)} />
        <Button type="submit" variant="secondary">Filter</Button>
      </form>
      {error ? <Banner tone="danger">{error.message}</Banner> : null}
      <DataTable
        caption="Audit log"
        loading={loading}
        rows={data?.data ?? []}
        rowKey={(e) => e.id}
        empty="No entries."
        columns={[
          { key: "time", header: "When", render: (e) => new Date(e.occurred_at).toLocaleString() },
          { key: "action", header: "Action", render: (e) => <span className="font-mono text-xs">{e.action}</span> },
          { key: "entity", header: "Record", render: (e) => <span className="text-xs">{e.entity_type}</span> },
          { key: "changes", header: "Changes", render: (e) => renderChanges(e.changes) },
          { key: "actor", header: "Actor", render: (e) => <span className="font-mono text-xs">{e.actor_type}</span> },
        ]}
      />
      <div className="mt-4 flex items-center gap-2">
        <Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
        <span className="text-sm text-text-muted">Page {page}</span>
        <Button variant="secondary" disabled={!data?.page?.has_more} onClick={() => setPage(page + 1)}>Next</Button>
      </div>
    </>
  );
}
