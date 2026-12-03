"use client";

import type { AppNotification, ApplicationRow, AuditEntry, MyClass, Page, StudentDetail, Transfer } from "@yadunex/api-client";
import { Badge, BarList, Card, ColumnChart, EmptyState, PageHeader, Skeleton, StatCard } from "@yadunex/ui";
import { Bell, CheckCircle2, ClipboardCheck, GraduationCap, Inbox, Users } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { useLoad } from "@/lib/hooks";
import { timeAgo } from "@/lib/time";

interface StudentStats {
  active: number;
  unplaced: number;
  by_status: Record<string, number>;
  by_level: { label: string; value: number }[];
  admissions_by_month: { month: string; value: number }[];
}
interface ApplicationStats {
  by_status: Record<string, number>;
  awaiting_review: number;
  received_by_week: { week: string; value: number }[];
}

const none = <T,>(v: T) => Promise.resolve(v);
const link = (href: string, children: ReactNode, className: string) => (
  <Link href={href} className={className}>
    {children}
  </Link>
);
const monthLabel = (ym: string) => new Date(`${ym}-01T00:00:00`).toLocaleDateString(undefined, { month: "short" });
const weekLabel = (d: string) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** Role-aware dashboard: every tile, list and chart appears only when the person holds the permission behind it. */
export default function Dashboard() {
  const { me, can } = useApp();
  const studentsOn = !!me.modules?.students?.enabled;
  const admissionsOn = !!me.modules?.admissions?.enabled;
  const family = (me.roles ?? []).some((r) => ["guardian", "student"].includes(r.role_code));
  const staffView = studentsOn && can("students.student.view") && !family;
  const canApproveTransfers = studentsOn && can("students.transfer.approve");
  const canReviewApps = admissionsOn && can("admissions.application.update");

  const studentStats = useLoad(() => (staffView ? api.get<StudentStats>("/students/stats") : none(null)), [staffView]);
  const appStats = useLoad(
    () => (admissionsOn && can("admissions.application.view") ? api.get<ApplicationStats>("/admissions/stats") : none(null)),
    [admissionsOn],
  );
  const transfers = useLoad(
    () => (canApproveTransfers ? api.get<Page<Transfer>>("/students/transfers", { status: "requested", page_size: 5 }) : none(null)),
    [canApproveTransfers],
  );
  const applications = useLoad(
    () => (canReviewApps ? api.get<Page<ApplicationRow>>("/admissions/applications", { status: "submitted", page_size: 5 }) : none(null)),
    [canReviewApps],
  );
  const notifications = useLoad(() => api.get<{ data: AppNotification[]; unread: number }>("/me/notifications", { limit: 5 }), []);
  const audit = useLoad(() => (can("audit.log.view") ? api.get<Page<AuditEntry>>("/audit/logs", { page_size: 6 }) : none(null)), []);
  const children = useLoad(() => (studentsOn && family ? api.get<Page<StudentDetail>>("/students/me") : none(null)), [studentsOn, family]);
  const teaching = useLoad(
    () => (me.modules?.academics?.enabled && can("academics.teaching.view") && (me.roles ?? []).some((r) => r.role_code === "teacher")
      ? api.get<{ data: unknown[] }>("/academics/me/teaching")
      : none(null)),
    [],
  );

  const registers = useLoad(
    () => (me.modules?.attendance?.enabled && can("attendance.record.create") ? api.get<{ data: MyClass[] }>("/attendance/my-classes") : none(null)),
    [],
  );
  const pendingTransfers = transfers.data?.data ?? [];
  const pendingApps = applications.data?.data ?? [];
  const pendingTotal = (transfers.data?.page?.total ?? pendingTransfers.length) + (applications.data?.page?.total ?? pendingApps.length);
  const today = new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });

  return (
    <>
      <PageHeader
        title={`Welcome${me.profile?.display_name ? `, ${me.profile.display_name.split(" ")[0]}` : ""}`}
        subtitle={`${me.institute?.name} · ${today}`}
      />

      <section aria-label="Key figures" className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {staffView ? (
          <StatCard
            label="Active students"
            icon={<Users aria-hidden size={18} />}
            value={studentStats.data ? studentStats.data.active.toLocaleString() : <Skeleton className="h-7 w-16" />}
            hint={studentStats.data ? (studentStats.data.unplaced ? `${studentStats.data.unplaced} not yet in a section` : "All placed in sections") : undefined}
            href="/students"
            renderLink={link}
          />
        ) : null}
        {appStats.data ? (
          <StatCard
            label="Applications awaiting review"
            icon={<Inbox aria-hidden size={18} />}
            value={appStats.data.awaiting_review}
            hint={`${appStats.data.by_status.enrolled ?? 0} enrolled so far`}
            href="/admissions"
            renderLink={link}
          />
        ) : null}
        {canApproveTransfers ? (
          <StatCard
            label="Transfers to approve"
            icon={<ClipboardCheck aria-hidden size={18} />}
            value={transfers.data ? (transfers.data.page?.total ?? pendingTransfers.length) : <Skeleton className="h-7 w-10" />}
            href="/students"
            renderLink={link}
          />
        ) : null}
        {registers.data && registers.data.data.length ? (
          <StatCard
            label="Registers to take today"
            icon={<ClipboardCheck aria-hidden size={18} />}
            value={registers.data.data.filter((r) => !r.taken).length}
            hint={`${registers.data.data.filter((r) => r.taken).length} of ${registers.data.data.length} done`}
            href="/attendance"
            renderLink={link}
          />
        ) : null}
        {teaching.data ? (
          <StatCard label="Classes you teach" icon={<GraduationCap aria-hidden size={18} />} value={teaching.data.data.length} href="/timetable" renderLink={link} />
        ) : null}
        <StatCard
          label="Unread notifications"
          icon={<Bell aria-hidden size={18} />}
          value={notifications.data ? notifications.data.unread : <Skeleton className="h-7 w-10" />}
          href="/notifications"
          renderLink={link}
        />
      </section>

      {children.data && children.data.data.length > 0 ? (
        <div className="mb-6">
          <Card title={(me.roles ?? []).some((r) => r.role_code === "guardian") ? "My children" : "My record"}>
            <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {children.data.data.map((s) => (
                <li key={s.id} className="rounded-md border border-border p-3">
                  <Link className="font-medium text-brand hover:underline" href={`/students/${s.id}`}>
                    {s.profile.display_name}
                  </Link>
                  <p className="text-sm text-text-muted">{s.current ? `${s.current.section} · roll ${s.current.roll_no} · ${s.current.academic_year}` : "Not enrolled"}</p>
                  {me.modules?.attendance?.enabled ? (
                    <Link className="mt-1 inline-block text-sm text-brand hover:underline" href={`/attendance/students/${s.id}`}>
                      Attendance
                    </Link>
                  ) : null}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-2">
          {canApproveTransfers || canReviewApps ? (
            <Card title="Waiting for you" actions={pendingTotal ? <Badge tone="warning">{pendingTotal}</Badge> : null}>
              {!transfers.data && !applications.data ? (
                <Skeleton className="h-16 w-full" />
              ) : pendingTotal === 0 ? (
                <EmptyState icon={<CheckCircle2 size={28} />} title="Nothing to approve">
                  New transfer requests and applications show up here.
                </EmptyState>
              ) : (
                <ul className="divide-y divide-border">
                  {pendingTransfers.map((t) => (
                    <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                      <div>
                        <p className="text-sm font-medium">Transfer: {t.student_name}</p>
                        <p className="text-xs text-text-muted">
                          {t.from_section} → {t.to_section_name} · {timeAgo(t.created_at)}
                        </p>
                      </div>
                      <Link href={`/students/${t.student_id}`} className="text-sm text-brand hover:underline">
                        Review
                      </Link>
                    </li>
                  ))}
                  {pendingApps.map((a) => (
                    <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                      <div>
                        <p className="text-sm font-medium">
                          Application: {a.first_name} {a.last_name}
                        </p>
                        <p className="text-xs text-text-muted">
                          {a.application_no} · {a.program_level} · {timeAgo(a.created_at)}
                        </p>
                      </div>
                      <Link href={`/admissions?application=${a.id}`} className="text-sm text-brand hover:underline">
                        Review
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ) : null}

          {studentStats.data || appStats.data ? (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {studentStats.data ? (
                <Card>
                  <BarList title="Students by level" description="Active students placed in a section" data={studentStats.data.by_level} valueLabel="Students" />
                </Card>
              ) : null}
              {appStats.data ? (
                <Card>
                  <ColumnChart
                    title="Applications received"
                    description="Per week, last 8 weeks"
                    data={appStats.data.received_by_week.map((w) => ({ label: weekLabel(w.week), value: w.value }))}
                    valueLabel="Applications"
                  />
                </Card>
              ) : studentStats.data ? (
                <Card>
                  <ColumnChart
                    title="New admissions"
                    description="Per month, last 6 months"
                    data={studentStats.data.admissions_by_month.map((m) => ({ label: monthLabel(m.month), value: m.value }))}
                    valueLabel="Students admitted"
                  />
                </Card>
              ) : null}
            </div>
          ) : null}

          {can("audit.log.view") ? (
            <Card
              title="Recent activity"
              actions={
                <Link href="/audit" className="text-sm text-brand hover:underline">
                  Audit log
                </Link>
              }
            >
              {audit.data ? (
                <ul className="divide-y divide-border text-sm">
                  {audit.data.data.map((e) => (
                    <li key={e.id} className="flex justify-between gap-3 py-2">
                      <span className="font-mono text-xs">{e.action}</span>
                      <time className="shrink-0 text-xs text-text-muted" dateTime={e.occurred_at}>
                        {timeAgo(e.occurred_at)}
                      </time>
                    </li>
                  ))}
                </ul>
              ) : (
                <Skeleton className="h-24 w-full" />
              )}
            </Card>
          ) : null}
        </div>

        <div className="flex flex-col gap-6">
          <Card
            title="Notifications"
            actions={
              <Link href="/notifications" className="text-sm text-brand hover:underline">
                View all
              </Link>
            }
          >
            {!notifications.data ? (
              <Skeleton className="h-20 w-full" />
            ) : notifications.data.data.length === 0 ? (
              <p className="text-sm text-text-muted">You&apos;re all caught up.</p>
            ) : (
              <ul className="flex flex-col gap-3">
                {notifications.data.data.map((n) => (
                  <li key={n.id} className="text-sm">
                    {n.link ? (
                      <Link href={n.link} className={`hover:underline ${n.read_at ? "" : "font-medium"}`}>
                        {n.title}
                      </Link>
                    ) : (
                      <span className={n.read_at ? "" : "font-medium"}>{n.title}</span>
                    )}
                    <p className="text-xs text-text-muted">{timeAgo(n.created_at)}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card title="Your access">
            <ul className="flex flex-col gap-2 text-sm">
              {(me.roles ?? [])
                .filter((r, i, all) => all.findIndex((x) => x.role === r.role && x.scope.name === r.scope.name) === i)
                .map((r) => (
                <li key={r.assignment_id} className="flex items-center justify-between gap-2">
                  <span className="font-medium">{r.role}</span>
                  <Badge tone="info">{r.scope.type === "institute" ? "Whole institute" : r.scope.name}</Badge>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
