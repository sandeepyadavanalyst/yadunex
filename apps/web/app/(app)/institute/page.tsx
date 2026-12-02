"use client";

import { Banner, Button, Card, Field, Input, PageHeader, Spinner, contrastRatio } from "@yadunex/ui";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

interface Profile {
  slug: string;
  legal_name: string;
  display_name: string;
  institute_type: string;
  status: string;
  branding: { primary_color?: string };
  default_timezone: string;
  default_currency: string;
  default_locale: string;
}

export default function Institute() {
  const { can, me, reload: reloadContext } = useApp();
  const { data, reload } = useLoad(() => api.get<Profile>("/institute"), []);
  const [name, setName] = useState("");
  const [color, setColor] = useState("#1d4ed8");
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  useEffect(() => {
    if (data) {
      setName(data.display_name);
      setColor(data.branding.primary_color ?? "#1d4ed8");
    }
  }, [data]);
  if (!data) return <Spinner />;
  const editable = can("institute.profile.update") && !me.institute?.read_only;
  const ratio = contrastRatio(color, "#ffffff");

  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.patch("/institute", { display_name: name, branding: { ...data.branding, primary_color: color } });
      setMessage({ tone: "success", text: "Saved." });
      await Promise.all([reload(), reloadContext()]);
    } catch (err) {
      setMessage({ tone: "danger", text: errorText(err) });
    }
  };

  return (
    <>
      <PageHeader title="Institute profile" subtitle={`${data.legal_name} · ${data.slug}`} />
      {message ? <div className="mb-4"><Banner tone={message.tone}>{message.text}</Banner></div> : null}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card title="Branding">
          <form onSubmit={save} className="flex flex-col gap-4">
            <Field label="Display name">{(p) => <Input {...p} disabled={!editable} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
            <Field label="Primary colour"
              hint={ratio < 4.5 ? `Contrast with white text is ${ratio.toFixed(1)}:1. A darker accessible shade will be used automatically.` : "Meets WCAG AA contrast with white text."}>
              {(p) => <Input {...p} type="color" disabled={!editable} className="h-10 w-24 p-1" value={color} onChange={(e) => setColor(e.target.value)} />}
            </Field>
            {editable ? <div><Button type="submit">Save</Button></div> : null}
          </form>
        </Card>
        <Card title="Defaults">
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-text-muted">Type</dt><dd className="capitalize">{data.institute_type}</dd>
            <dt className="text-text-muted">Time zone</dt><dd>{data.default_timezone}</dd>
            <dt className="text-text-muted">Currency</dt><dd>{data.default_currency}</dd>
            <dt className="text-text-muted">Locale</dt><dd>{data.default_locale}</dd>
          </dl>
        </Card>
      </div>
    </>
  );
}
