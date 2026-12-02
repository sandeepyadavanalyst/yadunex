"use client";

import type { Page, Section, StudentRow } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Students() {
  const { can, me, campusId } = useApp();
  const router = useRouter();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [sectionId, setSectionId] = useState("");
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }).catch(() => ({ data: [] as Section[] })), []);
  const students = useLoad(() => api.get<Page<StudentRow>>("/students/students", { q: query, section_id: sectionId, page_size: 100 }), [query, sectionId]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({ relationship: "mother" });
  const [error, setError] = useState<string | null>(null);
  const ro = !!me.institute?.read_only;
  const staff = can("students.student.create") || can("students.student.update");
  const set = (k: string, v: string) => setForm({ ...form, [k]: v });

  const create = async () => {
    setError(null);
    try {
      const section = sections.data?.data.find((s) => s.id === form.section_id);
      const s = await api.post<StudentRow>("/students/students", {
        first_name: form.first_name, last_name: form.last_name ?? "", date_of_birth: form.date_of_birth || null,
        campus_id: section?.campus_id ?? campusId ?? me.campuses?.[0]?.id, section_id: form.section_id || null,
        guardians: form.guardian_first_name ? [{ first_name: form.guardian_first_name, last_name: form.guardian_last_name ?? "",
          email: form.guardian_email ?? "", relationship: form.relationship }] : [],
      });
      router.push(`/students/${s.id}`);
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <>
      <PageHeader title={staff ? "Students" : "My students"}
        actions={staff && !ro ? (
          <div className="flex gap-2">
            {can("students.student.import") ? <Link className="self-center text-sm text-brand underline" href="/students/import">Import</Link> : null}
            {can("students.promotion.publish") ? <Link className="self-center text-sm text-brand underline" href="/students/promotion">Promotion</Link> : null}
            {can("students.student.create") ? <Button onClick={() => setOpen(true)}>Add student</Button> : null}
          </div>) : null} />
      {staff ? (
        <form className="mb-3 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setQuery(q); }}>
          <Input aria-label="Search students" placeholder="Name or admission number" className="max-w-xs" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select aria-label="Section" className="max-w-xs" value={sectionId} onChange={(e) => setSectionId(e.target.value)}>
            <option value="">All sections</option>
            {(sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
          <Button type="submit" variant="secondary">Search</Button>
        </form>
      ) : null}
      {students.error ? <Banner tone="danger">{students.error.message}</Banner> : null}
      <DataTable caption="Students" loading={students.loading} rows={students.data?.data ?? []} rowKey={(s) => s.id} empty="No students found."
        columns={[
          { key: "name", header: "Name", render: (s) => <Link className="font-medium text-brand hover:underline" href={`/students/${s.id}`}>{s.profile.display_name}</Link> },
          { key: "adm", header: "Admission no.", render: (s) => <span className="font-mono text-xs">{s.admission_no}</span> },
          { key: "section", header: "Section", render: (s) => s.current ? `${s.current.section} · roll ${s.current.roll_no}` : "—" },
          { key: "status", header: "Status", render: (s) => <Badge>{s.status}</Badge> },
        ]} />
      <Dialog open={open} title="Add student" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.first_name} onClick={() => void create()}>Create</Button></>}>
        <div className="flex max-h-[60vh] flex-col gap-3 overflow-y-auto">
          {error ? <Banner tone="danger">{error}</Banner> : null}
          <div className="grid grid-cols-2 gap-2">
            <Field label="First name">{(p) => <Input {...p} value={form.first_name ?? ""} onChange={(e) => set("first_name", e.target.value)} />}</Field>
            <Field label="Last name">{(p) => <Input {...p} value={form.last_name ?? ""} onChange={(e) => set("last_name", e.target.value)} />}</Field>
          </div>
          <Field label="Date of birth">{(p) => <Input {...p} type="date" value={form.date_of_birth ?? ""} onChange={(e) => set("date_of_birth", e.target.value)} />}</Field>
          <Field label="Section">{(p) => (
            <Select {...p} value={form.section_id ?? ""} onChange={(e) => set("section_id", e.target.value)}>
              <option value="">Not yet</option>
              {(sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>)}</Field>
          <p className="text-sm font-medium">Guardian</p>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Guardian first name">{(p) => <Input {...p} value={form.guardian_first_name ?? ""} onChange={(e) => set("guardian_first_name", e.target.value)} />}</Field>
            <Field label="Guardian last name">{(p) => <Input {...p} value={form.guardian_last_name ?? ""} onChange={(e) => set("guardian_last_name", e.target.value)} />}</Field>
          </div>
          <Field label="Guardian email" hint="A guardian with the same email is reused — siblings share one guardian login">{(p) => <Input {...p} type="email" value={form.guardian_email ?? ""} onChange={(e) => set("guardian_email", e.target.value)} />}</Field>
          <Field label="Relationship">{(p) => (
            <Select {...p} value={form.relationship} onChange={(e) => set("relationship", e.target.value)}>
              {["mother", "father", "legal_guardian", "grandparent", "other"].map((r) => <option key={r} value={r}>{r.replace("_", " ")}</option>)}
            </Select>)}</Field>
        </div>
      </Dialog>
    </>
  );
}
