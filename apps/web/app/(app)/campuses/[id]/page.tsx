"use client";

import type { Campus } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, Dialog, Field, Input, PageHeader, Spinner } from "@yadunex/ui";
import { useParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function CampusDetail() {
  const { id } = useParams<{ id: string }>();
  const { can, me } = useApp();
  const { data: campus, error, reload } = useLoad(() => api.get<Campus>(`/campuses/${id}`), [id]);
  const [form, setForm] = useState({ name: "", contact_email: "", contact_phone: "", timezone: "" });
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (campus)
      setForm({ name: campus.name, contact_email: campus.contact_email, contact_phone: campus.contact_phone,
        timezone: campus.timezone });
  }, [campus]);

  if (error) return <Banner tone="danger">{error.status === 404 ? "Campus not found." : error.message}</Banner>;
  if (!campus) return <Spinner />;
  const editable = can("campus.campus.update") && !me.institute?.read_only;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.patch(`/campuses/${id}`, { ...form, version: campus.version });
      setMessage({ tone: "success", text: "Saved." });
      await reload();
    } catch (err) {
      setMessage({ tone: "danger", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const archive = async () => {
    try {
      await api.post(`/campuses/${id}:archive`, { reason });
      setArchiveOpen(false);
      await reload();
    } catch (err) {
      setArchiveOpen(false);
      setMessage({ tone: "danger", text: errorText(err) });
    }
  };

  return (
    <>
      <PageHeader
        title={campus.name}
        subtitle={`Campus code ${campus.code}`}
        actions={
          can("campus.campus.delete") && !campus.is_head_campus && campus.status !== "archived" && !me.institute?.read_only ? (
            <Button variant="danger" onClick={() => setArchiveOpen(true)}>Archive campus</Button>
          ) : null
        }
      />
      <div className="mb-4 flex gap-2">
        <Badge>{campus.status}</Badge>
        {campus.is_head_campus ? <Badge tone="info">Head campus</Badge> : null}
      </div>
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <Card title="Details">
        <form onSubmit={save} className="grid max-w-2xl grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Name">
            {(p) => <Input {...p} disabled={!editable} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
          </Field>
          <Field label="Time zone" hint="Leave blank to use the institute's time zone">
            {(p) => <Input {...p} disabled={!editable} value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} />}
          </Field>
          <Field label="Contact email">
            {(p) => <Input {...p} type="email" disabled={!editable} value={form.contact_email} onChange={(e) => setForm({ ...form, contact_email: e.target.value })} />}
          </Field>
          <Field label="Contact phone">
            {(p) => <Input {...p} disabled={!editable} value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} />}
          </Field>
          {editable ? (
            <div className="sm:col-span-2">
              <Button type="submit" busy={busy}>Save changes</Button>
            </div>
          ) : null}
        </form>
      </Card>
      <Dialog
        open={archiveOpen}
        title={`Archive ${campus.name}?`}
        onClose={() => setArchiveOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setArchiveOpen(false)}>Cancel</Button>
            <Button variant="danger" disabled={!reason.trim()} onClick={() => void archive()}>Archive</Button>
          </>
        }
      >
        <p className="mb-3 text-sm">Archived campuses keep all their history but no longer accept new records.</p>
        <Field label="Reason">{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
      </Dialog>
    </>
  );
}
