"use client";

import type { FeatureDef, PlatformPlan, Subscription, UsageRow } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, DataTable, Field, Input, Select, UsageMeter, formatDate, formatMoney } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";

interface Detail {
  subscription: Subscription | null;
  entitlements: Record<string, boolean | number | null>;
  usage: UsageRow[];
  events: { event: string; from: string; to: string; reason: string; at: string; detail: Record<string, unknown> }[];
}
interface Override { id: string; feature_code: string; value: unknown; reason: string; expires_at: string | null; revoked_at: string | null }

export function SubscriptionPanel({ instituteId, onChange }: { instituteId: string; onChange: () => void }) {
  const detail = useLoad(() => api.get<Detail>(`/platform/institutes/${instituteId}/subscription`), [instituteId]);
  const plans = useLoad(() => api.get<{ data: PlatformPlan[] }>("/platform/billing/plans"), []);
  const catalog = useLoad(() => api.get<{ data: FeatureDef[]; addons: { code: string; name: string }[] }>("/platform/billing/features"), []);
  const overrides = useLoad(() => api.get<{ data: Override[] }>(`/platform/institutes/${instituteId}/overrides`), [instituteId]);
  const [plan, setPlan] = useState("");
  const [addon, setAddon] = useState({ code: "", quantity: "1" });
  const [ov, setOv] = useState({ feature_code: "", value: "", reason: "" });
  const [message, setMessage] = useState<{ tone: "success" | "danger" | "info"; text: string } | null>(null);

  const refresh = async () => {
    await Promise.all([detail.reload(), overrides.reload()]);
    onChange();
  };
  const run = async (fn: () => Promise<string | void>) => {
    setMessage(null);
    try {
      const text = await fn();
      if (text) setMessage({ tone: "success", text });
      await refresh();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };

  const sub = detail.data?.subscription;
  const feats = catalog.data?.data ?? [];
  const parseValue = (code: string, raw: string): unknown => {
    const kind = feats.find((f) => f.code === code)?.kind;
    if (kind === "module" || kind === "boolean") return raw === "true";
    return raw === "" ? null : Number(raw);
  };

  return (
    <div className="mt-6 flex flex-col gap-6">
      {message ? <Banner tone={message.tone}>{message.text}</Banner> : null}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="Subscription">
          {!sub ? (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-text-muted">No live subscription.</p>
              <Button onClick={() => void run(async () => { await api.post(`/platform/institutes/${instituteId}/subscription:reactivate`, { reason: "restart", plan_code: plan || undefined }); return "Subscription started."; })}>Start subscription</Button>
            </div>
          ) : (
            <>
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <span className="text-xl font-semibold">{sub.plan.name}</span>
                <Badge tone={sub.status === "active" ? "success" : sub.status === "trialing" ? "info" : "warning"}>{sub.status.replace("_", " ")}</Badge>
                {sub.cancel_at_period_end ? <Badge tone="warning">cancels at period end</Badge> : null}
              </div>
              <dl className="grid grid-cols-2 gap-y-1 text-sm">
                <dt className="text-text-muted">Price</dt><dd>{formatMoney(sub.price, sub.currency)} / {sub.billing_period}</dd>
                <dt className="text-text-muted">Period</dt><dd>{formatDate(sub.current_period_start)} – {formatDate(sub.current_period_end)}</dd>
                {sub.trial_ends_at ? (<><dt className="text-text-muted">Trial ends</dt><dd>{formatDate(sub.trial_ends_at)}</dd></>) : null}
                {sub.grace_ends_at ? (<><dt className="text-text-muted">Grace ends</dt><dd>{formatDate(sub.grace_ends_at)}</dd></>) : null}
                {sub.scheduled_plan ? (<><dt className="text-text-muted">Scheduled</dt><dd>{sub.scheduled_plan.name} at period end</dd></>) : null}
                <dt className="text-text-muted">Add-ons</dt><dd>{sub.addons.map((a) => `${a.name} × ${a.quantity}`).join(", ") || "—"}</dd>
              </dl>
              <div className="mt-4 flex flex-wrap items-end gap-2 border-t border-border pt-4">
                <div className="min-w-48 flex-1">
                  <Field label="Change plan">{(p) => (
                    <Select {...p} value={plan} onChange={(e) => setPlan(e.target.value)}>
                      <option value="">Choose…</option>
                      {(plans.data?.data ?? []).filter((x) => x.code !== sub.plan.code && x.code !== "trial").map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}
                    </Select>)}</Field>
                </div>
                <Button disabled={!plan} onClick={() => void run(async () => {
                  const r = await api.post<{ effective: string; invoice: string | null; over_limit: { feature: string; limit: number; current: number }[] }>(
                    `/platform/institutes/${instituteId}/subscription:change-plan`, { plan_code: plan });
                  const over = r.over_limit.length ? ` Over the new limits: ${r.over_limit.map((o) => `${o.feature.split(":")[1]} ${o.current}/${o.limit}`).join(", ")}.` : "";
                  return (r.effective === "now" ? `Plan changed now${r.invoice ? `; invoice ${r.invoice} issued` : ""}.` : "Downgrade scheduled for the end of the period.") + over;
                })}>Apply</Button>
              </div>
              <div className="mt-3 flex flex-wrap items-end gap-2">
                <div className="min-w-40 flex-1">
                  <Field label="Add-on">{(p) => (
                    <Select {...p} value={addon.code} onChange={(e) => setAddon({ ...addon, code: e.target.value })}>
                      <option value="">Choose…</option>
                      {(catalog.data?.addons ?? []).map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
                    </Select>)}</Field>
                </div>
                <div className="w-20"><Field label="Qty">{(p) => <Input {...p} type="number" min={0} value={addon.quantity} onChange={(e) => setAddon({ ...addon, quantity: e.target.value })} />}</Field></div>
                <Button variant="secondary" disabled={!addon.code} onClick={() => void run(async () => {
                  await api.post(`/platform/institutes/${instituteId}/subscription:set-addon`, { addon_code: addon.code, quantity: Number(addon.quantity) });
                  return "Add-on updated.";
                })}>Set</Button>
              </div>
              <div className="mt-4 flex gap-2 border-t border-border pt-4">
                {sub.cancel_at_period_end || ["suspended", "expired", "past_due", "grace"].includes(sub.status) ? (
                  <Button variant="secondary" onClick={() => void run(async () => { await api.post(`/platform/institutes/${instituteId}/subscription:reactivate`, { reason: "reactivated by staff" }); return "Reactivated."; })}>Reactivate</Button>
                ) : null}
                {!sub.cancel_at_period_end ? (
                  <Button variant="danger" onClick={() => {
                    const reason = window.prompt("Reason for cancellation (recorded):");
                    if (reason) void run(async () => { await api.post(`/platform/institutes/${instituteId}/subscription:cancel`, { reason, at_period_end: true }); return "Will cancel at the end of the period."; });
                  }}>Cancel at period end</Button>
                ) : null}
              </div>
            </>
          )}
        </Card>
        <Card title="Usage vs entitlements">
          <div className="flex flex-col gap-3">
            {(detail.data?.usage ?? []).map((u) => <UsageMeter key={u.feature} label={u.name} used={u.used} limit={u.limit} unit={u.unit} />)}
          </div>
        </Card>
      </div>

      <Card title="Entitlement overrides">
        <DataTable caption="Overrides" rows={(overrides.data?.data ?? []).filter((o) => !o.revoked_at)} rowKey={(o) => o.id} empty="No active overrides."
          columns={[
            { key: "f", header: "Feature", render: (o) => <span className="font-mono text-xs">{o.feature_code}</span> },
            { key: "v", header: "Value", render: (o) => String(o.value ?? "unlimited") },
            { key: "r", header: "Reason", render: (o) => o.reason },
            { key: "x", header: "", className: "text-right", render: (o) => <Button variant="ghost" onClick={() => void run(async () => { await api.post(`/platform/institutes/${instituteId}/overrides/${o.id}:revoke`); return "Override revoked."; })}>Revoke</Button> },
          ]} />
        <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-[1fr_8rem_1fr_auto] sm:items-end">
          <Field label="Feature">{(p) => (
            <Select {...p} value={ov.feature_code} onChange={(e) => setOv({ ...ov, feature_code: e.target.value })}>
              <option value="">Choose…</option>
              {feats.map((f) => <option key={f.code} value={f.code}>{f.name} ({f.kind})</option>)}
            </Select>)}</Field>
          <Field label="Value" hint="true/false, a number, or empty = unlimited">{(p) => <Input {...p} value={ov.value} onChange={(e) => setOv({ ...ov, value: e.target.value })} />}</Field>
          <Field label="Reason">{(p) => <Input {...p} value={ov.reason} onChange={(e) => setOv({ ...ov, reason: e.target.value })} />}</Field>
          <Button disabled={!ov.feature_code || !ov.reason.trim()} onClick={() => void run(async () => {
            await api.post(`/platform/institutes/${instituteId}/overrides`, { feature_code: ov.feature_code, value: parseValue(ov.feature_code, ov.value), reason: ov.reason });
            setOv({ feature_code: "", value: "", reason: "" });
            return "Override added.";
          })}>Add override</Button>
        </div>
      </Card>

      <Card title="Subscription history">
        <ul className="flex flex-col gap-1 text-sm">
          {(detail.data?.events ?? []).map((e, i) => (
            <li key={i} className="flex flex-wrap gap-2">
              <time className="text-text-muted">{new Date(e.at).toLocaleString()}</time>
              <span className="font-mono text-xs">{e.event}</span>
              {e.from || e.to ? <span>{e.from || "—"} → {e.to}</span> : null}
              {e.reason ? <span className="text-text-muted">({e.reason})</span> : null}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
