"use client";

import type { FacultyRow, Page } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Faculty() {
  const { can, me } = useApp();
  const rows = useLoad(() => api.get<Page<FacultyRow>>("/people/faculty", { page_size: 200 }), []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", designation: "" });
  const [campuses, setCampuses] = useState<string[]>([]);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const campusName = (id: string) => me.campuses?.find((c) => c.id === id)?.name ?? "—";
  const create = async () => {
    try {
      await api.post("/people/faculty", { ...form, campus_ids: campuses });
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
      <PageHeader title="Faculty" actions={can("faculty.profile.create") && !me.institute?.read_only ? <Button onClick={() => setOpen(true)}>Add faculty</Button> : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <DataTable caption="Faculty" loading={rows.loading} rows={rows.data?.data ?? []} rowKey={(f) => f.id} empty="No faculty records yet."
        columns={[
          { key: "name", header: "Name", render: (f) => <span className="font-medium">{f.display_name}</span> },
          { key: "no", header: "Employee no.", render: (f) => <span className="font-mono text-xs">{f.employee_no}</span> },
          { key: "des", header: "Designation", render: (f) => f.designation || "—" },
          { key: "campus", header: "Campuses", render: (f) => f.campus_ids.map(campusName).join(", ") },
          { key: "load", header: "Subjects taught", render: (f) => f.teaching_load ?? 0 },
          { key: "st", header: "Status", render: (f) => <Badge>{f.status}</Badge> },
        ]} />
      <Dialog open={open} title="Add faculty" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.email || !form.first_name || campuses.length === 0} onClick={() => void create()}>Add &amp; invite</Button></>}>
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-2">
            <Field label="First name">{(p) => <Input {...p} value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />}</Field>
            <Field label="Last name">{(p) => <Input {...p} value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />}</Field>
          </div>
          <Field label="Email">{(p) => <Input {...p} type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}</Field>
          <Field label="Designation">{(p) => <Input {...p} value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} />}</Field>
          <fieldset>
            <legend className="mb-1 text-sm font-medium">Works at</legend>
            {me.campuses?.map((c) => (
              <label key={c.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={campuses.includes(c.id)} onChange={(e) => setCampuses(e.target.checked ? [...campuses, c.id] : campuses.filter((x) => x !== c.id))} /> {c.name}
              </label>
            ))}
          </fieldset>
        </div>
      </Dialog>
    </>
  );
}
