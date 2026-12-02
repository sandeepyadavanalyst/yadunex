"use client";

import type { AcademicYear, BellSchedule, Lesson, Offering, Page, Section, TimetableVersion } from "@yadunex/api-client";
import { ApiError } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, Dialog, Field, Input, PageHeader, Select, Spinner } from "@yadunex/ui";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const DAYS = ["", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
type Cell = { offering_id: string };
type Conflict = { day_of_week: number; period_id: string; message: string };

export default function Timetable() {
  const { can, me } = useApp();
  const editor = can("timetable.timetable.update");
  const versions = useLoad(() => api.get<Page<TimetableVersion>>("/timetable/versions", { page_size: 100 }), []);
  const mine = useLoad(() => api.get<Page<Lesson>>("/timetable/me"), []);
  const [versionId, setVersionId] = useState("");
  const version = versions.data?.data.find((v) => v.id === versionId) ?? versions.data?.data[0];

  if (versions.loading && !versions.data) return <Spinner />; // first load only: keep the editor mounted on refresh
  return (
    <>
      <PageHeader title="Timetable" actions={editor ? <NewVersion onCreated={async (id) => { await versions.reload(); setVersionId(id); }} /> : null} />
      {(mine.data?.data.length ?? 0) > 0 ? <MyLessons lessons={mine.data!.data} /> : null}
      {(versions.data?.data.length ?? 0) === 0 ? (
        <Banner tone="info">{editor ? "No timetable yet. Create one to start scheduling." : "No timetable has been shared with you yet."}</Banner>
      ) : version ? (
        <Editor key={version.id} version={version} versions={versions.data!.data} onSelect={setVersionId}
          onChanged={() => void Promise.all([versions.reload(), mine.reload()])} editable={editor && version.status === "draft" && !me.institute?.read_only}
          canPublish={can("timetable.timetable.publish") && !me.institute?.read_only} canCopy={editor && !me.institute?.read_only} />
      ) : null}
    </>
  );
}

function MyLessons({ lessons }: { lessons: Lesson[] }) {
  const days = [...new Set(lessons.map((l) => l.day_of_week))].sort();
  return (
    <Card title="My week">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {days.map((d) => (
          <div key={d}>
            <p className="mb-1 text-sm font-semibold">{DAYS[d]}</p>
            <ul className="flex flex-col gap-1 text-sm">
              {lessons.filter((l) => l.day_of_week === d).map((l) => (
                <li key={l.id} className="rounded-md bg-info-soft px-2 py-1 text-info">
                  <span className="tabular-nums">{l.start_time}</span> {l.subject} · {l.section}{l.room ? ` · ${l.room}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Card>
  );
}

function NewVersion({ onCreated }: { onCreated: (id: string) => Promise<void> }) {
  const { me, campusId } = useApp();
  const [open, setOpen] = useState(false);
  const years = useLoad(() => api.get<Page<AcademicYear>>("/academics/years"), []);
  const bells = useLoad(() => api.get<Page<BellSchedule>>("/timetable/bell-schedules"), []);
  const [form, setForm] = useState({ name: "", campus_id: campusId ?? "", period_template_id: "" });
  const [error, setError] = useState<string | null>(null);
  const campus = form.campus_id || me.campuses?.[0]?.id || "";
  const current = years.data?.data.find((y) => y.status === "current" && (!y.campus_id || y.campus_id === campus));
  const create = async () => {
    try {
      const v = await api.post<TimetableVersion>("/timetable/versions", { campus_id: campus, academic_year_id: current?.id, period_template_id: form.period_template_id, name: form.name });
      setOpen(false);
      await onCreated(v.id);
    } catch (e) {
      setError(errorText(e));
    }
  };
  return (
    <>
      <Button onClick={() => setOpen(true)}>New timetable</Button>
      <Dialog open={open} title="New timetable" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.name || !form.period_template_id || !current} onClick={() => void create()}>Create draft</Button></>}>
        <div className="flex flex-col gap-3">
          {error ? <Banner tone="danger">{error}</Banner> : null}
          {!current ? <Banner tone="warning">There is no current academic year for this campus.</Banner> : null}
          <Field label="Name">{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          {(me.campuses?.length ?? 0) > 1 ? (
            <Field label="Campus">{(p) => (
              <Select {...p} value={campus} onChange={(e) => setForm({ ...form, campus_id: e.target.value, period_template_id: "" })}>
                {me.campuses?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>)}</Field>
          ) : null}
          <Field label="Bell schedule">{(p) => (
            <Select {...p} value={form.period_template_id} onChange={(e) => setForm({ ...form, period_template_id: e.target.value })}>
              <option value="">Choose…</option>
              {(bells.data?.data ?? []).filter((b) => b.campus_id === campus).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </Select>)}</Field>
        </div>
      </Dialog>
    </>
  );
}

function Editor({ version, versions, onSelect, onChanged, editable, canPublish, canCopy }: {
  version: TimetableVersion; versions: TimetableVersion[]; onSelect: (id: string) => void; onChanged: () => void;
  editable: boolean; canPublish: boolean; canCopy: boolean;
}) {
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { academic_year_id: version.academic_year_id, campus_id: version.campus_id, page_size: 200 }), [version.id]);
  const [sectionId, setSectionId] = useState("");
  const section = sectionId || sections.data?.data[0]?.id || "";
  // Each result is tagged with the section it was loaded for: the grid is only shown when both match the
  // selected section, so a stale subject list can never be edited (not even for the one render before reload).
  const offerings = useLoad(async () => ({ for: section, data: section ? (await api.get<Page<Offering>>(`/academics/sections/${section}/offerings`)).data : [] as Offering[] }), [section]);
  const lessons = useLoad(async () => ({ for: section, data: section ? (await api.get<Page<Lesson>>(`/timetable/versions/${version.id}/slots`, { section_id: section })).data : [] as Lesson[] }), [section, version.id]);
  const ready = !offerings.loading && !lessons.loading && offerings.data?.for === section && lessons.data?.for === section;
  const [cells, setCells] = useState<Record<string, Cell>>({});
  const [conflicts, setConflicts] = useState<Conflict[]>([]);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const periods = version.period_template.periods;
  const days = version.period_template.working_days;

  useEffect(() => {
    const next: Record<string, Cell> = {};
    for (const l of lessons.data?.data ?? []) next[`${l.day_of_week}:${l.period_id}`] = { offering_id: l.offering_id };
    setCells(next);
    setConflicts([]);
  }, [lessons.data]);

  const conflictAt = useMemo(() => {
    const m = new Map<string, string>();
    for (const c of conflicts) m.set(`${c.day_of_week}:${c.period_id}`, c.message);
    return m;
  }, [conflicts]);

  const save = async () => {
    setBusy(true);
    setMessage(null);
    setConflicts([]);
    const slots = Object.entries(cells).filter(([, c]) => c.offering_id).map(([k, c]) => {
      const [d, p] = k.split(":");
      return { day_of_week: Number(d), period_id: p, section_id: section, offering_id: c.offering_id };
    });
    try {
      const r = await api.put<{ saved: number }>(`/timetable/versions/${version.id}/slots`, { replace_section_ids: [section], slots });
      setMessage({ tone: "success", text: `Saved ${r.saved} lessons.` });
      await lessons.reload();
    } catch (e) {
      if (e instanceof ApiError && Array.isArray(e.problem.meta?.conflicts)) setConflicts(e.problem.meta.conflicts as Conflict[]);
      setMessage({ tone: "danger", text: errorText(e) });
    } finally {
      setBusy(false);
    }
  };

  const command = async (cmd: "publish" | "copy") => {
    try {
      const v = await api.post<TimetableVersion>(`/timetable/versions/${version.id}:${cmd}`, cmd === "copy" ? { name: `${version.name} (draft)` } : {});
      setMessage({ tone: "success", text: cmd === "publish" ? "Published. Teachers can now see it." : "Draft copy created." });
      onChanged();
      if (cmd === "copy") onSelect(v.id);
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };

  return (
    <div className="mt-4 flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Timetable version" className="!w-auto" value={version.id} onChange={(e) => onSelect(e.target.value)}>
          {versions.map((v) => <option key={v.id} value={v.id}>{v.name} ({v.status})</option>)}
        </Select>
        <Badge tone={version.status === "published" ? "success" : version.status === "draft" ? "info" : "neutral"}>{version.status}</Badge>
        <Select aria-label="Section" className="!w-auto" value={section} onChange={(e) => setSectionId(e.target.value)}>
          {(sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
        <div className="ml-auto flex gap-2">
          {editable ? <Button busy={busy} onClick={() => void save()}>Save section</Button> : null}
          {version.status === "draft" && canPublish ? <Button variant="secondary" onClick={() => void command("publish")}>Publish</Button> : null}
          {version.status !== "draft" && canCopy ? <Button variant="secondary" onClick={() => void command("copy")}>Copy to new draft</Button> : null}
        </div>
      </div>
      {message ? <Banner tone={message.tone}>{message.text}</Banner> : null}
      {conflicts.length ? (
        <Banner tone="danger">
          <ul className="list-disc pl-5">{conflicts.map((c, i) => <li key={i}>{DAYS[c.day_of_week] ?? ""} {periods.find((p) => p.id === c.period_id)?.name ?? ""}: {c.message}</li>)}</ul>
        </Banner>
      ) : null}
      {!ready ? (
        // Never show a grid whose subject lists belong to the previously selected section.
        <div className="flex items-center justify-center gap-2 rounded-lg border border-border bg-surface p-10 text-sm text-text-muted"><Spinner /> Loading…</div>
      ) : (
      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full border-collapse text-sm">
          <caption className="sr-only">Weekly timetable</caption>
          <thead className="bg-surface-sunken text-text-muted">
            <tr>
              <th scope="col" className="w-32 px-3 py-2 text-left font-medium">Period</th>
              {days.map((d) => <th key={d} scope="col" className="px-2 py-2 text-left font-medium">{DAYS[d]}</th>)}
            </tr>
          </thead>
          <tbody>
            {periods.map((p) => (
              <tr key={p.id} className={`border-t border-border ${p.is_break ? "bg-surface-sunken text-text-muted" : ""}`}>
                <th scope="row" className="px-3 py-2 text-left font-normal">
                  <span className="font-medium">{p.name}</span>
                  <span className="block text-xs tabular-nums text-text-muted">{p.start_time.slice(0, 5)}–{p.end_time.slice(0, 5)}</span>
                </th>
                {days.map((d) => {
                  const key = `${d}:${p.id}`;
                  if (p.is_break) return <td key={key} className="px-2 py-2 text-xs">—</td>;
                  const conflict = conflictAt.get(key);
                  const value = cells[key]?.offering_id ?? "";
                  const label = offerings.data?.data.find((o) => o.id === value)?.subject.name;
                  return (
                    <td key={key} className={`px-1 py-1 ${conflict ? "bg-danger-soft" : ""}`} title={conflict}>
                      {editable ? (
                        <Select aria-label={`${DAYS[d]} ${p.name}`} className="!px-1.5 !py-1 text-xs" value={value}
                          onChange={(e) => setCells({ ...cells, [key]: { offering_id: e.target.value } })}>
                          <option value="">—</option>
                          {(offerings.data?.data ?? []).map((o) => <option key={o.id} value={o.id}>{o.subject.name}</option>)}
                        </Select>
                      ) : <span className="px-1 text-xs">{label ?? ""}</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      )}
    </div>
  );
}
