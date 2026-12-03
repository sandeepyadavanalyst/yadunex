"use client";

import type { StudentAttendanceSummary } from "@yadunex/api-client";
import { Badge, Banner, Card, ColumnChart, DataTable, PageHeader, PageSkeleton, StatCard, formatDate } from "@yadunex/ui";
import { useParams } from "next/navigation";
import { usePageCrumb } from "@/lib/context";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

const TONE = { absent: "danger", late: "warning", excused: "info", present: "success" } as const;

export default function StudentAttendance() {
  const { id } = useParams<{ id: string }>();
  const s = useLoad(() => api.get<StudentAttendanceSummary>(`/attendance/students/${id}/summary`), [id]);
  usePageCrumb(s.data?.student.name);
  if (s.error) return <Banner tone="danger">{s.error.status === 404 ? "Not found." : s.error.message}</Banner>;
  if (!s.data) return <PageSkeleton rows={4} />;
  const d = s.data;
  const pct = d.totals.percentage === null ? null : Number(d.totals.percentage);
  return (
    <>
      <PageHeader title={d.student.name} subtitle={`Attendance ${formatDate(d.from)} – ${formatDate(d.to)}`} />
      {pct !== null && pct < d.threshold ? (
        <div className="mb-4"><Banner tone="warning">Attendance is below the required {d.threshold}%.</Banner></div>
      ) : null}
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Attendance" value={pct === null ? "—" : `${d.totals.percentage}%`} hint={`Required: ${d.threshold}%`} />
        <StatCard label="Present" value={d.totals.present} />
        <StatCard label="Absent" value={d.totals.absent} />
        <StatCard label="Late / excused" value={`${d.totals.late} / ${d.totals.excused}`} />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <ColumnChart
            title="Attendance by month"
            description="Percentage of recorded sessions attended"
            valueLabel="Attendance (%)"
            max={100}
            data={d.monthly.map((m) => ({ label: new Date(`${m.month}-01T00:00:00`).toLocaleDateString(undefined, { month: "short" }), value: Number(m.percentage ?? 0) }))}
          />
        </Card>
        <Card title="Recent absences and late arrivals">
          <DataTable
            caption="Recent absences"
            rows={d.recent}
            rowKey={(r) => `${r.date}-${r.subject ?? ""}-${r.status}`}
            empty="No absences. 🎉"
            columns={[
              { key: "date", header: "Date", render: (r) => formatDate(r.date) },
              { key: "status", header: "Status", render: (r) => <Badge tone={TONE[r.status]}>{r.status}</Badge> },
              { key: "subject", header: "Lesson", hideBelow: "sm", render: (r) => r.subject ?? "Whole day" },
              { key: "note", header: "Note", hideBelow: "md", render: (r) => r.note || "—" },
            ]}
          />
        </Card>
      </div>
    </>
  );
}
