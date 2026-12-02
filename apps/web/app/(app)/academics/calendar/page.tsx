"use client";

import type { AcademicYear, CalendarEvent, Page } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, DataTable, Dialog, Field, Input, PageHeader, Select, formatDate } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Calendar() {
  const { can, me } = useApp();
  const years = useLoad(() => api.get<Page<AcademicYear>>("/academics/years"), []);
  const events = useLoad(() => api.get<Page<CalendarEvent>>("/academics/calendar", { page_size: 200 }), []);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ title: "", event_type: "holiday", start_date: "", end_date: "" });
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const current = years.data?.data.find((y) => y.status === "current");
  const ro = !!me.institute?.read_only;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      setMessage({ tone: "success", text: ok });
      await Promise.all([years.reload(), events.reload()]);
    } catch (e) {
      setMessage({ tone: "danger", text: errorText(e) });
    }
  };

  return (
    <>
      <PageHeader title="Years & calendar"
        actions={can("academics.calendar.configure") && current && !ro ? <Button onClick={() => setOpen(true)}>Add holiday / event</Button> : null} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="Academic years">
          <ul className="flex flex-col gap-3">
            {(years.data?.data ?? []).map((y) => (
              <li key={y.id} className="text-sm">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{y.label}</span>
                  <Badge tone={y.status === "current" ? "success" : "neutral"}>{y.status}</Badge>
                  {y.status !== "current" && can("academics.year.configure") && !ro ? (
                    <Button variant="ghost" onClick={() => void run(() => api.post(`/academics/years/${y.id}:make-current`), `${y.label} is now the current year.`)}>Make current</Button>
                  ) : null}
                </div>
                <p className="text-text-muted">{formatDate(y.start_date)} – {formatDate(y.end_date)} · {y.terms.map((t) => t.name).join(", ") || "no terms"}</p>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Holidays & events">
          <DataTable caption="Calendar events" loading={events.loading} rows={events.data?.data ?? []} rowKey={(e) => e.id} empty="Nothing scheduled."
            columns={[
              { key: "date", header: "Date", render: (e) => e.start_date === e.end_date ? formatDate(e.start_date) : `${formatDate(e.start_date)} – ${formatDate(e.end_date)}` },
              { key: "title", header: "Title", render: (e) => e.title },
              { key: "type", header: "Type", render: (e) => <Badge tone={e.event_type === "holiday" ? "warning" : "info"}>{e.event_type.replace("_", " ")}</Badge> },
            ]} />
        </Card>
      </div>
      <Dialog open={open} title="Add to calendar" onClose={() => setOpen(false)}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button disabled={!form.title || !form.start_date} onClick={() => { setOpen(false); void run(() => api.post("/academics/calendar", { ...form, end_date: form.end_date || form.start_date, academic_year_id: current?.id }), "Added."); }}>Add</Button></>}>
        <div className="flex flex-col gap-3">
          <Field label="Title">{(p) => <Input {...p} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />}</Field>
          <Field label="Type">{(p) => (
            <Select {...p} value={form.event_type} onChange={(e) => setForm({ ...form, event_type: e.target.value })}>
              {["holiday", "exam", "event", "term_break"].map((t) => <option key={t} value={t}>{t.replace("_", " ")}</option>)}
            </Select>)}</Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="From">{(p) => <Input {...p} type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />}</Field>
            <Field label="To">{(p) => <Input {...p} type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />}</Field>
          </div>
        </div>
      </Dialog>
    </>
  );
}
