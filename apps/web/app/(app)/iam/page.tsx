"use client";

import type { Member, Page, Role } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, Dialog, Field, Input, PageHeader, Select } from "@yadunex/ui";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const EMPTY = { email: "", first_name: "", last_name: "", member_type: "staff", role_id: "", scope_type: "institute", scope_id: "" };

export default function UsersAndRoles() {
  const { can, me } = useApp();
  const [tab, setTab] = useState<"members" | "roles">("members");
  const members = useLoad(() => api.get<Page<Member>>("/iam/members", { page_size: 200 }), []);
  const roles = useLoad(
    () => (can("iam.role.view") ? api.get<Page<Role>>("/iam/roles") : Promise.resolve({ data: [] as Role[] })),
    [],
  );
  const roleName = (code: string) => roles.data?.data.find((r) => r.code === code)?.name ?? code;
  const campusName = (id: string | null) => me.campuses?.find((c) => c.id === id)?.name ?? "Whole institute";
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const readOnly = !!me.institute?.read_only;

  const invite = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/iam/members", {
        email: form.email, first_name: form.first_name, last_name: form.last_name, member_type: form.member_type,
        ...(form.role_id ? { role_id: form.role_id, scope_type: form.scope_type,
          scope_id: form.scope_type === "campus" ? form.scope_id : null } : {}),
        primary_campus_id: form.scope_type === "campus" && form.scope_id ? form.scope_id : null,
      });
      setOpen(false);
      setForm(EMPTY);
      await members.reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  const [statusTarget, setStatusTarget] = useState<{ member: Member; action: "suspend" | "reactivate" } | null>(null);
  const [reason, setReason] = useState("");
  const [statusError, setStatusError] = useState<string | null>(null);

  const setStatus = async () => {
    if (!statusTarget) return;
    try {
      await api.post(`/iam/members/${statusTarget.member.id}:${statusTarget.action}`, { reason });
      setStatusTarget(null);
      setReason("");
      await members.reload();
    } catch (err) {
      setStatusTarget(null);
      setStatusError(errorText(err));
    }
  };

  return (
    <>
      <PageHeader
        title="Users & roles"
        actions={can("iam.member.create") && !readOnly ? <Button onClick={() => setOpen(true)}>Invite member</Button> : null}
      />
      <div role="tablist" className="mb-4 flex gap-1 border-b border-border">
        {(["members", "roles"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm capitalize ${tab === t ? "border-brand font-medium text-brand" : "border-transparent text-text-muted"}`}>
            {t}
          </button>
        ))}
      </div>
      {statusError ? <div className="mb-4"><Banner tone="danger">{statusError}</Banner></div> : null}
      {tab === "members" ? (
        <DataTable
          caption="Members"
          loading={members.loading}
          rows={members.data?.data ?? []}
          rowKey={(m) => m.id}
          empty="No members yet."
          columns={[
            { key: "name", header: "Name", render: (m) => <span className="font-medium">{m.display_name || "—"}</span> },
            { key: "email", header: "Email", render: (m) => m.email },
            { key: "type", header: "Type", render: (m) => <span className="capitalize">{m.member_type}</span> },
            {
              key: "roles", header: "Roles",
              render: (m) => (
                <div className="flex flex-wrap gap-1">
                  {m.roles.map((r) => (
                    <Badge key={r.assignment_id} tone="info">
                      {roleName(r.role_code)} · {r.scope_type === "campus" ? campusName(r.scope_id) : "Institute"}
                    </Badge>
                  ))}
                </div>
              ),
            },
            { key: "status", header: "Status", render: (m) => <Badge>{m.status}</Badge> },
            {
              key: "actions", header: "", className: "text-right",
              render: (m) =>
                can("iam.member.update") && !readOnly && (m.status === "active" || m.status === "suspended") ? (
                  <Button variant="ghost" onClick={() => setStatusTarget({ member: m, action: m.status === "active" ? "suspend" : "reactivate" })}>
                    {m.status === "active" ? "Suspend" : "Reactivate"}
                  </Button>
                ) : null,
            },
          ]}
        />
      ) : (
        <DataTable
          caption="Roles"
          loading={roles.loading}
          rows={roles.data?.data ?? []}
          rowKey={(r) => r.id}
          empty="You do not have access to roles."
          columns={[
            { key: "name", header: "Role", render: (r) => <span className="font-medium">{r.name}</span> },
            { key: "scope", header: "Typical scope", render: (r) => <span className="capitalize">{r.default_scope_type}</span> },
            {
              key: "perms", header: "Permissions",
              render: (r) => (r.permissions.some((p) => p.code === "*.*.*") ? "All permissions" : `${r.permissions.length} permissions`),
            },
            { key: "locked", header: "", render: (r) => (r.is_locked ? <Badge>locked</Badge> : null) },
          ]}
        />
      )}

      <Dialog
        open={statusTarget !== null}
        title={`${statusTarget?.action === "suspend" ? "Suspend" : "Reactivate"} ${statusTarget?.member.display_name || statusTarget?.member.email || ""}?`}
        onClose={() => setStatusTarget(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setStatusTarget(null)}>Cancel</Button>
            <Button variant={statusTarget?.action === "suspend" ? "danger" : "primary"} disabled={!reason.trim()}
              onClick={() => void setStatus()}>
              Confirm
            </Button>
          </>
        }
      >
        {statusTarget?.action === "suspend" ? (
          <p className="mb-3 text-sm">They will be signed out of this institute immediately. Their other institutes are not affected.</p>
        ) : null}
        <Field label="Reason (recorded in the audit log)">{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
      </Dialog>

      <Dialog
        open={open}
        title="Invite member"
        onClose={() => setOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" form="invite-form" busy={busy}>Send invitation</Button>
          </>
        }
      >
        <form id="invite-form" onSubmit={invite} className="flex flex-col gap-4">
          {error ? <Banner tone="danger">{error}</Banner> : null}
          <Field label="Email">{(p) => <Input {...p} type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}</Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="First name">{(p) => <Input {...p} required value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />}</Field>
            <Field label="Last name">{(p) => <Input {...p} value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />}</Field>
          </div>
          <Field label="Member type">
            {(p) => (
              <Select {...p} value={form.member_type} onChange={(e) => setForm({ ...form, member_type: e.target.value })}>
                {["staff", "faculty", "student", "guardian", "other"].map((t) => <option key={t} value={t}>{t}</option>)}
              </Select>
            )}
          </Field>
          <Field label="Role (optional)">
            {(p) => (
              <Select {...p} value={form.role_id} onChange={(e) => setForm({ ...form, role_id: e.target.value })}>
                <option value="">No role yet</option>
                {(roles.data?.data ?? []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </Select>
            )}
          </Field>
          {form.role_id ? (
            <Field label="Where does this role apply?">
              {(p) => (
                <Select {...p} value={form.scope_type === "campus" ? form.scope_id : ""}
                  onChange={(e) => setForm({ ...form, scope_type: e.target.value ? "campus" : "institute", scope_id: e.target.value })}>
                  <option value="">Whole institute</option>
                  {(me.campuses ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </Select>
              )}
            </Field>
          ) : null}
        </form>
      </Dialog>
    </>
  );
}
