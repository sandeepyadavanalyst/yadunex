"use client";

import type { LeaveBalance, LeaveRequestRow, LeaveType, StoredFileRef } from "@yadunex/api-client";
import {
  Badge,
  Button,
  Card,
  Checkbox,
  DataTable,
  Dialog,
  Field,
  FormErrors,
  Input,
  PageHeader,
  Select,
  Tabs,
  Textarea,
  formatDate,
  useConfirm,
  useToast,
} from "@yadunex/ui";
import { CalendarPlus, Paperclip } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ApiError } from "@yadunex/api-client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

const TONE = { pending: "warning", approved: "success", rejected: "danger", cancelled: "neutral" } as const;
const range = (r: LeaveRequestRow) =>
  r.start_date === r.end_date ? formatDate(r.start_date) + (r.half_day ? " (half day)" : "") : `${formatDate(r.start_date)} – ${formatDate(r.end_date)}`;

function LeavePage() {
  const { can } = useApp();
  const router = useRouter();
  const params = useSearchParams();
  const tabs = [
    { value: "mine", label: "My leave" },
    ...(can("leave.request.approve") ? [{ value: "approvals", label: "Approvals" }] : []),
    ...(can("leave.type.configure") ? [{ value: "types", label: "Leave types" }] : []),
  ];
  const tab = tabs.some((t) => t.value === params.get("tab")) ? params.get("tab")! : "mine";
  return (
    <>
      <PageHeader title="Leave" subtitle="Balances, requests and approvals" />
      {tabs.length > 1 ? <Tabs label="Leave sections" tabs={tabs} value={tab} onChange={(v) => router.replace(`/leave?tab=${v}`)} /> : null}
      {tab === "mine" ? <MyLeave /> : tab === "approvals" ? <Approvals /> : <Types />}
    </>
  );
}

function MyLeave() {
  const { me } = useApp();
  const toast = useToast();
  const confirm = useConfirm();
  const balances = useLoad(() => api.get<{ data: LeaveBalance[] }>("/leave/balances"), []);
  const requests = useLoad(() => api.get<{ data: LeaveRequestRow[] }>("/leave/requests", { view: "mine" }), []);
  const [open, setOpen] = useState(false);
  const ro = !!me.institute?.read_only;

  async function cancel(r: LeaveRequestRow) {
    if (!(await confirm({ title: "Cancel this leave request?", description: `${r.leave_type.name}, ${range(r)}`, confirmLabel: "Cancel request" }))) return;
    try {
      await api.post(`/leave/requests/${r.id}:cancel`);
      toast.success("Leave request cancelled");
      await Promise.all([requests.reload(), balances.reload()]);
    } catch (e) {
      toast.error("Couldn't cancel", errorText(e));
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <section aria-label="Balances" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {(balances.data?.data ?? []).map((b) => (
          <div key={b.leave_type_id} className="rounded-lg border border-border bg-surface p-4 shadow-xs">
            <p className="text-sm text-text-muted">{b.name}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{b.available === null ? "Unlimited" : Number(b.available)}</p>
            <p className="mt-1 text-xs text-text-muted">
              {b.quota === null ? "No yearly limit" : `of ${Number(b.quota)} · ${Number(b.used)} taken`}
              {Number(b.pending) ? ` · ${Number(b.pending)} pending` : ""}
            </p>
          </div>
        ))}
      </section>
      <Card title="My requests" actions={!ro ? <Button onClick={() => setOpen(true)}><CalendarPlus aria-hidden size={16} /> Apply for leave</Button> : null}>
        <DataTable
          caption="My leave requests"
          loading={requests.loading}
          rows={requests.data?.data ?? []}
          rowKey={(r) => r.id}
          empty="You haven't applied for leave yet."
          columns={[
            { key: "type", header: "Type", render: (r) => r.leave_type.name },
            { key: "dates", header: "Dates", sortValue: (r) => r.start_date, render: (r) => range(r) },
            { key: "days", header: "Days", render: (r) => Number(r.days) },
            { key: "status", header: "Status", render: (r) => <Badge tone={TONE[r.status]}>{r.status}</Badge> },
            { key: "note", header: "Note", hideBelow: "md", render: (r) => r.decision_note || "—" },
            {
              key: "act", header: "", className: "text-right",
              render: (r) => (["pending", "approved"].includes(r.status) && !ro && new Date(r.start_date) > new Date() ? <Button variant="ghost" onClick={() => void cancel(r)}>Cancel</Button> : null),
            },
          ]}
        />
      </Card>
      {open ? (
        <ApplyDialog
          balances={balances.data?.data ?? []}
          onClose={() => setOpen(false)}
          onDone={async () => {
            setOpen(false);
            toast.success("Leave requested", "Your approver has been notified.");
            await Promise.all([requests.reload(), balances.reload()]);
          }}
        />
      ) : null}
    </div>
  );
}

function ApplyDialog({ balances, onClose, onDone }: { balances: LeaveBalance[]; onClose: () => void; onDone: () => Promise<void> }) {
  const [form, setForm] = useState({ leave_type_id: balances[0]?.leave_type_id ?? "", start_date: "", end_date: "", half_day: false, reason: "" });
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const type = balances.find((b) => b.leave_type_id === form.leave_type_id);
  // The dialog can open before balances arrive: adopt the first type then, so the shown choice is the real one.
  useEffect(() => {
    if (!form.leave_type_id && balances[0]) setForm((f) => ({ ...f, leave_type_id: balances[0]!.leave_type_id }));
  }, [balances, form.leave_type_id]);

  async function submit() {
    const errs: Record<string, string> = {};
    if (!form.leave_type_id) errs.leave_type_id = "Choose a leave type.";
    if (!form.start_date) errs.start_date = "Choose the first day.";
    if (form.end_date && form.end_date < form.start_date) errs.end_date = "The leave ends before it starts.";
    if (!form.reason.trim()) errs.reason = "Give a reason.";
    if (type?.requires_attachment && !file) errs.attachment_id = `${type.name} needs a supporting document.`;
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const attachment = file ? await api.upload<StoredFileRef>("/files", file, { purpose: "attachment" }) : null;
      await api.post("/leave/requests", {
        ...form,
        end_date: form.half_day ? form.start_date : form.end_date || form.start_date,
        attachment_id: attachment?.id ?? null,
      });
      await onDone();
    } catch (e) {
      setErrors(e instanceof ApiError && Object.keys(e.fieldErrors()).length ? e.fieldErrors() : { _: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      title="Apply for leave"
      onClose={onClose}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} onClick={() => void submit()}>Send request</Button></>}
    >
      <div className="flex flex-col gap-3">
        <FormErrors errors={errors} />
        <Field label="Leave type" error={errors.leave_type_id}>
          {(p) => (
            <Select {...p} value={form.leave_type_id} onChange={(e) => setForm({ ...form, leave_type_id: e.target.value })}>
              <option value="" disabled>Choose…</option>
              {balances.map((b) => (
                <option key={b.leave_type_id} value={b.leave_type_id}>
                  {b.name} {b.available === null ? "" : `(${Number(b.available)} left)`}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="From" error={errors.start_date}>{(p) => <Input {...p} type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />}</Field>
          <Field label="To" error={errors.end_date} hint="Leave empty for one day">
            {(p) => <Input {...p} type="date" disabled={form.half_day} value={form.end_date} min={form.start_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />}
          </Field>
        </div>
        <Checkbox label="Half day" checked={form.half_day} onChange={(e) => setForm({ ...form, half_day: e.target.checked })} />
        <Field label="Reason" error={errors.reason}>{(p) => <Textarea {...p} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />}</Field>
        <Field label={type?.requires_attachment ? "Supporting document (required)" : "Supporting document (optional)"} error={errors.attachment_id} hint="PDF or image, up to 10 MB. Only you and your approvers can open it.">
          {(p) => <Input {...p} type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />}
        </Field>
        <p className="text-xs text-text-muted">Weekly offs and holidays inside the dates aren&apos;t counted.</p>
      </div>
    </Dialog>
  );
}

function Approvals() {
  const toast = useToast();
  const [status, setStatus] = useState("pending");
  const list = useLoad(() => api.get<{ data: LeaveRequestRow[] }>("/leave/requests", { view: "approvals", status: status || undefined }), [status]);
  const [deciding, setDeciding] = useState<{ r: LeaveRequestRow; approve: boolean } | null>(null);
  const [note, setNote] = useState("");

  async function decide() {
    if (!deciding) return;
    try {
      await api.post(`/leave/requests/${deciding.r.id}:${deciding.approve ? "approve" : "reject"}`, { note });
      toast.success(deciding.approve ? "Leave approved" : "Leave rejected", `${deciding.r.name}: ${range(deciding.r)}`);
      setDeciding(null);
      setNote("");
      await list.reload();
    } catch (e) {
      toast.error("Couldn't record the decision", errorText(e));
    }
  }

  return (
    <>
      <DataTable
        caption="Leave requests to decide"
        loading={list.loading}
        rows={list.data?.data ?? []}
        rowKey={(r) => r.id}
        searchable
        exportName="leave-requests"
        empty={status === "pending" ? "Nothing waiting for you." : "No requests."}
        toolbar={
          <Select aria-label="Status" className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="pending">Waiting for a decision</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="">All</option>
          </Select>
        }
        columns={[
          { key: "name", header: "Person", sortValue: (r) => r.name, csv: (r) => r.name, render: (r) => <span className="font-medium">{r.name}</span> },
          { key: "type", header: "Type", csv: (r) => r.leave_type.name, render: (r) => r.leave_type.name },
          { key: "dates", header: "Dates", sortValue: (r) => r.start_date, csv: (r) => `${r.start_date} – ${r.end_date}`, render: (r) => range(r) },
          { key: "days", header: "Days", csv: (r) => r.days, render: (r) => Number(r.days) },
          { key: "reason", header: "Reason", hideBelow: "md", csv: (r) => r.reason, render: (r) => <span className="text-text-muted">{r.reason}</span> },
          {
            key: "doc", header: "", hideBelow: "sm",
            render: (r) => (r.attachment ? <a className="inline-flex items-center gap-1 text-sm text-brand hover:underline" href={`/bff/files/${r.attachment.id}/content`}><Paperclip aria-hidden size={14} /> Document</a> : null),
          },
          {
            key: "act", header: "", className: "text-right",
            render: (r) =>
              r.status === "pending" ? (
                <span className="inline-flex gap-1">
                  <Button variant="secondary" onClick={() => setDeciding({ r, approve: true })}>Approve</Button>
                  <Button variant="ghost" onClick={() => setDeciding({ r, approve: false })}>Reject</Button>
                </span>
              ) : <Badge tone={TONE[r.status]}>{r.status}</Badge>,
          },
        ]}
      />
      <Dialog
        open={deciding !== null}
        title={deciding?.approve ? "Approve leave?" : "Reject leave?"}
        onClose={() => setDeciding(null)}
        footer={<><Button variant="secondary" onClick={() => setDeciding(null)}>Cancel</Button><Button variant={deciding?.approve ? "primary" : "danger"} disabled={!deciding?.approve && !note.trim()} onClick={() => void decide()}>{deciding?.approve ? "Approve" : "Reject"}</Button></>}
      >
        {deciding ? (
          <div className="flex flex-col gap-3 text-sm">
            <p><strong>{deciding.r.name}</strong>: {deciding.r.leave_type.name}, {range(deciding.r)} ({Number(deciding.r.days)} day(s)).</p>
            <p className="text-text-muted">Reason: {deciding.r.reason}</p>
            <Field label={deciding.approve ? "Note (optional)" : "Why are you rejecting it?"}>{(p) => <Textarea {...p} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
          </div>
        ) : null}
      </Dialog>
    </>
  );
}

function Types() {
  const toast = useToast();
  const types = useLoad(() => api.get<{ data: LeaveType[] }>("/leave/types"), []);
  const [form, setForm] = useState({ code: "", name: "", annual_quota: "", requires_attachment: false });
  async function add() {
    try {
      await api.post("/leave/types", { ...form, annual_quota: form.annual_quota === "" ? null : form.annual_quota });
      toast.success("Leave type saved");
      setForm({ code: "", name: "", annual_quota: "", requires_attachment: false });
      await types.reload();
    } catch (e) {
      toast.error("Couldn't save", errorText(e));
    }
  }
  return (
    <div className="flex flex-col gap-4">
      <DataTable
        caption="Leave types"
        rows={types.data?.data ?? []}
        rowKey={(t) => t.id}
        empty="No leave types."
        columns={[
          { key: "name", header: "Type", render: (t) => <span className="font-medium">{t.name}</span> },
          { key: "code", header: "Code", render: (t) => <span className="font-mono text-xs">{t.code}</span> },
          { key: "quota", header: "Days per year", render: (t) => (t.annual_quota === null ? "Unlimited" : Number(t.annual_quota)) },
          { key: "doc", header: "Document", render: (t) => (t.requires_attachment ? "Required" : "Optional") },
          { key: "paid", header: "Paid", render: (t) => (t.paid ? "Yes" : "No") },
        ]}
      />
      <Card title="Add or update a type">
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Code" hint="lowercase, e.g. maternity">{(p) => <Input {...p} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />}</Field>
          <Field label="Name">{(p) => <Input {...p} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}</Field>
          <Field label="Days per year" hint="Empty = unlimited">{(p) => <Input {...p} type="number" min={0} value={form.annual_quota} onChange={(e) => setForm({ ...form, annual_quota: e.target.value })} />}</Field>
          <div className="flex items-end"><Checkbox label="Needs a document" checked={form.requires_attachment} onChange={(e) => setForm({ ...form, requires_attachment: e.target.checked })} /></div>
        </div>
        <div className="mt-3"><Button disabled={!form.code || !form.name} onClick={() => void add()}>Save type</Button></div>
      </Card>
    </div>
  );
}

export default function Leave() {
  return (
    <Suspense>
      <LeavePage />
    </Suspense>
  );
}
