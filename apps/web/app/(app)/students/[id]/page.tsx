"use client";

import type { Page, Section, StudentDetail } from "@yadunex/api-client";
import { Badge, PageSkeleton, Banner, Button, Card, DataTable, Dialog, Field, Input, PageHeader, Select, Spinner, formatDate, useConfirm } from "@yadunex/ui";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp, usePageCrumb } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function StudentPage() {
  const { id } = useParams<{ id: string }>();
  const { can, me } = useApp();
  const confirm = useConfirm();
  const student = useLoad(() => api.get<StudentDetail>(`/students/students/${id}`), [id]);
  const [dialog, setDialog] = useState<"guardian" | "transfer" | "withdraw" | "login" | null>(null);
  const [form, setForm] = useState<Record<string, string>>({ relationship: "father" });
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const sections = useLoad(() => (dialog === "transfer" ? api.get<Page<Section>>("/academics/sections", { page_size: 200 }) : Promise.resolve({ data: [] as Section[] })), [dialog]);

  usePageCrumb(student.data?.profile.display_name);
  if (student.error) return <Banner tone="danger">{student.error.status === 404 ? "Student not found." : student.error.message}</Banner>;
  if (!student.data) return <PageSkeleton rows={4} />;
  const s = student.data;
  const ro = !!me.institute?.read_only;
  const staff = can("students.student.update");
  const set = (k: string, v: string) => setForm({ ...form, [k]: v });

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setMessage(null);
    try {
      await fn();
      setMessage({ tone: "success", text: ok });
      setDialog(null);
      setForm({ relationship: "father" });
      await student.reload();
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
      setDialog(null);
    }
  };

  return (
    <>
      <PageHeader title={s.profile.display_name} subtitle={`Admission no. ${s.admission_no}`}
        actions={staff && !ro && s.status === "active" ? (
          <div className="flex gap-2">
            {!s.has_login && can("students.student.assign") ? <Button variant="secondary" onClick={() => setDialog("login")}>Give login</Button> : null}
            {can("students.transfer.create") && s.current ? <Button variant="secondary" onClick={() => setDialog("transfer")}>Transfer</Button> : null}
            {can("students.student.delete") ? <Button variant="danger" onClick={() => setDialog("withdraw")}>Withdraw</Button> : null}
          </div>) : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card title="Student">
          <div className="mb-3 flex gap-2"><Badge>{s.status}</Badge>{s.has_login ? <Badge tone="info">has login</Badge> : null}</div>
          <dl className="grid grid-cols-2 gap-y-1 text-sm">
            <dt className="text-text-muted">Section</dt><dd>{s.current ? `${s.current.section} (${s.current.academic_year})` : "Not enrolled"}</dd>
            <dt className="text-text-muted">Roll no.</dt><dd>{s.current?.roll_no ?? "—"}</dd>
            {s.profile.date_of_birth !== undefined ? (<><dt className="text-text-muted">Date of birth</dt><dd>{formatDate(s.profile.date_of_birth)}</dd></>) : null}
            <dt className="text-text-muted">Admitted</dt><dd>{formatDate(s.admission_date)}</dd>
            {s.status_reason ? (<><dt className="text-text-muted">Reason</dt><dd>{s.status_reason}</dd></>) : null}
          </dl>
        </Card>
        <Card title="Guardians" actions={can("students.guardian.update") && !ro ? <Button variant="secondary" onClick={() => setDialog("guardian")}>Add guardian</Button> : null}>
          <ul className="flex flex-col gap-3 text-sm">
            {s.guardians.map((g) => (
              <li key={g.link_id}>
                <p className="font-medium">{g.profile.display_name} {g.is_primary ? <Badge tone="info">primary</Badge> : null}</p>
                <p className="text-text-muted">{g.relationship.replace("_", " ")} · {g.profile.email || "no email"}{g.children > 1 ? ` · ${g.children} children here` : ""}</p>
                <div className="mt-1 flex flex-wrap gap-2">
                  {g.has_login ? <Badge tone="success">has login</Badge> : can("students.student.assign") && !ro && g.profile.email ? (
                    <Button variant="ghost" onClick={() => void run(() => api.post(`/students/guardians/${g.guardian_id}:invite-login`), `Invitation sent to ${g.profile.email}.`)}>Send login invitation</Button>) : null}
                  {can("students.guardian.update") && !ro ? (
                    <>
                      <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={g.can_pickup} onChange={(e) => void run(() => api.patch(`/students/guardian-links/${g.link_id}`, { can_pickup: e.target.checked }), "Saved.")} /> may pick up</label>
                      <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={g.can_pay_fees} onChange={(e) => void run(() => api.patch(`/students/guardian-links/${g.link_id}`, { can_pay_fees: e.target.checked }), "Saved.")} /> may pay fees</label>
                      <Button variant="ghost" onClick={async () => { if (await confirm({ title: `Unlink ${g.profile.display_name}?`, description: "They lose access to this student's records at once. Their other children are not affected.", confirmLabel: "Unlink guardian" })) void run(() => api.post(`/students/guardian-links/${g.link_id}:remove`), "Guardian unlinked."); }}>Unlink</Button>
                    </>) : null}
                </div>
              </li>
            ))}
            {s.guardians.length === 0 ? <li className="text-text-muted">No guardians.</li> : null}
          </ul>
        </Card>
        <Card title="Enrollment history">
          <DataTable caption="Enrollments" rows={s.enrollments} rowKey={(e) => e.id} empty="Never enrolled."
            columns={[
              { key: "y", header: "Year", render: (e) => e.academic_year },
              { key: "s", header: "Section", render: (e) => e.section },
              { key: "st", header: "Status", render: (e) => <Badge>{e.status}</Badge> },
            ]} />
        </Card>
      </div>
      <Dialog open={dialog === "guardian"} title="Add guardian" onClose={() => setDialog(null)}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button disabled={!form.first_name} onClick={() => void run(() => api.post(`/students/students/${id}/guardians`, { first_name: form.first_name, last_name: form.last_name ?? "", email: form.email ?? "", relationship: form.relationship }), "Guardian added.")}>Add</Button></>}>
        <div className="flex flex-col gap-3">
          <Field label="First name">{(p) => <Input {...p} value={form.first_name ?? ""} onChange={(e) => set("first_name", e.target.value)} />}</Field>
          <Field label="Last name">{(p) => <Input {...p} value={form.last_name ?? ""} onChange={(e) => set("last_name", e.target.value)} />}</Field>
          <Field label="Email" hint="An existing guardian with this email is linked instead of creating a duplicate">{(p) => <Input {...p} type="email" value={form.email ?? ""} onChange={(e) => set("email", e.target.value)} />}</Field>
          <Field label="Relationship">{(p) => (
            <Select {...p} value={form.relationship} onChange={(e) => set("relationship", e.target.value)}>
              {["mother", "father", "legal_guardian", "grandparent", "sibling", "other"].map((r) => <option key={r} value={r}>{r.replace("_", " ")}</option>)}
            </Select>)}</Field>
        </div>
      </Dialog>
      <Dialog open={dialog === "transfer"} title="Request transfer" onClose={() => setDialog(null)}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button disabled={!form.to_section_id || !form.reason} onClick={() => void run(() => api.post("/students/transfers", { student_id: id, to_section_id: form.to_section_id, reason: form.reason }), "Transfer requested. Another authorised person must approve it.")}>Request</Button></>}>
        <div className="flex flex-col gap-3">
          <Field label="Move to">{(p) => (
            <Select {...p} value={form.to_section_id ?? ""} onChange={(e) => set("to_section_id", e.target.value)}>
              <option value="">Choose section…</option>
              {(sections.data?.data ?? []).filter((x) => x.id !== s.current?.section_id && x.academic_year === s.current?.academic_year).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </Select>)}</Field>
          <Field label="Reason">{(p) => <Input {...p} value={form.reason ?? ""} onChange={(e) => set("reason", e.target.value)} />}</Field>
        </div>
      </Dialog>
      <Dialog open={dialog === "withdraw"} title={`Withdraw ${s.profile.display_name}?`} onClose={() => setDialog(null)}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button variant="danger" disabled={!form.reason} onClick={() => void run(() => api.post(`/students/students/${id}:withdraw`, { reason: form.reason }), "Student withdrawn. Their records are kept.")}>Withdraw</Button></>}>
        <Field label="Reason">{(p) => <Input {...p} value={form.reason ?? ""} onChange={(e) => set("reason", e.target.value)} />}</Field>
      </Dialog>
      <Dialog open={dialog === "login"} title="Give the student a login" onClose={() => setDialog(null)}
        footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Cancel</Button><Button disabled={!(form.email || s.profile.email)} onClick={() => void run(() => api.post(`/students/students/${id}:invite-login`, { email: form.email || s.profile.email }), "Invitation sent.")}>Send invitation</Button></>}>
        <Field label="Student email">{(p) => <Input {...p} type="email" value={form.email ?? s.profile.email} onChange={(e) => set("email", e.target.value)} />}</Field>
      </Dialog>
    </>
  );
}
