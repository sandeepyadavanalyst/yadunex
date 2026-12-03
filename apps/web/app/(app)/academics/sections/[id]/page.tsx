"use client";

import type { Offering, Page, Room, Section, SubjectRef, Teacher } from "@yadunex/api-client";
import { Banner, Button, Card, DataTable, Dialog, Field, Input, PageHeader, Select, Spinner, useConfirm } from "@yadunex/ui";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp, usePageCrumb } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function SectionDetail() {
  const { id } = useParams<{ id: string }>();
  const { can, me } = useApp();
  const confirm = useConfirm();
  const section = useLoad(() => api.get<Section>(`/academics/sections/${id}`), [id]);
  usePageCrumb(section.data ? `${section.data.name} · ${section.data.academic_year}` : null);
  const offerings = useLoad(() => api.get<Page<Offering>>(`/academics/sections/${id}/offerings`), [id]);
  const subjects = useLoad(() => api.get<Page<SubjectRef>>("/academics/subjects", { page_size: 200 }), []);
  const canAssign = can("academics.teaching.assign") || can("academics.section.update");
  const teachers = useLoad(() => (canAssign ? api.get<Page<Teacher>>("/academics/teachers") : Promise.resolve({ data: [] as Teacher[] })), []);
  const rooms = useLoad(() => api.get<Page<Room>>("/academics/rooms", { page_size: 200 }), []);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [adding, setAdding] = useState(false);
  const [newSubject, setNewSubject] = useState({ subject_id: "", weekly_periods: "4" });

  if (section.error) return <Banner tone="danger">{section.error.status === 404 ? "Section not found." : section.error.message}</Banner>;
  if (!section.data) return <Spinner />;
  const s = section.data;
  const ro = !!me.institute?.read_only;
  const teacherName = (mid: string) => teachers.data?.data.find((t) => t.membership_id === mid)?.display_name ?? "Teacher";

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setMessage(null);
    try {
      await fn();
      setMessage({ tone: "success", text: ok });
      await Promise.all([section.reload(), offerings.reload()]);
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };

  return (
    <>
      <PageHeader title={s.name} subtitle={`${s.program_level} · ${s.academic_year} · ${me.campuses?.find((c) => c.id === s.campus_id)?.name ?? ""}`}
        actions={can("academics.offering.create") && !ro ? <Button onClick={() => setAdding(true)}>Add subject</Button> : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <div className="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card title="Class teacher">
          {can("academics.section.update") && !ro ? (
            <Select aria-label="Class teacher" value={s.class_teacher_id ?? ""} onChange={(e) => void run(() => api.patch(`/academics/sections/${id}`, { class_teacher_id: e.target.value || null }), "Class teacher updated.")}>
              <option value="">None</option>
              {(teachers.data?.data ?? []).map((t) => <option key={t.membership_id} value={t.membership_id}>{t.display_name}</option>)}
            </Select>
          ) : <p className="text-sm">{s.class_teacher_id ? teacherName(s.class_teacher_id) : "Not assigned"}</p>}
        </Card>
        <Card title="Home room">
          {can("academics.section.update") && !ro ? (
            <Select aria-label="Home room" value={s.default_room_id ?? ""} onChange={(e) => void run(() => api.patch(`/academics/sections/${id}`, { default_room_id: e.target.value || null }), "Home room updated.")}>
              <option value="">None</option>
              {(rooms.data?.data ?? []).filter((r) => r.campus_id === s.campus_id).map((r) => <option key={r.id} value={r.id}>{r.code} — {r.name}</option>)}
            </Select>
          ) : <p className="text-sm">{rooms.data?.data.find((r) => r.id === s.default_room_id)?.code ?? "Not set"}</p>}
        </Card>
      </div>
      <h2 className="mb-2 text-lg font-semibold">Subjects</h2>
      <DataTable caption="Subjects offered" loading={offerings.loading} rows={offerings.data?.data ?? []} rowKey={(o) => o.id} empty="No subjects yet."
        columns={[
          { key: "subject", header: "Subject", render: (o) => <><span className="font-medium">{o.subject.name}</span> <span className="font-mono text-xs text-text-muted">{o.subject.code}</span></> },
          { key: "periods", header: "Periods / week", render: (o) => o.weekly_periods },
          { key: "teacher", header: "Teacher", render: (o) => (
            <div className="flex flex-wrap items-center gap-2">
              {o.teachers.map((t) => (
                <span key={t.assignment_id} className="inline-flex items-center gap-1 rounded-full bg-info-soft px-2 py-0.5 text-xs text-info">
                  {teacherName(t.membership_id)}
                  {can("academics.teaching.assign") && !ro ? <button aria-label={`Unassign ${teacherName(t.membership_id)}`} className="font-bold" onClick={async () => { if (await confirm({ title: `Unassign ${teacherName(t.membership_id)}?`, description: "They stop teaching this subject in this section from today. Past records are kept.", confirmLabel: "Unassign" })) void run(() => api.post(`/academics/teaching/${t.assignment_id}:end`), "Teacher unassigned."); }}>×</button> : null}
                </span>
              ))}
              {can("academics.teaching.assign") && !ro ? (
                <Select aria-label={`Assign teacher to ${o.subject.name}`} className="!w-44" value="" onChange={(e) => e.target.value && void run(() => api.post("/academics/teaching", { offering_id: o.id, membership_id: e.target.value }), "Teacher assigned. They can now see this section.")}>
                  <option value="">Assign teacher…</option>
                  {(teachers.data?.data ?? []).filter((t) => !o.teachers.some((x) => x.membership_id === t.membership_id)).map((t) => <option key={t.membership_id} value={t.membership_id}>{t.display_name}</option>)}
                </Select>
              ) : null}
            </div>) },
          { key: "x", header: "", className: "text-right", render: (o) => (can("academics.offering.delete") && !ro && o.teachers.length === 0 ? <Button variant="ghost" onClick={async () => { if (await confirm({ title: "Remove this subject from the section?", confirmLabel: "Remove subject" })) void run(() => api.del(`/academics/offerings/${o.id}`), "Subject removed."); }}>Remove</Button> : null) },
        ]} />
      <Dialog open={adding} title="Add subject" onClose={() => setAdding(false)}
        footer={<><Button variant="secondary" onClick={() => setAdding(false)}>Cancel</Button><Button disabled={!newSubject.subject_id} onClick={() => { setAdding(false); void run(() => api.post(`/academics/sections/${id}/offerings`, { subject_id: newSubject.subject_id, weekly_periods: Number(newSubject.weekly_periods) }), "Subject added."); }}>Add</Button></>}>
        <div className="flex flex-col gap-4">
          <Field label="Subject">{(p) => (
            <Select {...p} value={newSubject.subject_id} onChange={(e) => setNewSubject({ ...newSubject, subject_id: e.target.value })}>
              <option value="">Choose…</option>
              {(subjects.data?.data ?? []).filter((x) => !offerings.data?.data.some((o) => o.subject.id === x.id)).map((x) => <option key={x.id} value={x.id}>{x.name} ({x.code})</option>)}
            </Select>)}</Field>
          <Field label="Periods per week">{(p) => <Input {...p} type="number" min={0} value={newSubject.weekly_periods} onChange={(e) => setNewSubject({ ...newSubject, weekly_periods: e.target.value })} />}</Field>
        </div>
      </Dialog>
    </>
  );
}
