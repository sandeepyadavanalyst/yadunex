"use client";

import type { FeatureDef, PlanVersion, PlatformPlan } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, Input, PageHeader, Spinner, formatMoney } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";

type Value = boolean | number | null;

export default function Plans() {
  const plans = useLoad(() => api.get<{ data: PlatformPlan[] }>("/platform/billing/plans"), []);
  const features = useLoad(() => api.get<{ data: FeatureDef[] }>("/platform/billing/features"), []);
  const [editing, setEditing] = useState<PlanVersion | null>(null);
  const [values, setValues] = useState<Record<string, Value>>({});
  const [prices, setPrices] = useState<PlanVersion["prices"]>([]);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  if (!plans.data || !features.data) return <Spinner />;
  const feats = features.data.data;
  const limits = feats.filter((f) => f.kind === "limit" || f.kind === "metered");
  const flags = feats.filter((f) => f.kind === "module" || f.kind === "boolean");

  const startEdit = (v: PlanVersion) => {
    setEditing(v);
    setValues({ ...v.entitlements });
    setPrices(v.prices.map((p) => ({ ...p })));
    setMessage(null);
  };
  const newDraft = async (code: string) => {
    try {
      startEdit(await api.post<PlanVersion>(`/platform/billing/plans/${code}/drafts`));
      await plans.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };
  const save = async (publish: boolean) => {
    if (!editing) return;
    try {
      await api.patch(`/platform/billing/plan-versions/${editing.id}`, {
        entitlements: values,
        prices: prices.map((p) => ({ ...p, unit_amount: p.unit_amount })),
      });
      if (publish) await api.post(`/platform/billing/plan-versions/${editing.id}:publish`);
      setMessage({ tone: "success", text: publish ? "Published. New subscriptions use this version; existing ones keep theirs." : "Draft saved." });
      setEditing(null);
      await plans.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };

  return (
    <>
      <PageHeader title="Plans" subtitle="Published plan versions are immutable. Edit a draft and publish it; existing subscribers stay on their version." />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      {editing ? (
        <Card title={`Edit ${editing.plan} v${editing.version_no} (draft)`}
          actions={<div className="flex gap-2"><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button variant="secondary" onClick={() => void save(false)}>Save draft</Button><Button onClick={() => void save(true)}>Publish</Button></div>}>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <fieldset>
              <legend className="mb-2 text-sm font-semibold">Limits (empty = unlimited)</legend>
              <div className="flex flex-col gap-2">
                {limits.map((f) => (
                  <label key={f.code} className="grid grid-cols-[1fr_7rem] items-center gap-2 text-sm">
                    <span>{f.name}</span>
                    <Input type="number" min={0} value={values[f.code] === null || values[f.code] === undefined ? "" : String(values[f.code])}
                      onChange={(e) => setValues({ ...values, [f.code]: e.target.value === "" ? null : Number(e.target.value) })} />
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className="mb-2 text-sm font-semibold">Modules & features</legend>
              <div className="grid grid-cols-1 gap-1">
                {flags.map((f) => (
                  <label key={f.code} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={values[f.code] === true} onChange={(e) => setValues({ ...values, [f.code]: e.target.checked })} />
                    {f.name}
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset>
              <legend className="mb-2 text-sm font-semibold">Prices</legend>
              <div className="flex flex-col gap-2">
                {prices.map((p, i) => (
                  <label key={`${p.currency}-${p.billing_period}`} className="grid grid-cols-[1fr_8rem] items-center gap-2 text-sm">
                    <span>{p.currency} {p.billing_period}</span>
                    <Input value={p.unit_amount} onChange={(e) => { const next = [...prices]; next[i] = { ...p, unit_amount: e.target.value }; setPrices(next); }} />
                  </label>
                ))}
              </div>
            </fieldset>
          </div>
        </Card>
      ) : null}
      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
        {plans.data.data.map((plan) => {
          const current = plan.versions.find((v) => v.status === "published");
          const draft = plan.versions.find((v) => v.status === "draft");
          const monthly = current?.prices.find((p) => p.billing_period === "monthly");
          const modules = current ? Object.entries(current.entitlements).filter(([k, v]) => k.startsWith("module:") && v).length : 0;
          return (
            <Card key={plan.code} title={plan.name}
              actions={draft ? <Button variant="secondary" onClick={() => startEdit(draft)}>Edit draft v{draft.version_no}</Button> : <Button variant="secondary" onClick={() => void newDraft(plan.code)}>New version</Button>}>
              <div className="mb-2 flex gap-2">
                {current ? <Badge tone="success">v{current.version_no} published</Badge> : <Badge>no published version</Badge>}
                {plan.visibility === "private" ? <Badge>private</Badge> : null}
              </div>
              <p className="text-xl font-semibold">{monthly ? `${formatMoney(monthly.unit_amount, monthly.currency)} / month` : "Contract pricing"}</p>
              <dl className="mt-3 grid grid-cols-2 gap-y-1 text-sm">
                <dt className="text-text-muted">Campuses</dt><dd>{String(current?.entitlements["limit:max_campuses"] ?? "Unlimited")}</dd>
                <dt className="text-text-muted">Students</dt><dd>{String(current?.entitlements["limit:max_students"] ?? "Unlimited")}</dd>
                <dt className="text-text-muted">Modules</dt><dd>{modules}</dd>
                {current?.trial_days ? (<><dt className="text-text-muted">Trial</dt><dd>{current.trial_days} days</dd></>) : null}
              </dl>
            </Card>
          );
        })}
      </div>
    </>
  );
}
