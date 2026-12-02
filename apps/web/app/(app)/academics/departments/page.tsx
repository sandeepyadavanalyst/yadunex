"use client";

import type { OrgUnit, Page } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Departments() {
  const { can, me } = useApp();
  const units = useLoad(() => api.get<Page<OrgUnit>>("/academics/departments"), []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ code: "", name: "", unit_type: "department", parent_id: "" });
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const rows = units.data?.data ?? [];
  const depth = (u: OrgUnit) => u.path.split("/").filter(Boolean).length - 1;

  const create = async () => {
    try {
      await api.post("/academics/departments", { ...form, parent_id: form.parent_id || null });
      setMessage({ tone: "success", text: "Unit created." });
      await units.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
    setOpen(false);
    setForm({ code: "", name: "", unit_type: "department", parent_id: "" });
  };

  return (
    <>
      <PageHeader title="Departments" subtitle="Faculties, schools, departments and administrative units."
        actions={can("department.unit.configure") && !me.institute?.read_only ? <Button onClick={() => setOpen(true)}>Add unit</Button> : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <Card>
        {rows.length === 0 ? <p className="text-sm text-text-muted">No units yet.</p> : (
          <ul role="tree" aria-label="Organisation" className="flex flex-col gap-1">
            {rows.map((u) => (
              <li role="treeitem" aria-level={depth(u) + 1} aria-selected={false} key={u.id} style={{ paddingLeft: `${depth(u) * 1.5}rem` }} className="flex items-center gap-2 py-1 text-sm">
                <span className="font-medium">{u.name}</span>
                <span className="font-mono text-xs text-text-muted">{u.code}</span>
                <Badge tone="neutral">{u.unit_type.replace("_", " ")}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Dialog open={open} title="Add unit" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.code || !form.name} onClick={() => void create()}>Create</Button></>}>
        <div className="flex flex-col gap-3">
          <Field label="Code">{(p) => <Input {...p} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />}</Field>
          <Field label="Name">{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          <Field label="Type">{(p) => (
            <Select {...p} value={form.unit_type} onChange={(e) => setForm({ ...form, unit_type: e.target.value })}>
              {["faculty", "school", "department", "division", "admin_unit"].map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}
            </Select>)}</Field>
          <Field label="Parent">{(p) => (
            <Select {...p} value={form.parent_id} onChange={(e) => setForm({ ...form, parent_id: e.target.value })}>
              <option value="">None (top level)</option>
              {rows.map((u) => <option key={u.id} value={u.id}>{"— ".repeat(depth(u))}{u.name}</option>)}
            </Select>)}</Field>
        </div>
      </Dialog>
    </>
  );
}
