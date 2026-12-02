"use client";

import type { AuditEntry, Campus, ModuleInfo, Page } from "@yadunex/api-client";
import { Badge, Card, PageHeader, Spinner, StatCard } from "@yadunex/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { useLoad } from "@/lib/hooks";

export default function Dashboard() {
  const { me, can } = useApp();
  const campuses = useLoad(() => api.get<Page<Campus>>("/campuses"), []);
  const modules = useLoad(
    () => (can("modules.module.view") ? api.get<Page<ModuleInfo>>("/modules") : Promise.resolve({ data: [] })),
    [],
  );
  const audit = useLoad(
    () => (can("audit.log.view") ? api.get<Page<AuditEntry>>("/audit/logs", { page_size: 8 }) : Promise.resolve({ data: [] })),
    [],
  );
  const enabled = modules.data?.data.filter((m) => m.toggleable && m.enabled).length ?? 0;

  return (
    <>
      <PageHeader
        title={`Welcome${me.profile?.display_name ? `, ${me.profile.display_name}` : ""}`}
        subtitle={me.institute?.name}
      />
      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Campuses you can access" value={campuses.data ? campuses.data.data.length : <Spinner />} />
        <StatCard label="Your roles" value={me.roles?.length ?? 0} />
        {can("modules.module.view") ? <StatCard label="Optional modules enabled" value={enabled} /> : null}
        <StatCard label="Institute status" value={me.institute?.status ?? ""} />
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="Your access">
          <ul className="flex flex-col gap-2 text-sm">
            {(me.roles ?? []).map((r) => (
              <li key={r.assignment_id} className="flex items-center justify-between gap-2">
                <span className="font-medium">{r.role}</span>
                <Badge tone="info">{r.scope.type === "institute" ? "Whole institute" : r.scope.name}</Badge>
              </li>
            ))}
          </ul>
        </Card>
        {can("audit.log.view") ? (
          <Card title="Recent activity">
            <ul className="flex flex-col gap-2 text-sm">
              {(audit.data?.data ?? []).map((e) => (
                <li key={e.id} className="flex justify-between gap-3">
                  <span className="font-mono text-xs">{e.action}</span>
                  <time className="text-text-muted" dateTime={e.occurred_at}>
                    {new Date(e.occurred_at).toLocaleString()}
                  </time>
                </li>
              ))}
            </ul>
          </Card>
        ) : null}
      </div>
    </>
  );
}
