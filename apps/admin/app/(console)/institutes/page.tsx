"use client";

import type { Page, PlatformInstitute, PlatformPlan } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import Link from "next/link";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";

const TYPES = ["school", "college", "university", "coaching", "training", "technical", "professional", "vocational", "other"];
const blank = () => ({
  slug: "", legal_name: "", display_name: "", institute_type: "school", default_timezone: "UTC", default_currency: "USD",
  plan_code: "trial", billing_period: "monthly",
  campuses: [{ code: "MAIN", name: "Main Campus" }], admin: { email: "", first_name: "", last_name: "" },
});

export default function Institutes() {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const { data, reload, loading } = useLoad(() => api.get<Page<PlatformInstitute>>("/platform/institutes", { status, q }), [status, q]);
  const plans = useLoad(() => api.get<{ data: PlatformPlan[] }>("/platform/billing/plans"), []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(blank());
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/platform/institutes", form);
      setOpen(false);
      setForm(blank());
      await reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Institutes" subtitle="Tenants on the platform."
        actions={<Button onClick={() => setOpen(true)}>Onboard institute</Button>} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Input aria-label="Search institutes" placeholder="Search by name" className="max-w-xs" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select aria-label="Status filter" className="max-w-[12rem]" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {["active", "trialing", "pending", "suspended", "deactivated"].map((s) => <option key={s}>{s}</option>)}
        </Select>
      </div>
      <DataTable
        caption="Institutes"
        loading={loading}
        rows={data?.data ?? []}
        rowKey={(i) => i.id}
        empty="No institutes match."
        columns={[
          { key: "name", header: "Institute", render: (i) => <Link className="font-medium text-brand hover:underline" href={`/institutes/${i.id}`}>{i.display_name}</Link> },
          { key: "slug", header: "Subdomain", render: (i) => <span className="font-mono text-xs">{i.slug}</span> },
          { key: "type", header: "Type", render: (i) => <span className="capitalize">{i.institute_type}</span> },
          { key: "status", header: "Status", render: (i) => <Badge>{i.status}</Badge> },
          { key: "created", header: "Created", render: (i) => new Date(i.created_at).toLocaleDateString() },
        ]}
      />
      <Dialog open={open} title="Onboard institute" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" form="onboard" busy={busy}>Create institute</Button></>}>
        <form id="onboard" onSubmit={submit} className="flex max-h-[65vh] flex-col gap-3 overflow-y-auto pr-1">
          {error ? <Banner tone="danger">{error}</Banner> : null}
          <Field label="Display name">{(p) => <Input {...p} required value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} />}</Field>
          <Field label="Legal name">{(p) => <Input {...p} required value={form.legal_name} onChange={(e) => setForm({ ...form, legal_name: e.target.value })} />}</Field>
          <Field label="Subdomain" hint="Lowercase letters, numbers and hyphens">{(p) => <Input {...p} required value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value.toLowerCase() })} />}</Field>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Type">{(p) => <Select {...p} value={form.institute_type} onChange={(e) => setForm({ ...form, institute_type: e.target.value })}>{TYPES.map((t) => <option key={t}>{t}</option>)}</Select>}</Field>
            <Field label="Time zone">{(p) => <Input {...p} value={form.default_timezone} onChange={(e) => setForm({ ...form, default_timezone: e.target.value })} />}</Field>
            <Field label="Currency">{(p) => <Input {...p} maxLength={3} value={form.default_currency} onChange={(e) => setForm({ ...form, default_currency: e.target.value.toUpperCase() })} />}</Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Plan">{(p) => (
              <Select {...p} value={form.plan_code} onChange={(e) => setForm({ ...form, plan_code: e.target.value })}>
                {(plans.data?.data ?? []).filter((x) => x.active).map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}
              </Select>)}</Field>
            <Field label="Billing period">{(p) => (
              <Select {...p} value={form.billing_period} onChange={(e) => setForm({ ...form, billing_period: e.target.value })}>
                <option value="monthly">Monthly</option><option value="annual">Annual</option>
              </Select>)}</Field>
          </div>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">Campuses</legend>
            {form.campuses.map((c, i) => (
              <div key={i} className="grid grid-cols-[8rem_1fr_auto] gap-2">
                <Input aria-label={`Campus ${i + 1} code`} required value={c.code} onChange={(e) => { const cs = [...form.campuses]; cs[i] = { ...c, code: e.target.value.toUpperCase() }; setForm({ ...form, campuses: cs }); }} />
                <Input aria-label={`Campus ${i + 1} name`} required value={c.name} onChange={(e) => { const cs = [...form.campuses]; cs[i] = { ...c, name: e.target.value }; setForm({ ...form, campuses: cs }); }} />
                <Button type="button" variant="ghost" disabled={form.campuses.length === 1} onClick={() => setForm({ ...form, campuses: form.campuses.filter((_, j) => j !== i) })}>Remove</Button>
              </div>
            ))}
            <Button type="button" variant="secondary" onClick={() => setForm({ ...form, campuses: [...form.campuses, { code: "", name: "" }] })}>Add campus</Button>
          </fieldset>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">First Institute Admin (receives an invitation email)</legend>
            <Field label="Admin email">{(p) => <Input {...p} type="email" required value={form.admin.email} onChange={(e) => setForm({ ...form, admin: { ...form.admin, email: e.target.value } })} />}</Field>
            <Field label="Admin first name">{(p) => <Input {...p} required value={form.admin.first_name} onChange={(e) => setForm({ ...form, admin: { ...form.admin, first_name: e.target.value } })} />}</Field>
          </fieldset>
        </form>
      </Dialog>
    </>
  );
}
