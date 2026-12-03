"use client";

import type { MyClass, Page, Section, SectionAttendanceSummary } from "@yadunex/api-client";
import { Badge, Banner, DataTable, EmptyState, Input, PageHeader, Select, StatCard, Tabs } from "@yadunex/ui";
import { CheckCircle2, ClipboardCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { useLoad } from "@/lib/hooks";

const today = () => new Date().toISOString().slice(0, 10);

function AttendancePage() {
  const { can } = useApp();
  const router = useRouter();
  const params = useSearchParams();
  const canTake = can("attendance.record.create");
  const tabs = [
    ...(canTake ? [{ value: "today", label: "Take attendance" }] : []),
    { value: "registers", label: "Registers" },
  ];
  const tab = tabs.some((t) => t.value === params.get("tab")) ? params.get("tab")! : tabs[0]!.value;
  return (
    <>
      <PageHeader title="Attendance" subtitle="Daily registers, corrections and attendance percentages" />
      {tabs.length > 1 ? <Tabs label="Attendance views" tabs={tabs} value={tab} onChange={(v) => router.replace(`/attendance?tab=${v}`)} /> : null}
      {tab === "today" ? <Today /> : <Registers />}
    </>
  );
}

function Today() {
  const [date, setDate] = useState(today());
  const classes = useLoad(() => api.get<{ data: MyClass[] }>("/attendance/my-classes", { date }), [date]);
  const rows = classes.data?.data ?? [];
  const done = rows.filter((r) => r.taken).length;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          Date
          <Input type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value || today())} className="!w-auto" />
        </label>
        {rows.length ? <p className="text-sm text-text-muted">{done} of {rows.length} registers taken</p> : null}
      </div>
      {classes.data && rows.length === 0 ? (
        <EmptyState icon={<ClipboardCheck size={28} />} title="No registers for you on this day">
          Class teachers take daily registers; subject teachers take their lessons when the institute records attendance per period.
        </EmptyState>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((c) => {
            const q = new URLSearchParams({ section_id: c.section_id, date, ...(c.offering_id ? { offering_id: c.offering_id } : {}) });
            return (
              <li key={`${c.section_id}-${c.offering_id ?? "day"}`}>
                <Link href={`/attendance/take?${q}`} className="flex items-center justify-between gap-3 rounded-lg border border-border bg-surface p-4 shadow-xs hover:border-border-strong">
                  <span>
                    <span className="block font-medium">{c.section}{c.subject ? ` · ${c.subject}` : ""}</span>
                    <span className="text-sm text-text-muted">{c.student_count} students</span>
                  </span>
                  {c.taken ? (
                    <Badge tone="success"><CheckCircle2 aria-hidden size={12} /> Taken</Badge>
                  ) : (
                    <Badge tone="warning">To do</Badge>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function Registers() {
  const { can } = useApp();
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }).catch(() => ({ data: [] as Section[] })), []);
  const [sectionId, setSectionId] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const summary = useLoad(
    () => (sectionId ? api.get<SectionAttendanceSummary>(`/attendance/sections/${sectionId}/summary`, { from, to }) : Promise.resolve(null)),
    [sectionId, from, to],
  );
  const s = summary.data;
  const below = s ? s.data.filter((r) => r.percentage !== null && Number(r.percentage) < s.threshold).length : 0;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <Select aria-label="Section" className="!w-auto" value={sectionId} onChange={(e) => setSectionId(e.target.value)}>
          <option value="">Choose a section…</option>
          {(sections.data?.data ?? []).map((x) => (
            <option key={x.id} value={x.id}>{x.name} · {x.academic_year}</option>
          ))}
        </Select>
        <label className="flex flex-col gap-1 text-sm">From<Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="!w-auto" /></label>
        <label className="flex flex-col gap-1 text-sm">To<Input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="!w-auto" /></label>
      </div>
      {summary.error ? <Banner tone="danger">{summary.error.message}</Banner> : null}
      {s ? (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard label="Registers taken" value={s.registers_taken} hint={`${s.from} to ${s.to}`} />
            <StatCard label="Students" value={s.data.length} />
            <StatCard label={`Below ${s.threshold}%`} value={below} hint={below ? "Guardians have been alerted" : "Everyone is above the threshold"} />
          </div>
          <DataTable
            caption={`Attendance for ${s.section.name}`}
            rows={s.data}
            rowKey={(r) => r.student_id}
            searchable
            exportName={can("attendance.record.export") ? `attendance-${s.section.name}-${s.from}-${s.to}` : undefined}
            empty="No students in this section."
            columns={[
              { key: "roll", header: "Roll", sortValue: (r) => Number(r.roll_no) || r.roll_no, csv: (r) => r.roll_no, render: (r) => r.roll_no },
              {
                key: "name", header: "Student", sortValue: (r) => r.name, csv: (r) => r.name,
                render: (r) => <Link className="font-medium text-brand hover:underline" href={`/attendance/students/${r.student_id}`}>{r.name}</Link>,
              },
              { key: "present", header: "Present", sortValue: (r) => r.present, csv: (r) => r.present, render: (r) => r.present },
              { key: "absent", header: "Absent", sortValue: (r) => r.absent, csv: (r) => r.absent, render: (r) => r.absent },
              { key: "late", header: "Late", hideBelow: "sm", sortValue: (r) => r.late, csv: (r) => r.late, render: (r) => r.late },
              { key: "excused", header: "Excused", hideBelow: "md", sortValue: (r) => r.excused, csv: (r) => r.excused, render: (r) => r.excused },
              {
                key: "pct", header: "Attendance", sortValue: (r) => (r.percentage === null ? null : Number(r.percentage)), csv: (r) => r.percentage ?? "",
                render: (r) =>
                  r.percentage === null ? <span className="text-text-muted">—</span> : (
                    <Badge tone={Number(r.percentage) < s.threshold ? "danger" : "success"}>{r.percentage}%</Badge>
                  ),
              },
            ]}
          />
        </>
      ) : (
        <EmptyState title="Choose a section">Percentages for the academic year so far, or for the dates you pick.</EmptyState>
      )}
    </div>
  );
}

export default function Attendance() {
  return (
    <Suspense>
      <AttendancePage />
    </Suspense>
  );
}
