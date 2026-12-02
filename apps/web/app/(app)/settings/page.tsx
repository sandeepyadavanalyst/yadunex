"use client";

import type { Page, SettingValue } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Settings() {
  const { me, can, campusId } = useApp();
  const scopeName = campusId ? me.campuses?.find((c) => c.id === campusId)?.name : "Institute";
  const { data, reload, error, loading } = useLoad(
    () => api.get<Page<SettingValue>>("/config/settings", { campus_id: campusId }),
    [campusId],
  );
  const [editing, setEditing] = useState<SettingValue | null>(null);
  const [value, setValue] = useState("");
  const [locked, setLocked] = useState(false);
  const [reason, setReason] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const open = (s: SettingValue) => {
    setEditing(s);
    setValue(String(s.value));
    setLocked(s.override_mode === "locked");
    setReason("");
    setFormError(null);
  };

  const save = async () => {
    if (!editing) return;
    const parsed = editing.schema.type === "integer" || editing.schema.type === "number" ? Number(value) : value;
    try {
      await api.put(`/config/settings/${editing.key}`, {
        value: parsed,
        reason,
        ...(campusId ? { campus_id: campusId } : { override_mode: locked ? "locked" : "override_allowed" }),
      });
      setEditing(null);
      await reload();
    } catch (err) {
      setFormError(errorText(err));
    }
  };

  const canEdit = (s: SettingValue) =>
    can("config.setting.configure") &&
    !me.institute?.read_only &&
    s.scopes.includes(campusId ? "campus" : "institute") &&
    !(campusId && s.override_mode === "locked");

  return (
    <>
      <PageHeader
        title="Settings"
        subtitle={`Showing effective values for: ${scopeName}. Use the campus selector to manage campus overrides.`}
        actions={can("modules.module.view") ? <Link className="text-sm text-brand underline" href="/settings/modules">Modules →</Link> : null}
      />
      {error ? <Banner tone="danger">{error.message}</Banner> : null}
      <DataTable
        caption="Settings"
        loading={loading}
        rows={data?.data ?? []}
        rowKey={(s) => s.key}
        empty="No settings available."
        columns={[
          {
            key: "setting", header: "Setting",
            render: (s) => (
              <div>
                <p className="font-medium">{s.description}</p>
                <p className="font-mono text-xs text-text-muted">{s.key}</p>
              </div>
            ),
          },
          { key: "value", header: "Value", render: (s) => <span className="font-medium">{String(s.value)}</span> },
          {
            key: "source", header: "Source",
            render: (s) => (
              <div className="flex gap-1">
                <Badge tone={s.source === "campus" ? "info" : "neutral"}>{s.source}</Badge>
                {s.override_mode === "locked" ? <Badge tone="warning">locked</Badge> : null}
              </div>
            ),
          },
          {
            key: "edit", header: "", className: "text-right",
            render: (s) => (canEdit(s) ? <Button variant="ghost" onClick={() => open(s)}>Edit</Button> : null),
          },
        ]}
      />
      <Dialog
        open={editing !== null}
        title={editing?.description ?? ""}
        onClose={() => setEditing(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
            <Button disabled={!reason.trim()} onClick={() => void save()}>Save</Button>
          </>
        }
      >
        {editing ? (
          <div className="flex flex-col gap-4">
            {formError ? <Banner tone="danger">{formError}</Banner> : null}
            <p className="text-sm text-text-muted">Applies to: <strong>{scopeName}</strong></p>
            <Field label="Value">
              {(p) =>
                editing.schema.enum ? (
                  <Select {...p} value={value} onChange={(e) => setValue(e.target.value)}>
                    {editing.schema.enum.map((o) => <option key={String(o)} value={String(o)}>{String(o)}</option>)}
                  </Select>
                ) : (
                  <Input {...p} type={editing.schema.type === "integer" ? "number" : "text"} min={editing.schema.minimum}
                    max={editing.schema.maximum} value={value} onChange={(e) => setValue(e.target.value)} />
                )
              }
            </Field>
            {!campusId && editing.scopes.includes("campus") ? (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={locked} onChange={(e) => setLocked(e.target.checked)} />
                Lock this value for all campuses
              </label>
            ) : null}
            <Field label="Reason for change" hint="Recorded in the setting's version history and the audit log">
              {(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}
            </Field>
          </div>
        ) : null}
      </Dialog>
    </>
  );
}
