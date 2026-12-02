"use client";

import type { InvoiceSummary, Page, PlanVersion, TenantBilling } from "@yadunex/api-client";
import {
  Badge, Banner, Button, Card, DataTable, Dialog, Field, Input, PageHeader, Select, Spinner, UsageMeter,
  formatDate, formatMoney,
} from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const STATUS_TEXT: Record<string, string> = {
  trialing: "Free trial",
  active: "Active",
  past_due: "Payment overdue",
  grace: "Grace period",
  suspended: "Suspended (read-only)",
  expired: "Trial ended (read-only)",
  cancelled: "Cancelled",
};

export default function Billing() {
  const { can } = useApp();
  const billing = useLoad(() => api.get<TenantBilling>("/billing/subscription"), []);
  const invoices = useLoad(
    () => (can("billing.invoice.view") ? api.get<Page<InvoiceSummary>>("/billing/invoices") : Promise.resolve({ data: [] })),
    [],
  );
  const plans = useLoad(() => api.get<Page<PlanVersion>>("/billing/plans"), []);
  const [open, setOpen] = useState(false);
  const [planCode, setPlanCode] = useState("");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  if (billing.error) return <Banner tone="danger">{billing.error.message}</Banner>;
  const data = billing.data;
  if (!data) return <Spinner />;
  const sub = data.subscription;

  const request = async () => {
    try {
      await api.post("/billing/plan-change-requests", { plan_code: planCode, note });
      setOpen(false);
      setMessage({ tone: "success", text: "Request sent. Our team will contact you to complete the change." });
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
      setOpen(false);
    }
  };

  const limits = data.usage.filter((u) => u.kind === "limit" || u.kind === "metered");
  return (
    <>
      <PageHeader
        title="Plan & billing"
        actions={can("billing.subscription.update") ? <Button onClick={() => setOpen(true)}>Request plan change</Button> : null}
      />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      {!sub ? (
        <Banner tone="warning">No active subscription. Contact support.</Banner>
      ) : (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
          <Card title="Current plan">
            <p className="text-2xl font-semibold">{sub.plan.name}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <Badge tone={sub.status === "active" ? "success" : sub.status === "trialing" ? "info" : "warning"}>
                {STATUS_TEXT[sub.status] ?? sub.status}
              </Badge>
              {sub.cancel_at_period_end ? <Badge tone="warning">Ends {formatDate(sub.current_period_end)}</Badge> : null}
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-y-1 text-sm">
              {sub.trial_ends_at ? (<><dt className="text-text-muted">Trial ends</dt><dd>{formatDate(sub.trial_ends_at)}</dd></>) : null}
              <dt className="text-text-muted">Price</dt>
              <dd>{formatMoney(sub.price, sub.currency)} / {sub.billing_period.replace("ly", "")}</dd>
              <dt className="text-text-muted">Current period</dt>
              <dd>{formatDate(sub.current_period_start)} – {formatDate(sub.current_period_end)}</dd>
              {sub.scheduled_plan ? (<><dt className="text-text-muted">Changing to</dt><dd>{sub.scheduled_plan.name} at period end</dd></>) : null}
              {sub.addons.length ? (<><dt className="text-text-muted">Add-ons</dt><dd>{sub.addons.map((a) => `${a.name} × ${a.quantity}`).join(", ")}</dd></>) : null}
            </dl>
          </Card>
          <Card title="Usage & limits">
            <div className="flex flex-col gap-4">
              {limits.map((u) => <UsageMeter key={u.feature} label={u.name} used={u.used} limit={u.limit} unit={u.unit} />)}
            </div>
          </Card>
          <Card title="Included modules">
            <ul className="flex flex-wrap gap-1.5">
              {data.modules.map((m) => <li key={m}><Badge tone="info">{m.replace("_", " ")}</Badge></li>)}
            </ul>
          </Card>
        </div>
      )}
      {can("billing.invoice.view") ? (
        <div className="mt-6">
          <h2 className="mb-3 text-lg font-semibold">Invoices</h2>
          <DataTable
            caption="Invoices"
            loading={invoices.loading}
            rows={invoices.data?.data ?? []}
            rowKey={(i) => i.id}
            empty="No invoices yet."
            columns={[
              { key: "number", header: "Number", render: (i) => <span className="font-mono text-xs">{i.number}</span> },
              { key: "issued", header: "Issued", render: (i) => formatDate(i.issued_at) },
              { key: "due", header: "Due", render: (i) => formatDate(i.due_at) },
              { key: "total", header: "Total", render: (i) => formatMoney(i.total, i.currency) },
              { key: "balance", header: "Balance", render: (i) => formatMoney(i.balance, i.currency) },
              { key: "status", header: "Status", render: (i) => <Badge tone={i.status === "paid" ? "success" : i.status === "void" ? "neutral" : "warning"}>{i.status}</Badge> },
            ]}
          />
        </div>
      ) : null}
      <Dialog
        open={open}
        title="Request a plan change"
        onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!planCode} onClick={() => void request()}>Send request</Button></>}
      >
        <div className="flex flex-col gap-4">
          <Field label="Plan">
            {(p) => (
              <Select {...p} value={planCode} onChange={(e) => setPlanCode(e.target.value)}>
                <option value="">Choose a plan</option>
                {(plans.data?.data ?? []).filter((v) => v.plan !== "trial").map((v) => {
                  const price = v.prices.find((x) => x.billing_period === "monthly");
                  return (
                    <option key={v.id} value={v.plan}>
                      {v.name}{price ? ` — ${formatMoney(price.unit_amount, price.currency)}/month` : ""}
                    </option>
                  );
                })}
              </Select>
            )}
          </Field>
          <Field label="Note (optional)">{(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
        </div>
      </Dialog>
    </>
  );
}
