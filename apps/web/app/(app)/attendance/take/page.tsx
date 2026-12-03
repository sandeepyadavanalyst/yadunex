"use client";

import type { AttendanceOpResult, AttendanceRegister, AttendanceStatus } from "@yadunex/api-client";
import { Banner, Button, Card, EmptyState, Field, PageHeader, PageSkeleton, Textarea, useToast } from "@yadunex/ui";
import { CheckCheck } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { usePageCrumb } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const STATUSES: { value: AttendanceStatus; label: string; short: string; tone: string }[] = [
  { value: "present", label: "Present", short: "P", tone: "bg-success text-surface" },
  { value: "absent", label: "Absent", short: "A", tone: "bg-danger text-on-danger" },
  { value: "late", label: "Late", short: "L", tone: "bg-warning text-surface" },
  { value: "excused", label: "Excused", short: "E", tone: "bg-info text-surface" },
];

function newId() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
}

function TakeRegister() {
  const params = useSearchParams();
  const toast = useToast();
  const sectionId = params.get("section_id") ?? "";
  const date = params.get("date") ?? new Date().toISOString().slice(0, 10);
  const offeringId = params.get("offering_id");
  const reg = useLoad(
    () => api.get<AttendanceRegister>("/attendance/register", { section_id: sectionId, date, offering_id: offeringId ?? undefined }),
    [sectionId, date, offeringId],
  );
  usePageCrumb(reg.data ? `${reg.data.section.name} · ${date}` : null);
  const [marks, setMarks] = useState<Record<string, AttendanceStatus>>({});
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState<AttendanceOpResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!reg.data) return;
    const m: Record<string, AttendanceStatus> = {};
    for (const s of reg.data.students) if (s.status) m[s.student_id] = s.status;
    setMarks(m);
  }, [reg.data]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { present: 0, absent: 0, late: 0, excused: 0 };
    for (const v of Object.values(marks)) c[v] = (c[v] ?? 0) + 1;
    return c;
  }, [marks]);

  if (reg.error) return <Banner tone="danger">{reg.error.status === 404 ? "Register not found." : reg.error.message}</Banner>;
  if (!reg.data) return <PageSkeleton rows={8} />;
  const r = reg.data;
  const unmarked = r.students.filter((s) => !marks[s.student_id]).length;

  async function save(force = false) {
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<{ results: AttendanceOpResult[] }>("/attendance/sync", {
        ops: [
          {
            op_id: newId(),
            section_id: sectionId,
            offering_id: offeringId,
            date,
            marks: Object.entries(marks).map(([student_id, status]) => ({ student_id, status })),
            base_version: r.version,
            force,
            reason: r.needs_reason ? reason : "",
          },
        ],
      });
      const out = res.results[0]!;
      if (out.status === "applied") {
        setConflict(null);
        toast.success("Register saved", `${Object.keys(marks).length} students recorded`);
        await reg.reload();
      } else if (out.status === "conflict") {
        setConflict(out);
      } else {
        setError(out.message ?? "The register couldn't be saved.");
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const name = (id: string) => r.students.find((s) => s.student_id === id)?.name ?? id;
  return (
    <>
      <PageHeader
        title={`${r.section.name}${r.offering_id ? " · lesson" : ""}`}
        subtitle={`${new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })} · ${r.section.academic_year}`}
        actions={<Link className="self-center text-sm text-brand hover:underline" href="/attendance">Back to today</Link>}
      />
      {!r.can_mark ? <div className="mb-4"><Banner tone="info">This register is read-only for you.</Banner></div> : null}
      {error ? <div className="mb-4"><Banner tone="danger">{error}</Banner></div> : null}
      {conflict ? (
        <div className="mb-4">
          <Banner tone="warning">
            <p className="font-medium">Someone else changed {conflict.conflicts!.length} mark(s) while you were working.</p>
            <ul className="mt-1 list-disc pl-5">
              {conflict.conflicts!.map((c) => (
                <li key={c.student_id}>{name(c.student_id)}: now <strong>{c.server_status}</strong>, you chose <strong>{c.client_status}</strong></li>
              ))}
            </ul>
            <div className="mt-2 flex gap-2">
              <Button variant="secondary" onClick={() => { setConflict(null); void reg.reload(); }}>Use their changes</Button>
              <Button onClick={() => void save(true)} busy={busy}>Keep mine</Button>
            </div>
          </Banner>
        </div>
      ) : null}
      {r.students.length === 0 ? (
        <EmptyState title="No students in this section on this date" />
      ) : (
        <Card
          title={`${r.students.length} student${r.students.length === 1 ? "" : "s"}`}
          actions={
            r.can_mark ? (
              <Button variant="secondary" onClick={() => setMarks(Object.fromEntries(r.students.map((s) => [s.student_id, marks[s.student_id] ?? "present"])))}>
                <CheckCheck aria-hidden size={16} /> Everyone else present
              </Button>
            ) : null
          }
        >
          <p className="mb-3 text-sm text-text-muted" aria-live="polite">
            {counts.present} present · {counts.absent} absent · {counts.late} late · {counts.excused} excused{unmarked ? ` · ${unmarked} not marked` : ""}
          </p>
          <ul className="divide-y divide-border">
            {r.students.map((s) => (
              <li key={s.student_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span className="min-w-0">
                  <span className="mr-2 inline-block w-8 text-right tabular-nums text-text-muted">{s.roll_no}</span>
                  <span className="font-medium">{s.name}</span>
                </span>
                <span role="radiogroup" aria-label={`Attendance for ${s.name}`} className="flex gap-1">
                  {STATUSES.map((st) => {
                    const on = marks[s.student_id] === st.value;
                    return (
                      <button
                        key={st.value}
                        type="button"
                        role="radio"
                        aria-checked={on}
                        aria-label={st.label}
                        title={st.label}
                        disabled={!r.can_mark}
                        onClick={() => setMarks({ ...marks, [s.student_id]: st.value })}
                        className={`size-9 rounded-md border text-sm font-semibold disabled:opacity-50 ${on ? `${st.tone} border-transparent` : "border-border bg-surface text-text-muted hover:bg-surface-sunken"}`}
                      >
                        {st.short}
                      </button>
                    );
                  })}
                </span>
              </li>
            ))}
          </ul>
          {r.can_mark ? (
            <div className="mt-4 flex flex-col gap-3 border-t border-border pt-4">
              {r.needs_reason ? (
                <Field label="Reason for correcting a closed register" hint="Corrections after the edit window are recorded in the audit log.">
                  {(p) => <Textarea {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}
                </Field>
              ) : null}
              <div className="flex items-center gap-3">
                <Button busy={busy} disabled={Object.keys(marks).length === 0 || (r.needs_reason && !reason.trim())} onClick={() => void save()}>
                  {r.taken ? "Save changes" : "Save register"}
                </Button>
                {unmarked ? <span className="text-sm text-text-muted">{unmarked} not marked yet</span> : null}
              </div>
            </div>
          ) : null}
        </Card>
      )}
    </>
  );
}

export default function Take() {
  return (
    <Suspense>
      <TakeRegister />
    </Suspense>
  );
}
