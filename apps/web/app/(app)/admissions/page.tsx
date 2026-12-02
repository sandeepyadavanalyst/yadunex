"use client";

import { ApiError, type AcademicYear, type AdmissionCycle, type ApplicationRow, type GuardianMatch, type Page, type Program, type Section } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select, formatDate, useConfirm } from "@yadunex/ui";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Fragment, Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const TONE: Record<string, "info" | "warning" | "success" | "danger" | "neutral"> = {
  submitted: "info", under_review: "warning", offered: "warning", accepted: "success", enrolled: "success",
  rejected: "danger", withdrawn: "neutral",
};

function AdmissionsPage() {
  const { can, me } = useApp();
  const confirm = useConfirm();
  const params = useSearchParams();
  const wanted = params.get("application");
  const [status, setStatus] = useState("");
  const cycles = useLoad(() => api.get<Page<AdmissionCycle>>("/admissions/cycles"), []);
  const apps = useLoad(() => api.get<Page<ApplicationRow>>("/admissions/applications", { status, page_size: 200 }), [status]);
  const [selected, setSelected] = useState<ApplicationRow | null>(null);
  // Deep link from a notification, the dashboard or search: open that application once.
  useEffect(() => {
    if (!wanted || !/^[0-9a-f-]{36}$/i.test(wanted)) return;
    api.get<ApplicationRow>(`/admissions/applications/${wanted}`).then(setSelected).catch(() => undefined);
  }, [wanted]);
  const [newCycle, setNewCycle] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const ro = !!me.institute?.read_only;

  const setCycleStatus = async (c: AdmissionCycle, s: "open" | "closed") => {
    if (s === "closed" && !(await confirm({ title: `Close ${c.name}?`, description: "The public form stops accepting applications. Applications already received are kept.", confirmLabel: "Close cycle" })))
      return;
    try {
      await api.post(`/admissions/cycles/${c.id}:${s}`);
      await cycles.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };

  return (
    <>
      <PageHeader title="Admissions" subtitle="Admission cycles and applications"
        actions={can("admissions.cycle.configure") && !ro ? <Button onClick={() => setNewCycle(true)}>New admission cycle</Button> : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <h2 className="mb-2 text-lg font-semibold">Cycles</h2>
      <DataTable caption="Admission cycles" loading={cycles.loading} rows={cycles.data?.data ?? []} rowKey={(c) => c.id} empty="No admission cycles yet."
        columns={[
          { key: "name", header: "Cycle", render: (c) => <span className="font-medium">{c.name}</span> },
          { key: "year", header: "Year", render: (c) => c.academic_year },
          { key: "dates", header: "Dates", render: (c) => `${formatDate(c.opens_on)} – ${formatDate(c.closes_on)}` },
          { key: "status", header: "Status", render: (c) => <Badge tone={c.accepting ? "success" : "neutral"}>{c.accepting ? "accepting" : c.status}</Badge> },
          { key: "link", header: "Public form", render: (c) => (c.public ? <Link className="text-sm text-brand underline" href={`/apply/${me.institute?.slug}`} target="_blank">/apply/{me.institute?.slug}</Link> : "—") },
          { key: "act", header: "", className: "text-right", render: (c) => (can("admissions.cycle.configure") && !ro ? (
            c.status === "open" ? <Button variant="ghost" onClick={() => void setCycleStatus(c, "closed")}>Close</Button>
              : <Button variant="secondary" onClick={() => void setCycleStatus(c, "open")}>Open</Button>) : null) },
        ]} />
      <div className="mb-2 mt-6 flex items-center gap-2">
        <h2 className="text-lg font-semibold">Applications</h2>
        <Select aria-label="Application status" className="ml-auto max-w-[12rem]" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option>
          {Object.keys(TONE).map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
        </Select>
      </div>
      <DataTable caption="Applications" loading={apps.loading} rows={apps.data?.data ?? []} rowKey={(a) => a.id} empty="No applications."
        columns={[
          { key: "no", header: "Application", render: (a) => <button className="font-mono text-xs text-brand hover:underline" onClick={() => setSelected(a)}>{a.application_no}</button> },
          { key: "name", header: "Applicant", render: (a) => <span className="font-medium">{a.first_name} {a.last_name}</span> },
          { key: "level", header: "Level", render: (a) => a.program_level },
          { key: "source", header: "Source", render: (a) => <span className="capitalize">{a.source}</span> },
          { key: "date", header: "Received", render: (a) => formatDate(a.created_at) },
          { key: "status", header: "Status", render: (a) => <Badge tone={TONE[a.status]}>{a.status.replace("_", " ")}</Badge> },
        ]} />
      {selected ? <ApplicationPanel app={selected} onClose={() => setSelected(null)} onChanged={async (a) => { setSelected(a); await apps.reload(); }} /> : null}
      {newCycle ? <NewCycle onClose={() => setNewCycle(false)} onCreated={async () => { setNewCycle(false); await cycles.reload(); }} /> : null}
    </>
  );
}

function ApplicationPanel({ app, onClose, onChanged }: { app: ApplicationRow; onClose: () => void; onChanged: (a: ApplicationRow) => Promise<void> }) {
  const { can, me } = useApp();
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { program_level_id: app.program_level_id, campus_id: app.campus_id, page_size: 200 }), [app.id]);
  const [sectionId, setSectionId] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const ro = !!me.institute?.read_only;
  // One action at a time: a second click while one is in flight could land out of order and
  // leave the panel showing a stale status.
  const [busy, setBusy] = useState(false);
  // Guardians on the application whose email matches an existing guardian. Linking gives that
  // guardian access to this child, so staff confirm each match explicitly.
  const [matches, setMatches] = useState<GuardianMatch[] | null>(null);
  const act = async (action: string, body: object = {}) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await onChanged(await api.post<ApplicationRow>(`/admissions/applications/${app.id}:${action}`, body));
      setMatches(null);
    } catch (e) {
      if (e instanceof ApiError && e.code === "GUARDIAN_MATCH_UNCONFIRMED") {
        setMatches((e.problem.meta?.matches as GuardianMatch[] | undefined) ?? []);
      } else {
        setError(errorText(e));
      }
    } finally {
      setBusy(false);
    }
  };
  const open = ["submitted", "under_review"].includes(app.status);
  return (
    <Dialog open title={`${app.first_name} ${app.last_name} · ${app.application_no}`} onClose={onClose}
      footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      <div className="flex flex-col gap-3 text-sm">
        {error ? <Banner tone="danger">{error}</Banner> : null}
        <dl className="grid grid-cols-2 gap-y-1">
          <dt className="text-text-muted">Status</dt><dd><Badge tone={TONE[app.status]}>{app.status.replace("_", " ")}</Badge></dd>
          <dt className="text-text-muted">Level</dt><dd>{app.program_level}</dd>
          <dt className="text-text-muted">Date of birth</dt><dd>{app.date_of_birth ? formatDate(app.date_of_birth) : "—"}</dd>
          {app.guardians.map((g, i) => (<Fragment key={`g${i}`}><dt className="text-text-muted">Guardian</dt><dd>{g.first_name} {g.last_name} · {g.email} {g.relationship ? `(${g.relationship})` : ""}</dd></Fragment>))}
          {Object.entries(app.form_data).map(([k, v]) => (<Fragment key={`f${k}`}><dt className="text-text-muted">{k.replace("_", " ")}</dt><dd>{String(v)}</dd></Fragment>))}
          {app.offered_section ? (<><dt className="text-text-muted">Offered section</dt><dd>{app.offered_section}</dd></>) : null}
          {app.decision_note ? (<><dt className="text-text-muted">Note</dt><dd>{app.decision_note}</dd></>) : null}
        </dl>
        {app.student_id ? <Link className="text-brand underline" href={`/students/${app.student_id}`}>Open student record</Link> : null}
        {!ro ? (
          <div className="flex flex-col gap-3 border-t border-border pt-3">
            {app.status === "submitted" && can("admissions.application.update") ? <Button variant="secondary" disabled={busy} onClick={() => void act("review")}>Start review</Button> : null}
            {open && can("admissions.application.approve") ? (
              <div className="flex items-end gap-2">
                <div className="flex-1"><Field label="Offer a seat in">{(p) => (
                  <Select {...p} value={sectionId} onChange={(e) => setSectionId(e.target.value)}>
                    <option value="">Choose section…</option>
                    {(sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </Select>)}</Field></div>
                <Button disabled={busy || !sectionId} onClick={() => void act("offer", { section_id: sectionId })}>Offer seat</Button>
              </div>
            ) : null}
            {["offered", "accepted"].includes(app.status) && can("admissions.application.approve") ? (
              matches ? (
                <div className="flex flex-col gap-2">
                  <Banner tone="warning">
                    {matches.length === 1 ? "A guardian's" : "Some guardians'"} email matches an existing guardian. Linking gives
                    them access to this student. Check that it is the same person; otherwise correct the application first.
                  </Banner>
                  <ul className="list-disc pl-5">
                    {matches.map((m) => (
                      <li key={m.guardian_id}>
                        <span className="font-medium">{m.email}</span>: entered as “{m.applicant_entered_name || "—"}”, existing guardian “{m.existing_name}”
                        {m.linked_students ? ` (linked to ${m.linked_students} student${m.linked_students === 1 ? "" : "s"})` : ""}
                      </li>
                    ))}
                  </ul>
                  <div className="flex gap-2">
                    <Button disabled={busy} onClick={() => void act("enroll", { invite_guardians: true, confirm_guardian_ids: matches.map((m) => m.guardian_id) })}>
                      Same person: link and enroll
                    </Button>
                    <Button variant="secondary" disabled={busy} onClick={() => setMatches(null)}>Cancel</Button>
                  </div>
                </div>
              ) : (
                <Button disabled={busy} onClick={() => void act("enroll", { invite_guardians: true })}>Enroll student &amp; invite guardians</Button>
              )
            ) : null}
            {["submitted", "under_review", "offered"].includes(app.status) && can("admissions.application.approve") ? (
              <div className="flex items-end gap-2">
                <div className="flex-1"><Field label="Rejection reason">{(p) => <Input {...p} value={note} onChange={(e) => setNote(e.target.value)} />}</Field></div>
                <Button variant="danger" disabled={busy || !note.trim()} onClick={() => void act("reject", { note })}>Reject</Button>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </Dialog>
  );
}

function NewCycle({ onClose, onCreated }: { onClose: () => void; onCreated: () => Promise<void> }) {
  const { me, campusId } = useApp();
  const years = useLoad(() => api.get<Page<AcademicYear>>("/academics/years"), []);
  const programs = useLoad(() => api.get<Page<Program>>("/academics/programs"), []);
  const today = new Date().toISOString().slice(0, 10);
  const [form, setForm] = useState({ name: "", campus_id: campusId ?? "", opens_on: today, closes_on: "", question: "" });
  const [levels, setLevels] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const current = years.data?.data.find((y) => y.status === "current");
  const submit = async () => {
    try {
      await api.post("/admissions/cycles", {
        name: form.name, academic_year_id: current?.id, campus_id: form.campus_id || null, opens_on: form.opens_on,
        closes_on: form.closes_on, program_level_ids: levels,
        form_fields: form.question ? [{ key: "q1", label: form.question, type: "text", required: false }] : [],
      });
      await onCreated();
    } catch (e) {
      setError(errorText(e));
    }
  };
  return (
    <Dialog open title="New admission cycle" onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!form.name || !form.closes_on || levels.length === 0 || !current} onClick={() => void submit()}>Create</Button></>}>
      <div className="flex max-h-[60vh] flex-col gap-3 overflow-y-auto">
        {error ? <Banner tone="danger">{error}</Banner> : null}
        <Field label="Cycle name">{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
        <Field label="Campus">{(p) => (
          <Select {...p} value={form.campus_id} onChange={(e) => setForm({ ...form, campus_id: e.target.value })}>
            <option value="">Applicant chooses</option>
            {me.campuses?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>)}</Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Opens">{(p) => <Input {...p} type="date" value={form.opens_on} onChange={(e) => setForm({ ...form, opens_on: e.target.value })} />}</Field>
          <Field label="Closes">{(p) => <Input {...p} type="date" value={form.closes_on} onChange={(e) => setForm({ ...form, closes_on: e.target.value })} />}</Field>
        </div>
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Levels open for admission</legend>
          <div className="grid grid-cols-2 gap-1">
            {(programs.data?.data ?? []).flatMap((p) => p.levels.map((l) => (
              <label key={l.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={levels.includes(l.id)} onChange={(e) => setLevels(e.target.checked ? [...levels, l.id] : levels.filter((x) => x !== l.id))} />
                {l.name}
              </label>
            )))}
          </div>
        </fieldset>
        <Field label="Extra question (optional)">{(p) => <Input {...p} placeholder="e.g. Previous school" value={form.question} onChange={(e) => setForm({ ...form, question: e.target.value })} />}</Field>
      </div>
    </Dialog>
  );
}

export default function Admissions() {
  return (
    <Suspense>
      <AdmissionsPage />
    </Suspense>
  );
}
