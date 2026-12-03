"use client";

import type { AppNotification } from "@yadunex/api-client";
import { Button, EmptyState, PageHeader, PageSkeleton, Tabs, useToast } from "@yadunex/ui";
import { BellOff } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { errorText, useLoad } from "@/lib/hooks";
import { timeAgo } from "@/lib/time";

const LEVEL_LABEL = { action: "Needs your action", warning: "Warning", info: "Update" } as const;

export default function Notifications() {
  const toast = useToast();
  const [filter, setFilter] = useState("all");
  const list = useLoad(
    () => api.get<{ data: AppNotification[]; unread: number }>("/me/notifications", { limit: 100, unread: filter === "unread" ? 1 : undefined }),
    [filter],
  );

  async function markRead(ids?: string[]) {
    try {
      await api.post("/me/notifications:read", ids ? { ids } : {});
      await list.reload();
      window.dispatchEvent(new Event("yx:notifications")); // refresh the bell
    } catch (e) {
      toast.error("Couldn't update notifications", errorText(e));
    }
  }

  if (!list.data) return <PageSkeleton rows={5} />;
  const items = list.data.data;
  return (
    <>
      <PageHeader
        title="Notifications"
        subtitle={list.data.unread ? `${list.data.unread} unread` : "You're all caught up"}
        actions={list.data.unread ? <Button variant="secondary" onClick={() => void markRead()}>Mark all read</Button> : null}
      />
      <Tabs
        label="Filter notifications"
        value={filter}
        onChange={setFilter}
        tabs={[
          { value: "all", label: "All" },
          { value: "unread", label: "Unread", count: list.data.unread },
        ]}
      />
      {items.length === 0 ? (
        <EmptyState icon={<BellOff size={32} />} title={filter === "unread" ? "No unread notifications" : "No notifications yet"}>
          Approvals waiting for you and updates on your requests appear here.
        </EmptyState>
      ) : (
        <ul className="overflow-hidden rounded-lg border border-border bg-surface">
          {items.map((n) => (
            <li key={n.id} className="flex items-start gap-3 border-b border-border px-4 py-3 last:border-0">
              <span
                aria-hidden
                className={`mt-1.5 size-2 shrink-0 rounded-full ${n.read_at ? "bg-transparent" : n.level === "action" ? "bg-warning" : "bg-brand"}`}
              />
              <div className="min-w-0 flex-1">
                <p className={`text-sm ${n.read_at ? "" : "font-medium"}`}>
                  {n.link ? (
                    <Link href={n.link} className="hover:underline" onClick={() => (n.read_at ? undefined : void markRead([n.id]))}>
                      {n.title}
                    </Link>
                  ) : (
                    n.title
                  )}
                  {!n.read_at ? <span className="sr-only"> (unread)</span> : null}
                </p>
                {n.body ? <p className="text-sm text-text-muted">{n.body}</p> : null}
                <p className="mt-0.5 text-xs text-text-muted">
                  {LEVEL_LABEL[n.level]} · <time dateTime={n.created_at}>{timeAgo(n.created_at)}</time>
                </p>
              </div>
              {!n.read_at ? (
                <Button variant="ghost" onClick={() => void markRead([n.id])}>
                  Mark read
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
