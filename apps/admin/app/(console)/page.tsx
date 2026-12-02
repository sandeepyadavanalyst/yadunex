"use client";

import type { PlatformDashboard } from "@yadunex/api-client";
import { Card, PageHeader, StatCard } from "@yadunex/ui";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

export default function Dashboard() {
  const { data } = useLoad(() => api.get<PlatformDashboard>("/platform/dashboard"), []);
  const s = data?.institutes.by_status ?? {};
  return (
    <>
      <PageHeader title="Platform dashboard" subtitle="Aggregated, non-personal metrics across all tenants." />
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Institutes" value={data?.institutes.total ?? "–"} />
        <StatCard label="Active" value={s.active ?? 0} />
        <StatCard label="Trialing" value={s.trialing ?? 0} />
        <StatCard label="Suspended" value={s.suspended ?? 0} />
        <StatCard label="Deactivated" value={s.deactivated ?? 0} />
      </div>
      <Card title="Product catalog">
        <p className="text-sm text-text-muted">
          {data?.modules.implemented ?? 0} of {data?.modules.catalog ?? 0} catalog modules are implemented. The rest are
          sellable placeholders until their phase ships.
        </p>
      </Card>
    </>
  );
}
