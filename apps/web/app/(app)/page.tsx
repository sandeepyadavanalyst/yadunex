"use client";

import type { AuditEntry, Campus, ModuleInfo, Page, StudentDetail } from "@yadunex/api-client";
import Link from "next/link";
import { Badge, Card, PageHeader, Spinner, StatCard } from "@yadunex/ui";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { useLoad } from "@/lib/hooks";

export default function Dashboard() {
  const { me, can } = useApp();
  const campuses = useLoad(
    () => (can("campus.campus.view") ? api.get<Page<Campus>>("/campuses") : Promise.resolve({ data: [] as Campus[] })),
    [],
  );
  const modules = useLoad(
    () => (can("modules.module.view") ? api.get<Page<ModuleInfo>>("/modules") : Promise.resolve({ data: [] })),
    [],
  );
  const audit = useLoad(
    () => (can("audit.log.view") ? api.get<Page<AuditEntry>>("/audit/logs", { page_size: 8 }) : Promise.resolve({ data: [] })),
    [],
  );
  const enabled = modules.data?.data.filter((m) => m.toggleable && m.enabled).length ?? 0;
  const family = useLoad(
    () => (me.modules?.students?.enabled && (me.roles ?? []).some((r) => ["guardian", "student"].includes(r.role_code))
      ? api.get<Page<StudentDetail>>("/students/me") : Promise.resolve({ data: [] as StudentDetail[] })),
    [],
  );

  return (
    <>
      <PageHeader
        title={`Welcome${me.profile?.display_name ? `, ${me.profile.display_name}` : ""}`}
        subtitle={me.institute?.name}
      />
      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {can("campus.campus.view") ? <StatCard label="Campuses you can access" value={campuses.data ? campuses.data.data.length : <Spinner />} /> : null}
        <StatCard label="Your roles" value={me.roles?.length ?? 0} />
        {can("modules.module.view") ? <StatCard label="Optional modules enabled" value={enabled} /> : null}
        <StatCard label="Institute status" value={me.institute?.status ?? ""} />
      </div>
      {(family.data?.data.length ?? 0) > 0 ? (
        <div className="mb-6">
          <Card title={(me.roles ?? []).some((r) => r.role_code === "guardian") ? "My children" : "My record"}>
            <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {family.data!.data.map((s) => (
                <li key={s.id} className="rounded-md border border-border p-3">
                  <Link className="font-medium text-brand hover:underline" href={`/students/${s.id}`}>{s.profile.display_name}</Link>
                  <p className="text-sm text-text-muted">{s.current ? `${s.current.section} · roll ${s.current.roll_no} · ${s.current.academic_year}` : "Not enrolled"}</p>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      ) : null}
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
