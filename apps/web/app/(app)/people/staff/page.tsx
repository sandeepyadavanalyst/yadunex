"use client";

import type { Page, StaffRow } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Staff() {
  const { can, me, campusId } = useApp();
  const rows = useLoad(() => api.get<Page<StaffRow>>("/people/staff", { page_size: 200 }), []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", designation: "", campus_id: campusId ?? "" });
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const create = async () => {
    try {
      await api.post("/people/staff", { ...form, campus_id: form.campus_id || null });
      setMessage({ tone: "success", text: `Invitation sent to ${form.email}.` });
      setOpen(false);
      await rows.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
      setOpen(false);
    }
  };
  return (
    <>
      <PageHeader title="Staff" actions={can("staff.profile.create") && !me.institute?.read_only ? <Button onClick={() => setOpen(true)}>Add staff</Button> : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <DataTable caption="Staff" loading={rows.loading} rows={rows.data?.data ?? []} rowKey={(s) => s.id} empty="No staff records yet."
        columns={[
          { key: "name", header: "Name", render: (s) => <span className="font-medium">{s.display_name}</span> },
          { key: "no", header: "Employee no.", render: (s) => <span className="font-mono text-xs">{s.employee_no}</span> },
          { key: "des", header: "Designation", render: (s) => s.designation || "—" },
          { key: "campus", header: "Campus", render: (s) => me.campuses?.find((c) => c.id === s.campus_id)?.name ?? "—" },
          { key: "st", header: "Status", render: (s) => <Badge>{s.status}</Badge> },
        ]} />
      <Dialog open={open} title="Add staff" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.email || !form.first_name} onClick={() => void create()}>Add &amp; invite</Button></>}>
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-2">
            <Field label="First name">{(p) => <Input {...p} value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />}</Field>
            <Field label="Last name">{(p) => <Input {...p} value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />}</Field>
          </div>
          <Field label="Email">{(p) => <Input {...p} type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}</Field>
          <Field label="Designation">{(p) => <Input {...p} value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} />}</Field>
          <Field label="Campus">{(p) => (
            <Select {...p} value={form.campus_id} onChange={(e) => setForm({ ...form, campus_id: e.target.value })}>
              <option value="">Institute-wide</option>
              {me.campuses?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>)}</Field>
        </div>
      </Dialog>
    </>
  );
}
