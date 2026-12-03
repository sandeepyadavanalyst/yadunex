"use client";

import type { Page, Section, StudentRow, Transfer } from "@yadunex/api-client";
import {
  Badge,
  Banner,
  Button,
  type Column,
  DataTable,
  Dialog,
  DraftStatus,
  Field,
  FormErrors,
  Input,
  PageHeader,
  Select,
  type SortState,
  Tabs,
  Textarea,
  formatDate,
  useDraft,
  useToast,
} from "@yadunex/ui";
import { UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";
import { timeAgo } from "@/lib/time";

const PAGE_SIZE = 25;

function StudentsPage() {
  const { can } = useApp();
  const router = useRouter();
  const params = useSearchParams();
  const transfersVisible = can("students.transfer.create") || can("students.transfer.approve");
  const tab = params.get("tab") === "transfers" && transfersVisible ? "transfers" : "students";
  const staff = can("students.student.create") || can("students.student.update");
  return (
    <>
      <PageHeader title={staff ? "Students" : "My students"} actions={tab === "students" ? <StudentActions /> : null} />
      {transfersVisible ? (
        <Tabs
          label="Student sections"
          value={tab}
          onChange={(v) => router.replace(v === "students" ? "/students" : `/students?tab=${v}`)}
          tabs={[
            { value: "students", label: "Students" },
            { value: "transfers", label: "Transfers" },
          ]}
        />
      ) : null}
      {tab === "students" ? <StudentList /> : <TransferList />}
    </>
  );
}

function StudentActions() {
  const { can, me } = useApp();
  const [open, setOpen] = useState(false);
  if (me.institute?.read_only) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      {can("students.student.import") ? (
        <Link className="rounded-md px-3 py-2 text-sm text-brand hover:bg-surface-sunken" href="/students/import">
          Import
        </Link>
      ) : null}
      {can("students.promotion.publish") ? (
        <Link className="rounded-md px-3 py-2 text-sm text-brand hover:bg-surface-sunken" href="/students/promotion">
          Promotion
        </Link>
      ) : null}
      {can("students.student.create") ? (
        <Button onClick={() => setOpen(true)}>
          <UserPlus aria-hidden size={16} /> Add student
        </Button>
      ) : null}
      {open ? <AddStudent onClose={() => setOpen(false)} /> : null}
    </div>
  );
}

function StudentList() {
  const { can } = useApp();
  const staff = can("students.student.create") || can("students.student.update");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [sectionId, setSectionId] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<SortState | null>(null);
  const ordering = sort ? `${sort.dir === "desc" ? "-" : ""}${sort.key}` : undefined;

  // Debounced server search; any filter change goes back to page 1.
  useEffect(() => {
    const t = setTimeout(() => setQuery(search.trim()), 300);
    return () => clearTimeout(t);
  }, [search]);
  useEffect(() => setPage(1), [query, sectionId, status, ordering]);

  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }).catch(() => ({ data: [] as Section[] })), []);
  const filters = { q: query, section_id: sectionId, status, ordering };
  const students = useLoad(
    () => api.get<Page<StudentRow>>("/students/students", { ...filters, page, page_size: PAGE_SIZE }),
    [query, sectionId, status, ordering, page],
  );

  async function exportAll(): Promise<StudentRow[]> {
    const all: StudentRow[] = [];
    for (let p = 1; p <= 100; p++) {
      const r = await api.get<Page<StudentRow>>("/students/students", { ...filters, page: p, page_size: 200 });
      all.push(...r.data);
      if (!r.page?.has_more) break;
    }
    return all;
  }

  const columns: Column<StudentRow>[] = [
    {
      key: "name",
      header: "Name",
      sortable: true,
      csv: (s) => s.profile.display_name,
      render: (s) => (
        <Link className="font-medium text-brand hover:underline" href={`/students/${s.id}`}>
          {s.profile.display_name}
        </Link>
      ),
    },
    { key: "admission_no", header: "Admission no.", sortable: true, csv: (s) => s.admission_no, render: (s) => <span className="font-mono text-xs">{s.admission_no}</span> },
    {
      key: "section",
      header: "Section",
      sortable: true,
      csv: (s) => (s.current ? `${s.current.section} (roll ${s.current.roll_no})` : ""),
      render: (s) => (s.current ? `${s.current.section} · roll ${s.current.roll_no}` : "—"),
    },
    { key: "year", header: "Academic year", csv: (s) => s.current?.academic_year ?? "", hideBelow: "lg", render: (s) => s.current?.academic_year ?? "—" },
    { key: "admission_date", header: "Admitted", sortable: true, hideBelow: "md", csv: (s) => s.admission_date, render: (s) => formatDate(s.admission_date) },
    { key: "status", header: "Status", sortable: true, csv: (s) => s.status, render: (s) => <Badge>{s.status}</Badge> },
  ];

  return (
    <>
      {students.error ? (
        <div className="mb-3">
          <Banner tone="danger">{students.error.message}</Banner>
        </div>
      ) : null}
      <DataTable
        caption="Students"
        loading={students.loading}
        rows={students.data?.data ?? []}
        rowKey={(s) => s.id}
        columns={columns}
        empty={query || sectionId || status ? "No students match these filters." : "No students yet."}
        search={search}
        onSearch={staff ? setSearch : undefined}
        searchPlaceholder="Name or admission number"
        toolbar={
          staff ? (
            <>
              <Select aria-label="Section" className="!w-auto" value={sectionId} onChange={(e) => setSectionId(e.target.value)}>
                <option value="">All sections</option>
                {(sections.data?.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
              <Select aria-label="Status" className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">Current students</option>
                {["active", "withdrawn", "graduated", "transferred_out"].map((v) => (
                  <option key={v} value={v}>
                    {v.replace("_", " ")}
                  </option>
                ))}
              </Select>
            </>
          ) : null
        }
        server={{ page, pageSize: PAGE_SIZE, total: students.data?.page?.total ?? 0, onPage: setPage, sort, onSort: setSort }}
        exportName={staff ? `students-${new Date().toISOString().slice(0, 10)}` : undefined}
        onExportAll={exportAll}
      />
    </>
  );
}

const EMPTY_STUDENT = {
  first_name: "",
  last_name: "",
  date_of_birth: "",
  section_id: "",
  guardian_first_name: "",
  guardian_last_name: "",
  guardian_email: "",
  relationship: "mother",
};

function AddStudent({ onClose }: { onClose: () => void }) {
  const { me, campusId } = useApp();
  const router = useRouter();
  const toast = useToast();
  const draft = useDraft("student.new", EMPTY_STUDENT);
  const form = draft.value;
  const set = (k: keyof typeof EMPTY_STUDENT, v: string) => draft.setValue({ ...form, [k]: v });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const sections = useLoad(() => api.get<Page<Section>>("/academics/sections", { page_size: 200 }).catch(() => ({ data: [] as Section[] })), []);

  async function create() {
    const errs: Record<string, string> = {};
    if (!form.first_name.trim()) errs.first_name = "Enter the student's first name.";
    if (form.date_of_birth && new Date(form.date_of_birth) > new Date()) errs.date_of_birth = "The date of birth can't be in the future.";
    if (form.guardian_email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.guardian_email)) errs.guardian_email = "Enter a valid email address.";
    if ((form.guardian_email || form.guardian_last_name) && !form.guardian_first_name.trim()) errs.guardian_first_name = "Enter the guardian's first name.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      const section = sections.data?.data.find((s) => s.id === form.section_id);
      const s = await api.post<StudentRow>("/students/students", {
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        date_of_birth: form.date_of_birth || null,
        campus_id: section?.campus_id ?? campusId ?? me.campuses?.[0]?.id,
        section_id: form.section_id || null,
        guardians: form.guardian_first_name
          ? [{ first_name: form.guardian_first_name, last_name: form.guardian_last_name, email: form.guardian_email, relationship: form.relationship }]
          : [],
      });
      draft.clear();
      toast.success("Student added", `${s.profile.display_name} · ${s.admission_no}`);
      router.push(`/students/${s.id}`);
    } catch (e) {
      setErrors({ _: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      size="lg"
      title="Add student"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} onClick={() => void create()}>
            Create student
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <DraftStatus
          savedAt={draft.savedAt}
          restored={draft.restored}
          onDiscard={() => {
            draft.clear();
            draft.setValue(EMPTY_STUDENT);
          }}
        />
        <FormErrors errors={errors} />
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="First name" error={errors.first_name}>
            {(p) => <Input {...p} value={form.first_name} onChange={(e) => set("first_name", e.target.value)} />}
          </Field>
          <Field label="Last name">{(p) => <Input {...p} value={form.last_name} onChange={(e) => set("last_name", e.target.value)} />}</Field>
          <Field label="Date of birth" error={errors.date_of_birth}>
            {(p) => <Input {...p} type="date" value={form.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} />}
          </Field>
          <Field label="Section" hint="You can place the student later.">
            {(p) => (
              <Select {...p} value={form.section_id} onChange={(e) => set("section_id", e.target.value)}>
                <option value="">Not yet</option>
                {(sections.data?.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <fieldset className="flex flex-col gap-3 rounded-md border border-border p-3">
          <legend className="px-1 text-sm font-medium">Guardian</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Guardian first name" error={errors.guardian_first_name}>
              {(p) => <Input {...p} value={form.guardian_first_name} onChange={(e) => set("guardian_first_name", e.target.value)} />}
            </Field>
            <Field label="Guardian last name">{(p) => <Input {...p} value={form.guardian_last_name} onChange={(e) => set("guardian_last_name", e.target.value)} />}</Field>
          </div>
          <Field label="Guardian email" error={errors.guardian_email} hint="An existing guardian with this email is reused, so siblings share one parent login.">
            {(p) => <Input {...p} type="email" value={form.guardian_email} onChange={(e) => set("guardian_email", e.target.value)} />}
          </Field>
          <Field label="Relationship">
            {(p) => (
              <Select {...p} value={form.relationship} onChange={(e) => set("relationship", e.target.value)}>
                {["mother", "father", "legal_guardian", "grandparent", "other"].map((r) => (
                  <option key={r} value={r}>
                    {r.replace("_", " ")}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </fieldset>
      </div>
    </Dialog>
  );
}

const TRANSFER_TONE: Record<string, "warning" | "success" | "danger" | "neutral"> = {
  requested: "warning",
  completed: "success",
  rejected: "danger",
  cancelled: "neutral",
};

function TransferList() {
  const { can, me } = useApp();
  const toast = useToast();
  const [status, setStatus] = useState("requested");
  const transfers = useLoad(() => api.get<Page<Transfer>>("/students/transfers", { status: status || undefined, page_size: 200 }), [status]);
  const [deciding, setDeciding] = useState<{ t: Transfer; approve: boolean } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const ro = !!me.institute?.read_only;

  async function decide() {
    if (!deciding) return;
    setBusy(true);
    try {
      await api.post(`/students/transfers/${deciding.t.id}:${deciding.approve ? "approve" : "reject"}`, { note });
      toast.success(deciding.approve ? "Transfer approved" : "Transfer rejected", `${deciding.t.student_name}: ${deciding.t.from_section} → ${deciding.t.to_section_name}`);
      setDeciding(null);
      setNote("");
      await transfers.reload();
    } catch (e) {
      toast.error("Couldn't record the decision", errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <DataTable
        caption="Transfers"
        loading={transfers.loading}
        rows={transfers.data?.data ?? []}
        rowKey={(t) => t.id}
        searchable
        searchPlaceholder="Student or section"
        empty={status === "requested" ? "No transfers are waiting for a decision." : "No transfers."}
        exportName="transfers"
        toolbar={
          <Select aria-label="Transfer status" className="!w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="requested">Waiting for a decision</option>
            <option value="completed">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="">All</option>
          </Select>
        }
        columns={[
          {
            key: "student",
            header: "Student",
            sortValue: (t) => t.student_name,
            csv: (t) => t.student_name,
            render: (t) => (
              <Link className="font-medium text-brand hover:underline" href={`/students/${t.student_id}`}>
                {t.student_name}
              </Link>
            ),
          },
          { key: "move", header: "Move", csv: (t) => `${t.from_section} → ${t.to_section_name}`, render: (t) => `${t.from_section} → ${t.to_section_name}` },
          { key: "reason", header: "Reason", hideBelow: "md", csv: (t) => t.reason, render: (t) => <span className="text-text-muted">{t.reason}</span> },
          { key: "when", header: "Requested", sortValue: (t) => t.created_at, csv: (t) => t.created_at, render: (t) => timeAgo(t.created_at) },
          { key: "status", header: "Status", csv: (t) => t.status, render: (t) => <Badge tone={TRANSFER_TONE[t.status] ?? "neutral"}>{t.status}</Badge> },
          {
            key: "act",
            header: "",
            className: "text-right",
            render: (t) =>
              t.status === "requested" && can("students.transfer.approve") && !ro ? (
                <span className="inline-flex gap-1">
                  <Button variant="secondary" onClick={() => setDeciding({ t, approve: true })}>
                    Approve
                  </Button>
                  <Button variant="ghost" onClick={() => setDeciding({ t, approve: false })}>
                    Reject
                  </Button>
                </span>
              ) : null,
          },
        ]}
      />
      <Dialog
        open={deciding !== null}
        title={deciding?.approve ? "Approve transfer?" : "Reject transfer?"}
        onClose={() => setDeciding(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeciding(null)}>
              Cancel
            </Button>
            <Button variant={deciding?.approve ? "primary" : "danger"} busy={busy} disabled={!deciding?.approve && !note.trim()} onClick={() => void decide()}>
              {deciding?.approve ? "Approve" : "Reject"}
            </Button>
          </>
        }
      >
        {deciding ? (
          <div className="flex flex-col gap-3 text-sm">
            <p>
              <strong>{deciding.t.student_name}</strong> moves from {deciding.t.from_section} to <strong>{deciding.t.to_section_name}</strong>.
              {deciding.approve ? " Their current enrollment ends and a new one starts today." : ""}
            </p>
            <p className="text-text-muted">Reason given: {deciding.t.reason}</p>
            <Field label={deciding.approve ? "Note (optional)" : "Why are you rejecting it?"}>
              {(p) => <Textarea {...p} value={note} onChange={(e) => setNote(e.target.value)} />}
            </Field>
          </div>
        ) : null}
      </Dialog>
    </>
  );
}

export default function Students() {
  return (
    <Suspense>
      <StudentsPage />
    </Suspense>
  );
}
