"use client";

import type { LmsItem, StoredFileRef } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, Checkbox, DataTable, Dialog, Field, FormErrors, Input, PageHeader, PageSkeleton, Select, Tabs, Textarea, useToast } from "@yadunex/ui";
import { CheckCircle2, Circle, ExternalLink, FileText, Paperclip, Plus } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ApiError } from "@yadunex/api-client";
import { api } from "@/lib/api";
import { usePageCrumb } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

interface Items {
  offering: { id: string; subject: string; section: string };
  mode: "edit" | "staff" | "learner" | "family";
  data: LmsItem[];
}
interface Progress {
  items: { id: string; title: string }[];
  data: { student_id: string; name: string; completed: string[] }[];
}

export default function Course() {
  const { id } = useParams<{ id: string }>();
  const toast = useToast();
  const items = useLoad(() => api.get<Items>(`/lms/offerings/${id}/items`), [id]);
  usePageCrumb(items.data ? `${items.data.offering.subject} · ${items.data.offering.section}` : null);
  const [tab, setTab] = useState("content");
  const [adding, setAdding] = useState(false);
  const staff = items.data && ["edit", "staff"].includes(items.data.mode);
  const progress = useLoad(() => (staff && tab === "progress" ? api.get<Progress>(`/lms/offerings/${id}/progress`) : Promise.resolve(null)), [staff, tab]);

  if (items.error) return <Banner tone="danger">{items.error.status === 404 ? "Course not found." : items.error.message}</Banner>;
  if (!items.data) return <PageSkeleton rows={5} />;
  const d = items.data;

  async function complete(i: LmsItem) {
    try {
      await api.post(`/lms/items/${i.id}:complete`);
      await items.reload();
    } catch (e) {
      toast.error("Couldn't save your progress", errorText(e));
    }
  }
  async function togglePublish(i: LmsItem) {
    try {
      await api.patch(`/lms/items/${i.id}`, { published: !i.published });
      toast.success(i.published ? "Moved back to draft" : "Published");
      await items.reload();
    } catch (e) {
      toast.error("Couldn't update", errorText(e));
    }
  }

  return (
    <>
      <PageHeader
        title={d.offering.subject}
        subtitle={d.offering.section}
        actions={d.mode === "edit" ? <Button onClick={() => setAdding(true)}><Plus aria-hidden size={16} /> Add content</Button> : null}
      />
      {staff ? <Tabs label="Course views" value={tab} onChange={setTab} tabs={[{ value: "content", label: "Content" }, { value: "progress", label: "Progress" }]} /> : null}
      {tab === "content" ? (
        d.data.length === 0 ? (
          <Card><p className="text-sm text-text-muted">Nothing here yet.</p></Card>
        ) : (
          <ol className="flex flex-col gap-3">
            {d.data.map((i) => (
              <li key={i.id}>
                <Card>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-2 font-semibold">
                        {i.kind === "file" ? <Paperclip aria-hidden size={16} /> : i.kind === "link" ? <ExternalLink aria-hidden size={16} /> : <FileText aria-hidden size={16} />}
                        {i.title}
                        {!i.published ? <Badge tone="neutral">draft</Badge> : null}
                      </p>
                      {i.kind === "text" ? <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed">{i.body}</p> : null}
                      {i.kind === "link" ? <a className="mt-2 inline-block text-sm break-all text-brand hover:underline" href={i.url} target="_blank" rel="noopener noreferrer">{i.url}</a> : null}
                      {i.kind === "file" && i.file ? <a className="mt-2 inline-block text-sm text-brand hover:underline" href={`/bff/files/${i.file.id}/content`}>Download {i.file.name}</a> : null}
                    </div>
                    {d.mode === "learner" ? (
                      i.completed ? (
                        <Badge tone="success"><CheckCircle2 aria-hidden size={12} /> Done</Badge>
                      ) : (
                        <Button variant="secondary" onClick={() => void complete(i)}><Circle aria-hidden size={14} /> Mark as done</Button>
                      )
                    ) : d.mode === "edit" ? (
                      <Button variant="ghost" onClick={() => void togglePublish(i)}>{i.published ? "Unpublish" : "Publish"}</Button>
                    ) : null}
                  </div>
                </Card>
              </li>
            ))}
          </ol>
        )
      ) : (
        <DataTable
          caption="Progress"
          loading={progress.loading}
          rows={progress.data?.data ?? []}
          rowKey={(r) => r.student_id}
          searchable
          exportName={`progress-${d.offering.subject}-${d.offering.section}`}
          empty="No students in this section."
          columns={[
            { key: "name", header: "Student", sortValue: (r) => r.name, csv: (r) => r.name, render: (r) => r.name },
            {
              key: "done", header: "Completed", sortValue: (r) => r.completed.length, csv: (r) => `${r.completed.length}/${progress.data?.items.length ?? 0}`,
              render: (r) => `${r.completed.length} of ${progress.data?.items.length ?? 0}`,
            },
          ]}
        />
      )}
      {adding ? <AddItem offeringId={id} onClose={() => setAdding(false)} onDone={async () => { setAdding(false); toast.success("Content added"); await items.reload(); }} /> : null}
    </>
  );
}

function AddItem({ offeringId, onClose, onDone }: { offeringId: string; onClose: () => void; onDone: () => Promise<void> }) {
  const [form, setForm] = useState({ title: "", kind: "text", body: "", url: "", published: true });
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  async function submit() {
    const errs: Record<string, string> = {};
    if (!form.title.trim()) errs.title = "Give it a title.";
    if (form.kind === "text" && !form.body.trim()) errs.body = "Write the content.";
    if (form.kind === "link" && !/^https?:\/\//i.test(form.url)) errs.url = "Give an http(s) link.";
    if (form.kind === "file" && !file) errs.file_id = "Choose a file.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const f = form.kind === "file" ? await api.upload<StoredFileRef>("/files", file!, { purpose: "lms" }) : null;
      await api.post(`/lms/offerings/${offeringId}/items`, { ...form, file_id: f?.id ?? null });
      await onDone();
    } catch (e) {
      setErrors(e instanceof ApiError && Object.keys(e.fieldErrors()).length ? e.fieldErrors() : { _: errorText(e) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open title="Add content" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} onClick={() => void submit()}>Add</Button></>}>
      <div className="flex flex-col gap-3">
        <FormErrors errors={errors} />
        <Field label="Title" error={errors.title}>{(p) => <Input {...p} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />}</Field>
        <Field label="Type">
          {(p) => (
            <Select {...p} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
              <option value="text">Notes</option>
              <option value="link">Link</option>
              <option value="file">File</option>
            </Select>
          )}
        </Field>
        {form.kind === "text" ? <Field label="Notes" error={errors.body}>{(p) => <Textarea {...p} rows={6} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} />}</Field> : null}
        {form.kind === "link" ? <Field label="Link" error={errors.url}>{(p) => <Input {...p} type="url" placeholder="https://" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />}</Field> : null}
        {form.kind === "file" ? <Field label="File" error={errors.file_id} hint="Up to 50 MB">{(p) => <Input {...p} type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />}</Field> : null}
        <Checkbox label="Publish now (students can see it)" checked={form.published} onChange={(e) => setForm({ ...form, published: e.target.checked })} />
      </div>
    </Dialog>
  );
}
