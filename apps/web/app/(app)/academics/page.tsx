"use client";

import type { AcademicYear, Page, Program, Section, TemplateInfo } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, DataTable, Dialog, Field, Input, PageHeader, Select, Spinner } from "@yadunex/ui";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Academics() {
  const { can, me, campusId, reload: reloadContext } = useApp();
  const programs = useLoad(() => api.get<Page<Program>>("/academics/programs"), []);
  const years = useLoad(() => api.get<Page<AcademicYear>>("/academics/years"), []);
  const [filters, setFilters] = useState({ program_id: "", academic_year_id: "" });
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { ...filters, page_size: 200 }), [filters]);
  const templates = useLoad(
    () => (can("academics.template.configure") ? api.get<Page<TemplateInfo>>("/academics/templates") : Promise.resolve({ data: [] })),
    [],
  );
  const [applying, setApplying] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ program_level_id: "", name: "", capacity: "40", campus_id: "" });

  if (programs.loading || years.loading) return <Spinner />;
  const empty = (programs.data?.data.length ?? 0) === 0;
  const current = years.data?.data.find((y) => y.status === "current" && !y.campus_id);
  // The section's campus: explicit choice, else the active campus filter, else the only campus.
  const needsCampusChoice = (me.campuses?.length ?? 0) > 1 && !campusId;
  const sectionCampus = form.campus_id || campusId || (needsCampusChoice ? "" : me.campuses?.[0]?.id ?? "");
  const sectionYear =
    years.data?.data.find((y) => y.status === "current" && y.campus_id === sectionCampus) ?? current;
  const levels = (programs.data?.data ?? []).flatMap((p) => p.levels.map((l) => ({ ...l, program: p.name })));

  const apply = async (code: string) => {
    setApplying(code);
    setMessage(null);
    try {
      const r = await api.post<{ programs: number; sections: number; subjects: number; academic_year: string }>("/academics/templates:apply", { template: code });
      setMessage({ tone: "success", text: `Created ${r.programs} programs, ${r.subjects} subjects and ${r.sections} sections for ${r.academic_year}. Everything is editable.` });
      await Promise.all([programs.reload(), years.reload(), sections.reload(), reloadContext()]);
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    } finally {
      setApplying(null);
    }
  };

  const createSection = async () => {
    try {
      await api.post("/academics/sections", {
        campus_id: sectionCampus, academic_year_id: sectionYear?.id,
        program_level_id: form.program_level_id, name: form.name, capacity: Number(form.capacity),
      });
      setOpen(false);
      setForm({ program_level_id: "", name: "", capacity: "40", campus_id: "" });
      await sections.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
      setOpen(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Academics"
        subtitle={current ? `Current academic year: ${current.label}` : "No current academic year"}
        actions={
          <div className="flex flex-wrap gap-2">
            <Link className="text-sm text-brand underline" href="/academics/structure">Programs & subjects</Link>
            <Link className="text-sm text-brand underline" href="/academics/calendar">Years & calendar</Link>
            {!empty && can("academics.section.create") && !me.institute?.read_only ? <Button onClick={() => setOpen(true)}>Add section</Button> : null}
          </div>
        }
      />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      {empty ? (
        can("academics.template.configure") ? (
          <>
            <p className="mb-4 text-sm text-text-muted">Start from a template. It creates departments, programs, subjects, the current academic year, sections and a bell schedule — all editable afterwards.</p>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {(templates.data?.data ?? []).map((t) => (
                <Card key={t.code} title={t.label}>
                  <ul className="mb-4 list-disc pl-5 text-sm text-text-muted">
                    {t.programs.map((p) => <li key={p}>{p}</li>)}
                    <li>{t.subjects} subjects</li>
                  </ul>
                  <Button busy={applying === t.code} disabled={applying !== null} onClick={() => void apply(t.code)}>Use this template</Button>
                </Card>
              ))}
            </div>
          </>
        ) : (
          <Banner tone="info">No academic structure yet. Ask your institute administrator to set it up.</Banner>
        )
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-2">
            <Select aria-label="Filter by program" className="max-w-xs" value={filters.program_id} onChange={(e) => setFilters({ ...filters, program_id: e.target.value })}>
              <option value="">All programs</option>
              {(programs.data?.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
            <Select aria-label="Filter by academic year" className="max-w-xs" value={filters.academic_year_id} onChange={(e) => setFilters({ ...filters, academic_year_id: e.target.value })}>
              <option value="">All years</option>
              {(years.data?.data ?? []).map((y) => <option key={y.id} value={y.id}>{y.label}</option>)}
            </Select>
          </div>
          <DataTable
            caption="Sections"
            loading={sections.loading}
            rows={sections.data?.data ?? []}
            rowKey={(s) => s.id}
            empty="No sections you can access."
            columns={[
              { key: "name", header: "Section", render: (s) => <Link className="font-medium text-brand hover:underline" href={`/academics/sections/${s.id}`}>{s.name}</Link> },
              { key: "level", header: "Level", render: (s) => s.program_level },
              { key: "year", header: "Year", render: (s) => s.academic_year },
              { key: "campus", header: "Campus", render: (s) => me.campuses?.find((c) => c.id === s.campus_id)?.name ?? "—" },
              { key: "cap", header: "Capacity", render: (s) => s.capacity },
              { key: "status", header: "", render: (s) => <Badge>{s.status}</Badge> },
            ]}
          />
        </>
      )}
      <Dialog open={open} title="Add section" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.program_level_id || !form.name || !sectionCampus || !sectionYear} onClick={() => void createSection()}>Create</Button></>}>
        <div className="flex flex-col gap-4">
          {!sectionYear ? <Banner tone="warning">Set a current academic year first.</Banner> : null}
          <Field label="Level">{(p) => (
            <Select {...p} value={form.program_level_id} onChange={(e) => setForm({ ...form, program_level_id: e.target.value })}>
              <option value="">Choose…</option>
              {levels.map((l) => <option key={l.id} value={l.id}>{l.program} — {l.name}</option>)}
            </Select>)}</Field>
          {needsCampusChoice ? (
            <Field label="Campus">{(p) => (
              <Select {...p} value={form.campus_id} onChange={(e) => setForm({ ...form, campus_id: e.target.value })}>
                <option value="">Choose…</option>
                {me.campuses?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>)}</Field>
          ) : null}
          <Field label="Section name">{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          <Field label="Capacity">{(p) => <Input {...p} type="number" min={0} value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} />}</Field>
        </div>
      </Dialog>
    </>
  );
}
