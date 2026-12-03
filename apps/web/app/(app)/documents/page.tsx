"use client";

import type { DocumentRow, Page, Section, StoredFileRef } from "@yadunex/api-client";
import { Badge, Button, DataTable, Dialog, Field, FormErrors, Input, PageHeader, Select, formatDate, useConfirm, useToast } from "@yadunex/ui";
import { Download, Upload } from "lucide-react";
import { useState } from "react";
import { ApiError } from "@yadunex/api-client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const size = (n: number) => (n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

export default function Documents() {
  const { can, me } = useApp();
  const toast = useToast();
  const confirm = useConfirm();
  const [category, setCategory] = useState("");
  const list = useLoad(() => api.get<{ data: DocumentRow[]; categories: string[] }>("/documents", { category: category || undefined }), [category]);
  const [open, setOpen] = useState(false);
  const ro = !!me.institute?.read_only;

  async function archive(d: DocumentRow) {
    if (!(await confirm({ title: `Archive “${d.title}”?`, description: "It disappears for everyone straight away. The file is kept for the records.", confirmLabel: "Archive" }))) return;
    try {
      await api.post(`/documents/${d.id}:archive`);
      toast.success("Document archived");
      await list.reload();
    } catch (e) {
      toast.error("Couldn't archive", errorText(e));
    }
  }

  return (
    <>
      <PageHeader
        title="Documents"
        subtitle="Circulars, policies, timetables and forms"
        actions={can("documents.document.create") && !ro ? <Button onClick={() => setOpen(true)}><Upload aria-hidden size={16} /> Publish document</Button> : null}
      />
      <DataTable
        caption="Documents"
        loading={list.loading}
        rows={list.data?.data ?? []}
        rowKey={(d) => d.id}
        searchable
        searchPlaceholder="Search documents"
        empty="No documents yet."
        toolbar={
          (list.data?.categories.length ?? 0) > 0 ? (
            <Select aria-label="Category" className="!w-auto" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All categories</option>
              {list.data!.categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </Select>
          ) : null
        }
        columns={[
          {
            key: "title", header: "Document", sortValue: (d) => d.title, csv: (d) => d.title,
            render: (d) => (
              <span>
                <span className="block font-medium">{d.title}</span>
                {d.description ? <span className="block text-xs text-text-muted">{d.description}</span> : null}
              </span>
            ),
          },
          { key: "cat", header: "Category", hideBelow: "md", sortValue: (d) => d.category, csv: (d) => d.category, render: (d) => d.category || "—" },
          { key: "for", header: "For", hideBelow: "sm", csv: (d) => d.scope_label, render: (d) => <span>{d.scope_label} {d.audience === "staff" ? <Badge tone="neutral">staff</Badge> : null}</span> },
          { key: "date", header: "Published", sortValue: (d) => d.created_at, csv: (d) => d.created_at, render: (d) => formatDate(d.created_at) },
          {
            key: "file", header: "", className: "text-right",
            render: (d) => (
              <span className="inline-flex items-center gap-2">
                {/* Accessible name starts with the visible text (WCAG 2.5.3), then names the document for screen readers. */}
                <a className="inline-flex items-center gap-1 text-sm text-brand hover:underline" href={`/bff/files/${d.file.id}/content`}>
                  <Download aria-hidden size={14} />
                  Download ({size(d.file.size)})<span className="sr-only">: {d.title}</span>
                </a>
                {can("documents.document.delete") && !ro ? <Button variant="ghost" onClick={() => void archive(d)}>Archive</Button> : null}
              </span>
            ),
          },
        ]}
      />
      {open ? <Publish onClose={() => setOpen(false)} onDone={async () => { setOpen(false); toast.success("Document published"); await list.reload(); }} /> : null}
    </>
  );
}

function Publish({ onClose, onDone }: { onClose: () => void; onDone: () => Promise<void> }) {
  const { me } = useApp();
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }).catch(() => ({ data: [] as Section[] })), []);
  const [form, setForm] = useState({ title: "", description: "", category: "", scope_type: "institute", scope_id: "", audience: "staff" });
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  async function submit() {
    const errs: Record<string, string> = {};
    if (!form.title.trim()) errs.title = "Give it a title.";
    if (!file) errs.file_id = "Choose a file.";
    if (form.scope_type !== "institute" && !form.scope_id) errs.scope_id = "Choose where it applies.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const f = await api.upload<StoredFileRef>("/files", file!, { purpose: "document" });
      await api.post("/documents", { ...form, scope_id: form.scope_type === "institute" ? null : form.scope_id, file_id: f.id });
      await onDone();
    } catch (e) {
      setErrors(e instanceof ApiError && Object.keys(e.fieldErrors()).length ? e.fieldErrors() : { _: errorText(e) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open title="Publish a document" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} onClick={() => void submit()}>Publish</Button></>}>
      <div className="flex flex-col gap-3">
        <FormErrors errors={errors} />
        <Field label="File" error={errors.file_id} hint="PDF, images, Office documents, text or CSV. Up to 25 MB.">
          {(p) => <Input {...p} type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />}
        </Field>
        <Field label="Title" error={errors.title}>{(p) => <Input {...p} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />}</Field>
        <Field label="Description (optional)">{(p) => <Input {...p} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />}</Field>
        <Field label="Category (optional)" hint="e.g. Circulars, Policies, Timetables">{(p) => <Input {...p} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />}</Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Applies to">
            {(p) => (
              <Select {...p} value={form.scope_type} onChange={(e) => setForm({ ...form, scope_type: e.target.value, scope_id: "" })}>
                <option value="institute">Whole institute</option>
                <option value="campus">A campus</option>
                <option value="section">A section</option>
              </Select>
            )}
          </Field>
          {form.scope_type !== "institute" ? (
            <Field label={form.scope_type === "campus" ? "Campus" : "Section"} error={errors.scope_id}>
              {(p) => (
                <Select {...p} value={form.scope_id} onChange={(e) => setForm({ ...form, scope_id: e.target.value })}>
                  <option value="">Choose…</option>
                  {form.scope_type === "campus"
                    ? (me.campuses ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)
                    : (sections.data?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name} · {s.academic_year}</option>)}
                </Select>
              )}
            </Field>
          ) : <span />}
        </div>
        <Field label="Who can see it">
          {(p) => (
            <Select {...p} value={form.audience} onChange={(e) => setForm({ ...form, audience: e.target.value })}>
              <option value="staff">Staff only</option>
              <option value="everyone">Staff, students and parents</option>
            </Select>
          )}
        </Field>
      </div>
    </Dialog>
  );
}
