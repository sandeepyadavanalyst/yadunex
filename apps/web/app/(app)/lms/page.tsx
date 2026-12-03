"use client";

import type { LmsCourse } from "@yadunex/api-client";
import { EmptyState, PageHeader, Skeleton } from "@yadunex/ui";
import { GraduationCap } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

export default function Courses() {
  const courses = useLoad(() => api.get<{ data: LmsCourse[] }>("/lms/courses"), []);
  const rows = courses.data?.data ?? [];
  return (
    <>
      <PageHeader title="Courses" subtitle="Notes, worksheets and links for each subject" />
      {!courses.data ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-24 w-full rounded-lg" />)}</div>
      ) : rows.length === 0 ? (
        <EmptyState icon={<GraduationCap size={28} />} title="No courses yet">Subjects you teach or study this year appear here.</EmptyState>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((c) => (
            <li key={c.offering_id}>
              <Link href={`/lms/${c.offering_id}`} className="block rounded-lg border border-border bg-surface p-4 shadow-xs hover:border-border-strong">
                <p className="font-semibold">{c.subject}</p>
                <p className="text-sm text-text-muted">{c.section}</p>
                <p className="mt-2 text-sm">
                  {c.items} item{c.items === 1 ? "" : "s"}
                  {c.completed !== null && c.items ? ` · ${c.completed} done` : ""}
                </p>
                {c.completed !== null && c.items ? (
                  <div role="meter" aria-label={`${c.subject} progress`} aria-valuemin={0} aria-valuemax={c.items} aria-valuenow={c.completed} className="mt-2 h-2 overflow-hidden rounded-full bg-surface-sunken">
                    <div className="h-full rounded-full bg-brand" style={{ width: `${Math.round((c.completed / c.items) * 100)}%` }} />
                  </div>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
