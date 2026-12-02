"use client";

import type { PlatformDashboard, RevenueMetrics } from "@yadunex/api-client";
import { Card, PageHeader, StatCard, formatMoney } from "@yadunex/ui";
import { Fragment } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

const money = (m: Record<string, string> | undefined) =>
  m && Object.keys(m).length ? Object.entries(m).map(([c, v]) => formatMoney(v, c)).join(" · ") : "—";

export default function Dashboard() {
  const { data } = useLoad(() => api.get<PlatformDashboard>("/platform/dashboard"), []);
  const rev = useLoad(() => api.get<RevenueMetrics>("/platform/billing/revenue"), []);
  const s = data?.institutes.by_status ?? {};
  const subs = rev.data?.subscriptions_by_status ?? {};
  return (
    <>
      <PageHeader title="Platform dashboard" subtitle="Aggregated, non-personal metrics across all tenants." />
      <div className="mb-4 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatCard label="Institutes" value={data?.institutes.total ?? "–"} />
        <StatCard label="Active" value={s.active ?? 0} />
        <StatCard label="Trialing" value={s.trialing ?? 0} />
        <StatCard label="Suspended" value={s.suspended ?? 0} />
        <StatCard label="Deactivated" value={s.deactivated ?? 0} />
      </div>
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="MRR" value={money(rev.data?.mrr)} />
        <StatCard label="ARR" value={money(rev.data?.arr)} />
        <StatCard label="Outstanding invoices" value={money(rev.data?.outstanding)} />
        <StatCard label="Renewing / ending in 30 days" value={rev.data?.expiring_30d ?? "–"} />
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Subscriptions by status">
          <dl className="grid grid-cols-2 gap-y-1 text-sm">
            {Object.entries(subs).map(([k, v]) => (
              <Fragment key={k}><dt className="capitalize text-text-muted">{k.replace("_", " ")}</dt><dd className="tabular-nums">{v}</dd></Fragment>
            ))}
          </dl>
        </Card>
        <Card title="Product catalog">
          <p className="text-sm text-text-muted">
            {data?.modules.implemented ?? 0} of {data?.modules.catalog ?? 0} catalog modules are implemented. The rest are
            sellable placeholders until their phase ships.
          </p>
        </Card>
      </div>
    </>
  );
}
