"use client";

import type { OrgUnit, Page, Program, Room, SubjectRef } from "@yadunex/api-client";
import { Banner, Button, Card, DataTable, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

type DialogKind = "program" | "subject" | "room" | null;

export default function Structure() {
  const { can, me, campusId } = useApp();
  const programs = useLoad(() => api.get<Page<Program>>("/academics/programs"), []);
  const subjects = useLoad(() => api.get<Page<SubjectRef>>("/academics/subjects", { page_size: 200 }), []);
  const rooms = useLoad(() => api.get<Page<Room>>("/academics/rooms", { page_size: 200 }), []);
  const units = useLoad(() => api.get<Page<OrgUnit>>("/academics/departments"), []);
  const [dialog, setDialog] = useState<DialogKind>(null);
  const [form, setForm] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const ro = !!me.institute?.read_only;
  const set = (k: string, v: string) => setForm({ ...form, [k]: v });

  const submit = async () => {
    try {
      if (dialog === "program") {
        await api.post("/academics/programs", { org_unit_id: form.org_unit_id, code: form.code, name: form.name,
          program_type: form.program_type || "course", structure: form.structure || "annual", duration_levels: Number(form.duration_levels || 1) });
        await programs.reload();
      } else if (dialog === "subject") {
        await api.post("/academics/subjects", { code: form.code, name: form.name, subject_type: form.subject_type || "theory" });
        await subjects.reload();
      } else if (dialog === "room") {
        await api.post("/academics/rooms", { campus_id: form.campus_id || campusId || me.campuses?.[0]?.id, code: form.code, name: form.name,
          capacity: Number(form.capacity || 0), room_type: form.room_type || "classroom" });
        await rooms.reload();
      }
      setMessage({ tone: "success", text: "Saved." });
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
    setDialog(null);
    setForm({});
  };

  return (
    <>
      <PageHeader title="Programs & subjects" subtitle="The academic catalogue shared by all campuses." />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="Programs" actions={can("academics.program.configure") && !ro ? <Button variant="secondary" onClick={() => setDialog("program")}>Add program</Button> : null}>
          <ul className="flex flex-col gap-3">
            {(programs.data?.data ?? []).map((p) => (
              <li key={p.id}>
                <p className="font-medium">{p.name} <span className="font-mono text-xs text-text-muted">{p.code}</span></p>
                <p className="text-sm text-text-muted">{units.data?.data.find((u) => u.id === p.org_unit_id)?.name} · {p.levels.map((l) => l.name).join(", ")}</p>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Subjects" actions={can("academics.subject.configure") && !ro ? <Button variant="secondary" onClick={() => setDialog("subject")}>Add subject</Button> : null}>
          <DataTable caption="Subjects" loading={subjects.loading} rows={subjects.data?.data ?? []} rowKey={(s) => s.id} empty="No subjects."
            columns={[
              { key: "code", header: "Code", render: (s) => <span className="font-mono text-xs">{s.code}</span> },
              { key: "name", header: "Name", render: (s) => s.name },
              { key: "type", header: "Type", render: (s) => <span className="capitalize">{s.subject_type}</span> },
            ]} />
        </Card>
        <Card title="Rooms" actions={can("academics.room.configure") && !ro ? <Button variant="secondary" onClick={() => setDialog("room")}>Add room</Button> : null}>
          <DataTable caption="Rooms" loading={rooms.loading} rows={rooms.data?.data ?? []} rowKey={(r) => r.id} empty="No rooms yet."
            columns={[
              { key: "code", header: "Room", render: (r) => <span className="font-medium">{r.code}</span> },
              { key: "name", header: "Name", render: (r) => r.name },
              { key: "campus", header: "Campus", render: (r) => me.campuses?.find((c) => c.id === r.campus_id)?.name ?? "—" },
              { key: "cap", header: "Capacity", render: (r) => r.capacity },
            ]} />
        </Card>
      </div>
      <Dialog open={dialog !== null} title={`Add ${dialog ?? ""}`} onClose={() => setDialog(null)}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button disabled={!form.code || !form.name} onClick={() => void submit()}>Create</Button></>}>
        <div className="flex flex-col gap-3">
          <Field label="Code">{(p) => <Input {...p} value={form.code ?? ""} onChange={(e) => set("code", e.target.value)} />}</Field>
          <Field label="Name">{(p) => <Input {...p} value={form.name ?? ""} onChange={(e) => set("name", e.target.value)} />}</Field>
          {dialog === "program" ? (
            <>
              <Field label="Department">{(p) => (
                <Select {...p} value={form.org_unit_id ?? ""} onChange={(e) => set("org_unit_id", e.target.value)}>
                  <option value="">Choose…</option>
                  {(units.data?.data ?? []).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
                </Select>)}</Field>
              <div className="grid grid-cols-3 gap-2">
                <Field label="Type">{(p) => (
                  <Select {...p} value={form.program_type ?? "course"} onChange={(e) => set("program_type", e.target.value)}>
                    {["grade_band", "degree", "diploma", "certificate", "course", "batch"].map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}
                  </Select>)}</Field>
                <Field label="Structure">{(p) => (
                  <Select {...p} value={form.structure ?? "annual"} onChange={(e) => set("structure", e.target.value)}>
                    {["annual", "semester", "trimester", "modular", "rolling"].map((t) => <option key={t}>{t}</option>)}
                  </Select>)}</Field>
                <Field label="Levels">{(p) => <Input {...p} type="number" min={1} max={30} value={form.duration_levels ?? "1"} onChange={(e) => set("duration_levels", e.target.value)} />}</Field>
              </div>
            </>
          ) : null}
          {dialog === "subject" ? (
            <Field label="Type">{(p) => (
              <Select {...p} value={form.subject_type ?? "theory"} onChange={(e) => set("subject_type", e.target.value)}>
                {["theory", "lab", "elective", "activity"].map((t) => <option key={t}>{t}</option>)}
              </Select>)}</Field>
          ) : null}
          {dialog === "room" ? (
            <>
              {(me.campuses?.length ?? 0) > 1 && !campusId ? (
                <Field label="Campus">{(p) => (
                  <Select {...p} value={form.campus_id ?? ""} onChange={(e) => set("campus_id", e.target.value)}>
                    <option value="">Choose…</option>
                    {me.campuses?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </Select>)}</Field>
              ) : null}
              <Field label="Capacity">{(p) => <Input {...p} type="number" min={0} value={form.capacity ?? ""} onChange={(e) => set("capacity", e.target.value)} />}</Field>
            </>
          ) : null}
        </div>
      </Dialog>
    </>
  );
}
