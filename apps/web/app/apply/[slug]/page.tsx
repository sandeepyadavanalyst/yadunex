"use client";

import type { PublicAdmissions } from "@yadunex/api-client";
import { Banner, Button, Card, Field, Input, Select, Spinner, brandVariables, DraftStatus, useDraft } from "@yadunex/ui";
import { useParams } from "next/navigation";
import { type CSSProperties, type FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

/** Public admission form: no account needed. The institute comes from the URL; the server re-validates
 *  the cycle and the level, and never trusts a tenant id from the browser. */
export default function Apply() {
  const { slug } = useParams<{ slug: string }>();
  const [page, setPage] = useState<PublicAdmissions | null>(null);
  const [missing, setMissing] = useState(false);
  const [cycleId, setCycleId] = useState("");
  // Drafts survive an accidental reload or a dropped connection; sessionStorage, so not kept on a shared PC.
  const formDraft = useDraft<Record<string, string>>(`apply.${slug}.form`, { relationship: "mother" });
  const answersDraft = useDraft<Record<string, string>>(`apply.${slug}.answers`, {});
  const form = formDraft.value;
  const setForm = formDraft.setValue;
  const answers = answersDraft.value;
  const setAnswers = answersDraft.setValue;
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<PublicAdmissions>(`/public/admissions/${slug}`).then((p) => {
      setPage(p);
      setCycleId(p.cycles[0]?.id ?? "");
    }).catch(() => setMissing(true));
  }, [slug]);

  if (missing) return <main className="p-8"><Banner tone="warning">Admissions are not open for this institute.</Banner></main>;
  if (!page) return <main className="flex min-h-screen items-center justify-center"><Spinner /></main>;
  const cycle = page.cycles.find((c) => c.id === cycleId);
  const set = (k: string, v: string) => setForm({ ...form, [k]: v });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!cycle) return;
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<{ application_no: string }>(`/public/admissions/${slug}/cycles/${cycle.id}/applications`, {
        program_level_id: form.program_level_id, campus_id: cycle.campus_id ?? form.campus_id,
        first_name: form.first_name, last_name: form.last_name ?? "", date_of_birth: form.date_of_birth || null,
        guardians: [{ first_name: form.guardian_first_name, last_name: form.guardian_last_name ?? "",
          email: form.guardian_email, phone: form.guardian_phone ?? "", relationship: form.relationship }],
        form_data: answers,
      });
      formDraft.clear();
      answersDraft.clear();
      setDone(r.application_no);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main style={brandVariables(page.institute.branding.primary_color) as CSSProperties} className="mx-auto max-w-2xl p-6">
      <p className="text-sm font-semibold tracking-widest text-brand">{page.institute.name.toUpperCase()}</p>
      <h1 className="mb-6 mt-1 text-2xl font-semibold">Apply for admission</h1>
      {done ? (
        <Banner tone="success">Thank you! Your application number is <strong>{done}</strong>. We will contact you by email.</Banner>
      ) : page.cycles.length === 0 ? (
        <Banner tone="info">There are no open admission cycles right now.</Banner>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4">
          <DraftStatus
            savedAt={formDraft.savedAt ?? answersDraft.savedAt}
            restored={formDraft.restored || answersDraft.restored}
            onDiscard={() => {
              formDraft.clear();
              answersDraft.clear();
              setForm({ relationship: "mother" });
              setAnswers({});
            }}
          />
          {error ? <Banner tone="danger">{error}</Banner> : null}
          {page.cycles.length > 1 ? (
            <Field label="Admission cycle">{(p) => (
              <Select {...p} value={cycleId} onChange={(e) => setCycleId(e.target.value)}>
                {page.cycles.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>)}</Field>
          ) : <p className="text-sm text-text-muted">{cycle?.name} · applications close {cycle?.closes_on}</p>}
          <Card title="Student">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Applying for">{(p) => (
                <Select {...p} required value={form.program_level_id ?? ""} onChange={(e) => set("program_level_id", e.target.value)}>
                  <option value="">Choose…</option>
                  {cycle?.levels.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
                </Select>)}</Field>
              {!cycle?.campus_id ? (
                <Field label="Campus">{(p) => (
                  <Select {...p} required value={form.campus_id ?? ""} onChange={(e) => set("campus_id", e.target.value)}>
                    <option value="">Choose…</option>
                    {page.campuses.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </Select>)}</Field>
              ) : null}
              <Field label="Student first name">{(p) => <Input {...p} required value={form.first_name ?? ""} onChange={(e) => set("first_name", e.target.value)} />}</Field>
              <Field label="Student last name">{(p) => <Input {...p} value={form.last_name ?? ""} onChange={(e) => set("last_name", e.target.value)} />}</Field>
              <Field label="Date of birth">{(p) => <Input {...p} type="date" value={form.date_of_birth ?? ""} onChange={(e) => set("date_of_birth", e.target.value)} />}</Field>
            </div>
          </Card>
          <Card title="Parent / guardian">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Guardian first name">{(p) => <Input {...p} required value={form.guardian_first_name ?? ""} onChange={(e) => set("guardian_first_name", e.target.value)} />}</Field>
              <Field label="Guardian last name">{(p) => <Input {...p} value={form.guardian_last_name ?? ""} onChange={(e) => set("guardian_last_name", e.target.value)} />}</Field>
              <Field label="Guardian email">{(p) => <Input {...p} type="email" required value={form.guardian_email ?? ""} onChange={(e) => set("guardian_email", e.target.value)} />}</Field>
              <Field label="Guardian phone">{(p) => <Input {...p} value={form.guardian_phone ?? ""} onChange={(e) => set("guardian_phone", e.target.value)} />}</Field>
              <Field label="Relationship">{(p) => (
                <Select {...p} value={form.relationship} onChange={(e) => set("relationship", e.target.value)}>
                  {["mother", "father", "legal_guardian", "grandparent", "other"].map((r) => <option key={r} value={r}>{r.replace("_", " ")}</option>)}
                </Select>)}</Field>
            </div>
          </Card>
          {cycle?.form_fields.length ? (
            <Card title="Additional questions">
              <div className="flex flex-col gap-3">
                {cycle.form_fields.map((q) => (
                  <Field key={q.key} label={q.label + (q.required ? " *" : "")}>{(p) => (
                    q.type === "choice" && q.options?.length ? (
                      <Select {...p} required={q.required} value={answers[q.key] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })}>
                        <option value="">Choose…</option>
                        {q.options.map((o) => <option key={o}>{o}</option>)}
                      </Select>
                    ) : (
                      <Input {...p} required={q.required} type={q.type === "date" ? "date" : "text"} value={answers[q.key] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })} />
                    ))}</Field>
                ))}
              </div>
            </Card>
          ) : null}
          <div><Button type="submit" busy={busy}>Submit application</Button></div>
        </form>
      )}
    </main>
  );
}
