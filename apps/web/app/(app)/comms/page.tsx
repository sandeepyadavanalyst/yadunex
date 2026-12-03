"use client";

import type { Announcement, AudiencePreview, Page, Section, StoredFileRef } from "@yadunex/api-client";
import { Badge, Banner, Button, Checkbox, DataTable, Dialog, EmptyState, Field, FormErrors, Input, PageHeader, Select, Tabs, Textarea, useToast } from "@yadunex/ui";
import { Megaphone, Send } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ApiError } from "@yadunex/api-client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";
import { timeAgo } from "@/lib/time";

const GROUPS = [
  { value: "guardians", label: "Parents & guardians" },
  { value: "students", label: "Students" },
  { value: "staff", label: "Staff & faculty" },
] as const;
const CHANNELS = [
  { value: "email", label: "Email" },
  { value: "sms", label: "SMS" },
  { value: "push", label: "Mobile push" },
] as const;

function CommsPage() {
  const { can } = useApp();
  const router = useRouter();
  const params = useSearchParams();
  const sender = can("comms.announcement.create");
  const tab = params.get("tab") === "sent" && sender ? "sent" : "inbox";
  const [compose, setCompose] = useState(false);
  return (
    <>
      <PageHeader
        title="Announcements"
        subtitle="Messages to students, parents and staff"
        actions={sender ? <Button onClick={() => setCompose(true)}><Megaphone aria-hidden size={16} /> New announcement</Button> : null}
      />
      {sender ? (
        <Tabs label="Announcement views" value={tab} onChange={(v) => router.replace(`/comms?tab=${v}`)} tabs={[{ value: "inbox", label: "Received" }, { value: "sent", label: "Sent" }]} />
      ) : null}
      {tab === "inbox" ? <Inbox /> : <Sent />}
      {compose ? <Compose onClose={() => setCompose(false)} onSent={(id) => { setCompose(false); router.push(`/comms/${id}`); }} /> : null}
    </>
  );
}

function Inbox() {
  const list = useLoad(() => api.get<{ data: Announcement[]; unread: number }>("/comms/announcements"), []);
  if (list.data && list.data.data.length === 0)
    return <EmptyState icon={<Megaphone size={28} />} title="No announcements yet">Messages from your institute appear here.</EmptyState>;
  return (
    <ul className="overflow-hidden rounded-lg border border-border bg-surface">
      {(list.data?.data ?? []).map((a) => (
        <li key={a.id} className="border-b border-border last:border-0">
          <Link href={`/comms/${a.id}`} className="flex gap-3 px-4 py-3 hover:bg-surface-sunken">
            <span aria-hidden className={`mt-1.5 size-2 shrink-0 rounded-full ${a.read_at ? "bg-transparent" : "bg-brand"}`} />
            <span className="min-w-0 flex-1">
              <span className={`block ${a.read_at ? "" : "font-semibold"}`}>{a.title}{a.read_at ? null : <span className="sr-only"> (unread)</span>}</span>
              <span className="block truncate text-sm text-text-muted">{a.body}</span>
              <span className="block text-xs text-text-muted">{a.sent_by || "Institute"} · {timeAgo(a.sent_at)}</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Sent() {
  const list = useLoad(() => api.get<{ data: Announcement[] }>("/comms/announcements", { view: "sent" }), []);
  return (
    <DataTable
      caption="Sent announcements"
      loading={list.loading}
      rows={list.data?.data ?? []}
      rowKey={(a) => a.id}
      searchable
      empty="Nothing sent yet."
      columns={[
        { key: "title", header: "Announcement", sortValue: (a) => a.title, render: (a) => <Link className="font-medium text-brand hover:underline" href={`/comms/${a.id}`}>{a.title}</Link> },
        { key: "to", header: "To", render: (a) => `${a.scope_label} · ${a.groups.join(", ")}` },
        { key: "reach", header: "Read", render: (a) => (a.report ? `${a.report.in_app.read} / ${a.report.in_app.total}` : "—") },
        { key: "ch", header: "Channels", hideBelow: "md", render: (a) => (a.channels.length ? a.channels.join(", ") : "In-app") },
        { key: "when", header: "Sent", sortValue: (a) => a.sent_at, render: (a) => timeAgo(a.sent_at) },
      ]}
    />
  );
}

function Compose({ onClose, onSent }: { onClose: () => void; onSent: (id: string) => void }) {
  const { me, can } = useApp();
  const toast = useToast();
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }).catch(() => ({ data: [] as Section[] })), []);
  const [form, setForm] = useState({ title: "", body: "", scope_type: "section", scope_id: "", groups: ["guardians"] as string[], channels: [] as string[] });
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<AudiencePreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const external = can("comms.external.create");
  const audience = { scope_type: form.scope_type, scope_id: form.scope_type === "institute" ? null : form.scope_id || null, groups: form.groups, channels: form.channels };

  useEffect(() => {
    if (!form.groups.length || (form.scope_type !== "institute" && !form.scope_id)) {
      setPreview(null);
      return;
    }
    const t = setTimeout(() => {
      api.post<AudiencePreview>("/comms/announcements:preview", audience).then((p) => { setPreview(p); setPreviewError(null); })
        .catch((e) => { setPreview(null); setPreviewError(errorText(e)); });
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form.scope_type, form.scope_id, form.groups.join(), form.channels.join()]);

  const toggle = (key: "groups" | "channels", v: string) =>
    setForm({ ...form, [key]: form[key].includes(v) ? form[key].filter((x) => x !== v) : [...form[key], v] });
  const overQuota = preview ? Object.entries(preview.channels).filter(([, c]) => !c.fits).map(([k]) => k) : [];

  async function send() {
    const errs: Record<string, string> = {};
    if (!form.title.trim()) errs.title = "Give it a title.";
    if (!form.body.trim()) errs.body = "Write the message.";
    if (!form.groups.length) errs.groups = "Choose who should receive it.";
    if (form.scope_type !== "institute" && !form.scope_id) errs.scope_id = "Choose the audience.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const attachment = file ? await api.upload<StoredFileRef>("/files", file, { purpose: "document" }) : null;
      const a = await api.post<Announcement>("/comms/announcements", { ...audience, title: form.title, body: form.body, attachment_id: attachment?.id ?? null });
      toast.success("Announcement sent", `${a.report?.recipients ?? 0} recipients`);
      onSent(a.id);
    } catch (e) {
      setErrors(e instanceof ApiError && Object.keys(e.fieldErrors()).length ? e.fieldErrors() : { _: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      size="lg"
      title="New announcement"
      onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} disabled={overQuota.length > 0} onClick={() => void send()}><Send aria-hidden size={16} /> Send to {preview?.recipients ?? 0}</Button></>}
    >
      <div className="flex flex-col gap-3">
        <FormErrors errors={errors} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Audience">
            {(p) => (
              <Select {...p} value={form.scope_type} onChange={(e) => setForm({ ...form, scope_type: e.target.value, scope_id: "" })}>
                <option value="section">A section</option>
                <option value="campus">A campus</option>
                <option value="institute">The whole institute</option>
              </Select>
            )}
          </Field>
          {form.scope_type === "section" ? (
            <Field label="Section" error={errors.scope_id}>
              {(p) => (
                <Select {...p} value={form.scope_id} onChange={(e) => setForm({ ...form, scope_id: e.target.value })}>
                  <option value="">Choose…</option>
                  {(sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name} · {s.academic_year}</option>)}
                </Select>
              )}
            </Field>
          ) : form.scope_type === "campus" ? (
            <Field label="Campus" error={errors.scope_id}>
              {(p) => (
                <Select {...p} value={form.scope_id} onChange={(e) => setForm({ ...form, scope_id: e.target.value })}>
                  <option value="">Choose…</option>
                  {(me.campuses ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </Select>
              )}
            </Field>
          ) : <span />}
        </div>
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Who</legend>
          <div className="flex flex-wrap gap-4">
            {GROUPS.map((g) => <Checkbox key={g.value} label={g.label} checked={form.groups.includes(g.value)} onChange={() => toggle("groups", g.value)} />)}
          </div>
        </fieldset>
        <Field label="Title" error={errors.title}>{(p) => <Input {...p} maxLength={200} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />}</Field>
        <Field label="Message" error={errors.body}>{(p) => <Textarea {...p} rows={5} maxLength={5000} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} />}</Field>
        <Field label="Attachment (optional)" hint="PDF, image or Office document up to 25 MB">
          {(p) => <Input {...p} type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />}
        </Field>
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Also send by</legend>
          {external ? (
            <div className="flex flex-wrap gap-4">
              {CHANNELS.map((c) => <Checkbox key={c.value} label={c.label} checked={form.channels.includes(c.value)} onChange={() => toggle("channels", c.value)} />)}
            </div>
          ) : (
            <p className="text-sm text-text-muted">Everyone with a login gets it in the app. Email, SMS and push need extra permission.</p>
          )}
        </fieldset>
        {previewError ? <Banner tone="danger">{previewError}</Banner> : null}
        {preview ? (
          <div className="rounded-md bg-surface-sunken p-3 text-sm" aria-live="polite">
            <p><strong>{preview.recipients}</strong> people · <strong>{preview.in_app}</strong> in the app</p>
            {Object.entries(preview.channels).map(([ch, c]) => (
              <p key={ch} className={c.fits ? "" : "text-danger"}>
                {ch.toUpperCase()}: {c.reachable} reachable{c.unreachable ? `, ${c.unreachable} without an address` : ""}
                {c.allowance !== null ? ` · ${c.used} of ${c.allowance} used this month` : ""}
                {c.fits ? "" : " · not enough allowance left"}
              </p>
            ))}
          </div>
        ) : null}
        {overQuota.length ? <Banner tone="warning">This month&apos;s {overQuota.join(" and ")} allowance can&apos;t cover this audience. Remove the channel or ask for an add-on.</Banner> : null}
      </div>
    </Dialog>
  );
}

export default function Comms() {
  return (
    <Suspense>
      <CommsPage />
    </Suspense>
  );
}
