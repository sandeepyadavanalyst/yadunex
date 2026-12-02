"use client";

import type { PlatformInstitute } from "@yadunex/api-client";
import { Badge, Banner, Button, Card, Dialog, Field, Input, PageHeader, Spinner } from "@yadunex/ui";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";
import { SubscriptionPanel } from "./SubscriptionPanel";

type Transition = "activate" | "suspend" | "deactivate";
// "Activate" only releases a manual hold; billing suspensions are resolved through the subscription.
const ACTIONS: Record<string, Transition[]> = {
  active: ["suspend", "deactivate"],
  trialing: ["suspend", "deactivate"],
  suspended: ["activate", "deactivate"],
  deactivated: ["activate"],
  pending: ["activate", "deactivate"],
};
const EXPLAIN: Record<Transition, string> = {
  activate: "Restores full access for the institute.",
  suspend: "The institute becomes read-only: users can view and export but not change anything.",
  deactivate: "All users of this institute are signed out and cannot sign in. Data is retained.",
};

export default function InstituteDetail() {
  const { id } = useParams<{ id: string }>();
  const { data, reload, error } = useLoad(() => api.get<PlatformInstitute>(`/platform/institutes/${id}`), [id]);
  const [action, setAction] = useState<Transition | null>(null);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  if (error) return <Banner tone="danger">{error.status === 404 ? "Institute not found." : error.message}</Banner>;
  if (!data) return <Spinner />;

  const run = async () => {
    if (!action) return;
    try {
      await api.post(`/platform/institutes/${id}:${action}`, { reason });
      setAction(null);
      setReason("");
      await reload();
    } catch (err) {
      setAction(null);
      setMessage(errorText(err));
    }
  };

  return (
    <>
      <PageHeader title={data.display_name} subtitle={data.legal_name}
        actions={(ACTIONS[data.status] ?? []).filter((a) => a !== "activate" || data.status_hold || data.status === "pending").map((a) => (
          <Button key={a} variant={a === "activate" ? "primary" : a === "suspend" ? "secondary" : "danger"} onClick={() => setAction(a)}>
            {a[0]!.toUpperCase() + a.slice(1)}
          </Button>
        ))} />
      {message ? <div className="mb-4"><Banner tone="danger">{message}</Banner></div> : null}
      <Card title="Tenant">
        <dl className="grid max-w-xl grid-cols-2 gap-y-2 text-sm">
          <dt className="text-text-muted">Status</dt><dd><Badge>{data.status}</Badge></dd>
          {data.status_reason ? (<><dt className="text-text-muted">Last status reason</dt><dd>{data.status_reason}</dd></>) : null}
          <dt className="text-text-muted">Subdomain</dt><dd className="font-mono">{data.slug}</dd>
          <dt className="text-text-muted">Type</dt><dd className="capitalize">{data.institute_type}</dd>
          <dt className="text-text-muted">Time zone</dt><dd>{data.default_timezone}</dd>
          <dt className="text-text-muted">Currency</dt><dd>{data.default_currency}</dd>
          <dt className="text-text-muted">Tenant ID</dt><dd className="font-mono text-xs">{data.id}</dd>
        </dl>
      </Card>
      <SubscriptionPanel instituteId={id} onChange={() => void reload()} />
      <Dialog open={action !== null} title={`${action ? action[0]!.toUpperCase() + action.slice(1) : ""} ${data.display_name}?`}
        onClose={() => setAction(null)}
        footer={<><Button variant="secondary" onClick={() => setAction(null)}>Cancel</Button>
          <Button variant={action === "activate" ? "primary" : "danger"} disabled={!reason.trim()} onClick={() => void run()}>Confirm</Button></>}>
        <p className="mb-3 text-sm">{action ? EXPLAIN[action] : ""}</p>
        <Field label="Reason (recorded in the platform audit log)">{(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} />}</Field>
      </Dialog>
    </>
  );
}
