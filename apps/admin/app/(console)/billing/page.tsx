"use client";

import type { InvoiceSummary, Page } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select, formatDate, formatMoney } from "@yadunex/ui";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";

interface ChangeRequest { id: string; institute_id: string; institute: string; plan: string; note: string; created_at: string }

export default function Billing() {
  const [status, setStatus] = useState("issued");
  const invoices = useLoad(() => api.get<Page<InvoiceSummary>>("/platform/billing/invoices", { status }), [status]);
  const requests = useLoad(() => api.get<Page<ChangeRequest>>("/platform/billing/plan-change-requests"), []);
  const [selected, setSelected] = useState<InvoiceSummary | null>(null);
  const [pay, setPay] = useState({ amount: "", method: "bank_transfer", reference: "" });
  const [voidReason, setVoidReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const open = async (i: InvoiceSummary) => {
    setError(null);
    const detail = await api.get<InvoiceSummary>(`/platform/billing/invoices/${i.id}`);
    setSelected(detail);
    setPay({ amount: detail.balance, method: "bank_transfer", reference: "" });
    setVoidReason("");
  };
  const act = async (command: "record-payment" | "void") => {
    if (!selected) return;
    try {
      const body = command === "void" ? { reason: voidReason } : pay;
      setSelected(await api.post<InvoiceSummary>(`/platform/billing/invoices/${selected.id}:${command}`, body));
      await invoices.reload();
    } catch (e) {
      setError(errorText(e));
    }
  };
  const resolve = async (id: string, outcome: "done" | "declined") => {
    await api.post(`/platform/billing/plan-change-requests/${id}:${outcome}`);
    await requests.reload();
  };

  return (
    <>
      <PageHeader title="Billing" subtitle="Subscription invoices, payments and plan-change requests." />
      {(requests.data?.data.length ?? 0) > 0 ? (
        <div className="mb-6">
          <h2 className="mb-2 text-lg font-semibold">Open plan-change requests</h2>
          <DataTable caption="Plan change requests" rows={requests.data?.data ?? []} rowKey={(r) => r.id} empty=""
            columns={[
              { key: "inst", header: "Institute", render: (r) => <Link className="text-brand hover:underline" href={`/institutes/${r.institute_id}`}>{r.institute}</Link> },
              { key: "plan", header: "Requested plan", render: (r) => <span className="capitalize">{r.plan.replace("_", " ")}</span> },
              { key: "note", header: "Note", render: (r) => r.note || "—" },
              { key: "when", header: "Requested", render: (r) => formatDate(r.created_at) },
              { key: "act", header: "", className: "text-right", render: (r) => (
                <div className="flex justify-end gap-1">
                  <Button variant="ghost" onClick={() => void resolve(r.id, "declined")}>Decline</Button>
                  <Button variant="secondary" onClick={() => void resolve(r.id, "done")}>Mark done</Button>
                </div>) },
            ]} />
        </div>
      ) : null}
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-lg font-semibold">Invoices</h2>
        <Select aria-label="Invoice status" className="ml-auto max-w-[10rem]" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="issued">Unpaid</option>
          <option value="paid">Paid</option>
          <option value="void">Void</option>
          <option value="">All</option>
        </Select>
      </div>
      <DataTable caption="Invoices" loading={invoices.loading} rows={invoices.data?.data ?? []} rowKey={(i) => i.id} empty="No invoices."
        columns={[
          { key: "number", header: "Number", render: (i) => <button className="font-mono text-xs text-brand hover:underline" onClick={() => void open(i)}>{i.number}</button> },
          { key: "inst", header: "Institute", render: (i) => i.institute },
          { key: "issued", header: "Issued", render: (i) => formatDate(i.issued_at) },
          { key: "due", header: "Due", render: (i) => <span className={i.status === "issued" && new Date(i.due_at) < new Date() ? "font-medium text-danger" : ""}>{formatDate(i.due_at)}</span> },
          { key: "total", header: "Total", render: (i) => formatMoney(i.total, i.currency) },
          { key: "balance", header: "Balance", render: (i) => formatMoney(i.balance, i.currency) },
          { key: "status", header: "Status", render: (i) => <Badge tone={i.status === "paid" ? "success" : i.status === "void" ? "neutral" : "warning"}>{i.status}</Badge> },
        ]} />
      <Dialog open={selected !== null} title={`Invoice ${selected?.number ?? ""}`} onClose={() => setSelected(null)}
        footer={<Button variant="secondary" onClick={() => setSelected(null)}>Close</Button>}>
        {selected ? (
          <div className="flex flex-col gap-4 text-sm">
            {error ? <Banner tone="danger">{error}</Banner> : null}
            <table className="w-full">
              <tbody>
                {selected.lines?.map((l, i) => (
                  <tr key={i} className="border-b border-border"><td className="py-1.5">{l.description}</td><td className="py-1.5 text-right tabular-nums">{formatMoney(l.amount, selected.currency)}</td></tr>
                ))}
                {Number(selected.tax_total) > 0 ? <tr><td className="py-1.5 text-text-muted">Tax</td><td className="text-right tabular-nums">{formatMoney(selected.tax_total, selected.currency)}</td></tr> : null}
                <tr className="font-semibold"><td className="py-1.5">Total</td><td className="text-right tabular-nums">{formatMoney(selected.total, selected.currency)}</td></tr>
                <tr><td className="py-1.5 text-text-muted">Balance</td><td className="text-right tabular-nums">{formatMoney(selected.balance, selected.currency)}</td></tr>
              </tbody>
            </table>
            {selected.payments?.length ? (
              <ul className="text-xs text-text-muted">{selected.payments.map((p) => <li key={p.reference}>{formatMoney(p.amount, selected.currency)} · {p.method} · {p.reference} · {formatDate(p.received_at)}</li>)}</ul>
            ) : null}
            {selected.status === "issued" ? (
              <>
                <fieldset className="grid grid-cols-3 gap-2">
                  <legend className="mb-1 font-medium">Record a payment</legend>
                  <Field label="Amount">{(p) => <Input {...p} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />}</Field>
                  <Field label="Method">{(p) => (
                    <Select {...p} value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}>
                      {["bank_transfer", "cheque", "cash", "card", "upi"].map((m) => <option key={m} value={m}>{m.replace("_", " ")}</option>)}
                    </Select>)}</Field>
                  <Field label="Reference">{(p) => <Input {...p} value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} />}</Field>
                </fieldset>
                <div className="flex justify-end"><Button disabled={!pay.reference || !pay.amount} onClick={() => void act("record-payment")}>Record payment</Button></div>
                {Number(selected.amount_paid) === 0 ? (
                  <div className="flex items-end gap-2 border-t border-border pt-3">
                    <div className="flex-1"><Field label="Void reason">{(p) => <Input {...p} value={voidReason} onChange={(e) => setVoidReason(e.target.value)} />}</Field></div>
                    <Button variant="danger" disabled={!voidReason.trim()} onClick={() => void act("void")}>Void invoice</Button>
                  </div>
                ) : null}
              </>
            ) : (
              <Badge>{selected.status}</Badge>
            )}
          </div>
        ) : null}
      </Dialog>
    </>
  );
}
