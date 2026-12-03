"use client";

import type { Announcement } from "@yadunex/api-client";
import { Banner, Card, PageHeader, PageSkeleton, StatCard, formatDate } from "@yadunex/ui";
import { Paperclip } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect } from "react";
import { api } from "@/lib/api";
import { usePageCrumb } from "@/lib/context";
import { useLoad } from "@/lib/hooks";

export default function AnnouncementDetail() {
  const { id } = useParams<{ id: string }>();
  const a = useLoad(() => api.get<Announcement>(`/comms/announcements/${id}`), [id]);
  usePageCrumb(a.data?.title);
  useEffect(() => {
    if (a.data) window.dispatchEvent(new Event("yx:notifications"));
  }, [a.data]);
  if (a.error) return <Banner tone="danger">{a.error.status === 404 ? "Announcement not found." : a.error.message}</Banner>;
  if (!a.data) return <PageSkeleton rows={3} />;
  const d = a.data;
  return (
    <>
      <PageHeader title={d.title} subtitle={`${d.sent_by || "Institute"} · ${formatDate(d.sent_at)} · to ${d.scope_label}`} />
      <Card>
        <p className="whitespace-pre-wrap text-sm leading-relaxed">{d.body}</p>
        {d.attachment ? (
          <a className="mt-4 inline-flex items-center gap-2 text-sm text-brand hover:underline" href={`/bff/files/${d.attachment.id}/content`}>
            <Paperclip aria-hidden size={16} /> {d.attachment.name}
          </a>
        ) : null}
      </Card>
      {d.report ? (
        <section aria-label="Delivery report" className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Recipients" value={d.report.recipients} />
          <StatCard label="Read in the app" value={`${d.report.in_app.read} / ${d.report.in_app.total}`} />
          {Object.entries(d.report.channels).map(([ch, c]) => (
            <StatCard key={ch} label={ch.toUpperCase()} value={c.sent ?? 0} hint={[c.failed ? `${c.failed} failed` : "", c.no_address ? `${c.no_address} without an address` : ""].filter(Boolean).join(" · ") || "All delivered to the provider"} />
          ))}
        </section>
      ) : null}
    </>
  );
}
