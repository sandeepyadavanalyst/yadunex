"use client";

import type { Page, Section, StudentRow } from "@yadunex/api-client";
import { Banner, Button, Card, Field, PageHeader, Select } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";

export default function Promotion() {
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }), []);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [graduate, setGraduate] = useState(false);
  const [detain, setDetain] = useState<string[]>([]);
  const students = useLoad(() => (from ? api.get<Page<StudentRow>>("/students/students", { section_id: from, page_size: 200 }) : Promise.resolve({ data: [] as StudentRow[] })), [from]);
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const src = sections.data?.data.find((s) => s.id === from);
  const run = async () => {
    try {
      const r = await api.post<{ promoted: number; detained: number; graduated: number }>("/students/promotions", { from_section_id: from, to_section_id: graduate ? null : to, detain_student_ids: detain, graduate });
      setMessage({ tone: "success", text: `Promoted ${r.promoted}, graduated ${r.graduated}, detained ${r.detained}.` });
      setDetain([]);
      await students.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };
  return (
    <>
      <PageHeader title="Promotion" subtitle="Move a section's students into next year's section. Detained students stay behind." />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <Card>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <Field label="From section">{(p) => (
            <Select {...p} value={from} onChange={(e) => { setFrom(e.target.value); setDetain([]); }}>
              <option value="">Choose…</option>
              {(sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name} ({s.academic_year})</option>)}
            </Select>)}</Field>
          <Field label="To section (next year)">{(p) => (
            <Select {...p} disabled={graduate} value={to} onChange={(e) => setTo(e.target.value)}>
              <option value="">Choose…</option>
              {(sections.data?.data ?? []).filter((s) => src && s.academic_year !== src.academic_year).map((s) => <option key={s.id} value={s.id}>{s.name} ({s.academic_year})</option>)}
            </Select>)}</Field>
          <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={graduate} onChange={(e) => setGraduate(e.target.checked)} /> Graduate instead (final year)</label>
        </div>
        {from ? (
          <fieldset className="mt-4">
            <legend className="mb-1 text-sm font-medium">Tick students to detain</legend>
            <div className="grid grid-cols-1 gap-1 sm:grid-cols-2 lg:grid-cols-3">
              {(students.data?.data ?? []).map((s) => (
                <label key={s.id} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={detain.includes(s.id)} onChange={(e) => setDetain(e.target.checked ? [...detain, s.id] : detain.filter((x) => x !== s.id))} />
                  {s.profile.display_name} <span className="text-text-muted">({s.admission_no})</span>
                </label>
              ))}
            </div>
          </fieldset>
        ) : null}
        <div className="mt-4"><Button disabled={!from || (!graduate && !to)} onClick={() => void run()}>{graduate ? "Graduate section" : "Promote section"}</Button></div>
      </Card>
    </>
  );
}
