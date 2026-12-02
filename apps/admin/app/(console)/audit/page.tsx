"use client";

import type { Page } from "@yadunex/api-client";
import { DataTable, PageHeader } from "@yadunex/ui";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

interface Entry { id: string; occurred_at: string; action: string; entity_type: string; target_tenant_id: string | null; changes: Record<string, unknown>; context: Record<string, unknown> }

export default function Audit() {
  const { data, loading } = useLoad(() => api.get<Page<Entry>>("/platform/audit"), []);
  return (
    <>
      <PageHeader title="Platform audit" subtitle="Platform-realm actions such as onboarding and status changes." />
      <DataTable caption="Platform audit" loading={loading} rows={data?.data ?? []} rowKey={(e) => e.id} empty="No platform activity yet."
        columns={[
          { key: "when", header: "When", render: (e) => new Date(e.occurred_at).toLocaleString() },
          { key: "action", header: "Action", render: (e) => <span className="font-mono text-xs">{e.action}</span> },
          { key: "tenant", header: "Tenant", render: (e) => <span className="font-mono text-xs">{e.target_tenant_id ?? "—"}</span> },
          { key: "changes", header: "Changes", render: (e) => <code className="text-xs">{JSON.stringify(e.changes)}</code> },
          { key: "reason", header: "Reason", render: (e) => String(e.context.reason ?? "") },
        ]} />
    </>
  );
}
