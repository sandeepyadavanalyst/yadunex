"use client";

import type { Campus, Page } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader } from "@yadunex/ui";
import Link from "next/link";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Campuses() {
  const { can, me } = useApp();
  const { data, reload, error, loading } = useLoad(() => api.get<Page<Campus>>("/campuses"), []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ code: "", name: "" });
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/campuses", form);
      setOpen(false);
      setForm({ code: "", name: "" });
      await reload();
    } catch (err) {
      setFormError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Campuses"
        subtitle="Each campus can be administered independently within your institute."
        actions={
          can("campus.campus.create") && !me.institute?.read_only ? (
            <Button onClick={() => setOpen(true)}>Add campus</Button>
          ) : null
        }
      />
      {error ? <Banner tone="danger">{error.message}</Banner> : null}
      <DataTable
        caption="Campuses"
        loading={loading}
        rows={data?.data ?? []}
        rowKey={(c) => c.id}
        empty="No campuses to show."
        columns={[
          { key: "code", header: "Code", render: (c) => <span className="font-mono">{c.code}</span> },
          {
            key: "name",
            header: "Name",
            render: (c) => (
              <Link href={`/campuses/${c.id}`} className="font-medium text-brand hover:underline">
                {c.name}
              </Link>
            ),
          },
          { key: "head", header: "", render: (c) => (c.is_head_campus ? <Badge tone="info">Head campus</Badge> : null) },
          { key: "status", header: "Status", render: (c) => <Badge>{c.status}</Badge> },
        ]}
      />
      <Dialog
        open={open}
        title="Add campus"
        onClose={() => setOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" form="campus-form" busy={busy}>Create</Button>
          </>
        }
      >
        <form id="campus-form" onSubmit={create} className="flex flex-col gap-4">
          {formError ? <Banner tone="danger">{formError}</Banner> : null}
          <Field label="Code" hint="Short code used in numbering, e.g. NORTH">
            {(p) => <Input {...p} required value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />}
          </Field>
          <Field label="Name">
            {(p) => <Input {...p} required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
          </Field>
        </form>
      </Dialog>
    </>
  );
}
