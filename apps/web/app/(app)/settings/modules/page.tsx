"use client";

import type { ModuleInfo, Page } from "@yadunex/api-client";
import { ApiError } from "@yadunex/api-client";
import { Badge, Banner, Button, DataTable, PageHeader, useConfirm } from "@yadunex/ui";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";

export default function Modules() {
  const { can, me, reload: reloadContext } = useApp();
  const confirm = useConfirm();
  const { data, reload, loading } = useLoad(() => api.get<Page<ModuleInfo>>("/modules"), []);
  const [message, setMessage] = useState<{ tone: "danger" | "success" | "warning"; text: string; deps?: string } | null>(null);
  const editable = can("modules.module.configure") && !me.institute?.read_only;

  const toggle = async (m: ModuleInfo, withDependencies = false) => {
    if (
      m.enabled &&
      !(await confirm({
        title: `Disable ${m.name}?`,
        description: "People lose access to its pages straight away. Its data is kept and comes back when you enable it again.",
        confirmLabel: "Disable module",
      }))
    )
      return;
    setMessage(null);
    try {
      if (m.enabled) await api.post(`/modules/${m.code}:disable`);
      else await api.post(`/modules/${m.code}:enable`, { with_dependencies: withDependencies });
      setMessage({ tone: "success", text: `${m.name} ${m.enabled ? "disabled. Its data is kept." : "enabled."}` });
      await Promise.all([reload(), reloadContext()]);
    } catch (err) {
      const missing = err instanceof ApiError ? (err.problem.meta?.missing_dependencies as string[] | undefined) : undefined;
      setMessage({ tone: missing ? "warning" : "danger", text: errorText(err), deps: missing ? m.code : undefined });
    }
  };

  const optional = (data?.data ?? []).filter((m) => m.toggleable);
  return (
    <>
      <PageHeader title="Modules" subtitle="Turn optional modules on or off for your institute. Disabling a module never deletes its data." />
      {message ? (
        <div className="mb-4">
          <Banner tone={message.tone}>
            {message.text}{" "}
            {message.deps ? (
              <Button variant="secondary" className="ml-2"
                onClick={() => { const m = optional.find((x) => x.code === message.deps); if (m) void toggle(m, true); }}>
                Enable with dependencies
              </Button>
            ) : null}
          </Banner>
        </div>
      ) : null}
      <DataTable
        caption="Modules"
        loading={loading}
        rows={optional}
        rowKey={(m) => m.code}
        empty="No optional modules."
        columns={[
          { key: "name", header: "Module", render: (m) => <span className="font-medium">{m.name}</span> },
          { key: "tier", header: "Tier", render: (m) => <span className="capitalize">{m.tier}</span> },
          { key: "deps", header: "Requires", render: (m) => <span className="text-text-muted">{m.depends_on.join(", ") || "—"}</span> },
          {
            key: "status", header: "Status",
            render: (m) => (
              <div className="flex gap-1">
                <Badge>{m.enabled ? "enabled" : "disabled"}</Badge>
                {!m.entitled ? <Badge tone="warning">not in your plan</Badge> : null}
                {!m.implemented ? <Badge tone="neutral">coming soon</Badge> : null}
              </div>
            ),
          },
          {
            key: "action", header: "", className: "text-right",
            render: (m) => (!m.entitled ? (
              can("billing.subscription.view") ? <a className="text-sm text-brand underline" href="/billing">Upgrade</a> : null
            ) : editable ? (
              <Button variant={m.enabled ? "secondary" : "primary"} onClick={() => void toggle(m)}>
                {m.enabled ? "Disable" : "Enable"}
              </Button>
            ) : null),
          },
        ]}
      />
    </>
  );
}
