"use client";

import type { StaffDayRow } from "@yadunex/api-client";
import { Badge, Button, Card, DataTable, Input, PageHeader, Select, Tabs, formatDate, useToast } from "@yadunex/ui";
import { LogIn, LogOut } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

interface Mine {
  today: { status: string; check_in: string | null; check_out: string | null } | null;
  data: { date: string; status: string; check_in: string | null; check_out: string | null; source: string }[];
}
const time = (iso: string | null) => (iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "—");
const TONE: Record<string, "success" | "danger" | "warning" | "info"> = { present: "success", absent: "danger", half_day: "warning", on_leave: "info" };

function HrAttendance() {
  const { can } = useApp();
  const router = useRouter();
  const params = useSearchParams();
  const tabs = [
    ...(can("hr_attendance.checkin.create") ? [{ value: "me", label: "My attendance" }] : []),
    ...(can("hr_attendance.record.view") ? [{ value: "day", label: "Day register" }] : []),
  ];
  const tab = tabs.some((t) => t.value === params.get("tab")) ? params.get("tab")! : tabs[0]?.value ?? "me";
  return (
    <>
      <PageHeader title="Staff attendance" />
      {tabs.length > 1 ? <Tabs label="Staff attendance views" tabs={tabs} value={tab} onChange={(v) => router.replace(`/hr/attendance?tab=${v}`)} /> : null}
      {tab === "me" ? <MyAttendance /> : <DayRegister />}
    </>
  );
}

function MyAttendance() {
  const toast = useToast();
  const mine = useLoad(() => api.get<Mine>("/hr/attendance/me"), []);
  const t = mine.data?.today;
  async function check(direction: "in" | "out") {
    try {
      await api.post(`/hr/attendance:check-${direction}`);
      toast.success(direction === "in" ? "Checked in" : "Checked out");
      await mine.reload();
    } catch (e) {
      toast.error("Couldn't record that", errorText(e));
    }
  }
  return (
    <div className="flex flex-col gap-6">
      <Card title="Today">
        <div className="flex flex-wrap items-center gap-4">
          <p className="text-sm">In: <strong>{time(t?.check_in ?? null)}</strong> · Out: <strong>{time(t?.check_out ?? null)}</strong></p>
          {!t?.check_in ? <Button onClick={() => void check("in")}><LogIn aria-hidden size={16} /> Check in</Button> : null}
          {t?.check_in && !t.check_out ? <Button variant="secondary" onClick={() => void check("out")}><LogOut aria-hidden size={16} /> Check out</Button> : null}
        </div>
      </Card>
      <DataTable
        caption="This month"
        loading={mine.loading}
        rows={mine.data?.data ?? []}
        rowKey={(r) => r.date}
        empty="No attendance recorded this month."
        columns={[
          { key: "date", header: "Date", render: (r) => formatDate(r.date) },
          { key: "status", header: "Status", render: (r) => <Badge tone={TONE[r.status]}>{r.status.replace("_", " ")}</Badge> },
          { key: "in", header: "In", render: (r) => time(r.check_in) },
          { key: "out", header: "Out", render: (r) => time(r.check_out) },
          { key: "src", header: "Recorded by", hideBelow: "sm", render: (r) => (r.source === "admin" ? "Office" : "You") },
        ]}
      />
    </div>
  );
}

function DayRegister() {
  const toast = useToast();
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const reg = useLoad(() => api.get<{ date: string; can_manage: boolean; data: StaffDayRow[] }>("/hr/attendance/day", { date }), [date]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  useEffect(() => setEdits({}), [reg.data]);
  async function save() {
    try {
      await api.post("/hr/attendance/day", { date, marks: Object.entries(edits).map(([membership_id, status]) => ({ membership_id, status })) });
      toast.success("Register saved");
      await reg.reload();
    } catch (e) {
      toast.error("Couldn't save", errorText(e));
    }
  }
  const manage = reg.data?.can_manage;
  return (
    <DataTable
      caption="Staff day register"
      loading={reg.loading}
      rows={reg.data?.data ?? []}
      rowKey={(r) => r.membership_id}
      searchable
      exportName={`staff-attendance-${date}`}
      empty="No staff in your scope."
      toolbar={<Input aria-label="Date" type="date" className="!w-auto" value={date} onChange={(e) => setDate(e.target.value)} />}
      actions={manage && Object.keys(edits).length ? <Button onClick={() => void save()}>Save {Object.keys(edits).length} change(s)</Button> : null}
      columns={[
        { key: "name", header: "Name", sortValue: (r) => r.name, csv: (r) => r.name, render: (r) => <span className="font-medium">{r.name}</span> },
        { key: "type", header: "Role", hideBelow: "sm", csv: (r) => r.member_type, render: (r) => <span className="capitalize">{r.member_type}</span> },
        { key: "in", header: "In", csv: (r) => r.check_in ?? "", render: (r) => time(r.check_in) },
        { key: "out", header: "Out", hideBelow: "sm", csv: (r) => r.check_out ?? "", render: (r) => time(r.check_out) },
        {
          key: "status", header: "Status", csv: (r) => r.status ?? "",
          render: (r) =>
            manage && !r.on_leave ? (
              <Select aria-label={`Status for ${r.name}`} className="!w-auto" value={edits[r.membership_id] ?? r.status ?? ""} onChange={(e) => setEdits({ ...edits, [r.membership_id]: e.target.value })}>
                <option value="" disabled>Not marked</option>
                <option value="present">Present</option>
                <option value="absent">Absent</option>
                <option value="half_day">Half day</option>
              </Select>
            ) : r.status ? <Badge tone={TONE[r.status]}>{r.status.replace("_", " ")}</Badge> : <span className="text-text-muted">Not marked</span>,
        },
      ]}
    />
  );
}

export default function Page() {
  return (
    <Suspense>
      <HrAttendance />
    </Suspense>
  );
}
