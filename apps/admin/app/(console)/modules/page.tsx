"use client";

import type { Page } from "@yadunex/api-client";
import { Badge, DataTable, PageHeader } from "@yadunex/ui";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

interface CatalogModule { code: string; name: string; tier: string; toggleable: boolean; implemented: boolean; depends_on: string[]; permissions: string[] }

export default function Modules() {
  const { data, loading } = useLoad(() => api.get<Page<CatalogModule>>("/platform/catalog/modules"), []);
  return (
    <>
      <PageHeader title="Module catalog" subtitle="Declared by module manifests in code; dependencies are enforced per tenant." />
      <DataTable caption="Module catalog" loading={loading} rows={data?.data ?? []} rowKey={(m) => m.code} empty="No modules."
        columns={[
          { key: "name", header: "Module", render: (m) => <><span className="font-medium">{m.name}</span> <span className="font-mono text-xs text-text-muted">{m.code}</span></> },
          { key: "tier", header: "Tier", render: (m) => <span className="capitalize">{m.tier}</span> },
          { key: "deps", header: "Hard dependencies", render: (m) => <span className="text-text-muted">{m.depends_on.join(", ") || "—"}</span> },
          { key: "perms", header: "Permissions", render: (m) => m.permissions.length },
          { key: "state", header: "", render: (m) => <div className="flex gap-1">{m.toggleable ? null : <Badge tone="info">core</Badge>}{m.implemented ? <Badge tone="success">implemented</Badge> : <Badge>placeholder</Badge>}</div> },
        ]} />
    </>
  );
}
