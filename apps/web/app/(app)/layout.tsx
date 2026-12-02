"use client";

import type { MeContext } from "@yadunex/api-client";
import { Banner, Button, Dialog, Select, Spinner, brandVariables } from "@yadunex/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type CSSProperties, useCallback, useEffect, useMemo, useState } from "react";
import { CAMPUS_KEY, api } from "@/lib/api";
import { AppContext, type AppState } from "@/lib/context";
import { errorText } from "@/lib/hooks";

export default function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<MeContext | null>(null);
  const [campusId, setCampusId] = useState<string | null>(null);
  const [switchTarget, setSwitchTarget] = useState<{ id: string; name: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    const ctx = await api.get<MeContext>("/me/context");
    if (!ctx.institute) {
      router.replace("/login");
      return;
    }
    const stored = window.localStorage.getItem(CAMPUS_KEY);
    const valid = ctx.campuses?.some((c) => c.id === stored) ? stored : null;
    if (!valid) window.localStorage.removeItem(CAMPUS_KEY);
    setCampusId(valid);
    setMe(ctx);
  }, [router]);

  useEffect(() => {
    reload().catch(() => router.replace("/login"));
  }, [reload, router]);

  const state = useMemo<AppState | null>(() => {
    if (!me) return null;
    const perms = new Set(me.permissions ?? []);
    return {
      me,
      campusId,
      setCampus: (id) => {
        if (id) window.localStorage.setItem(CAMPUS_KEY, id);
        else window.localStorage.removeItem(CAMPUS_KEY);
        setCampusId(id);
      },
      can: (p) => perms.has(p),
      reload,
    };
  }, [me, campusId, reload]);

  if (!state || !me?.institute) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner />
      </div>
    );
  }

  const institute = me.institute;
  const others = me.memberships.filter((m) => m.institute_id !== institute.id);

  async function confirmSwitch() {
    if (!switchTarget) return;
    try {
      await api.post("/auth/switch-institute", { institute_id: switchTarget.id });
      window.localStorage.removeItem(CAMPUS_KEY);
      window.location.assign("/"); // full reload: no state from the previous institute survives
    } catch (e) {
      setError(errorText(e));
      setSwitchTarget(null);
    }
  }

  async function logout() {
    await api.post("/auth/logout").catch(() => undefined);
    window.localStorage.removeItem(CAMPUS_KEY);
    router.replace("/login");
  }

  return (
    <AppContext.Provider value={state}>
      <div style={brandVariables(institute.branding.primary_color) as CSSProperties} className="min-h-screen">
        <header className="sticky top-0 z-10 flex flex-wrap items-center gap-3 border-b border-border bg-surface px-4 py-2.5">
          <span className="text-sm font-bold tracking-widest text-brand">YADUNEX</span>
          <span aria-hidden className="text-border">|</span>
          {others.length ? (
            <Select
              aria-label="Institute"
              className="!w-auto"
              value={institute.id}
              onChange={(e) => {
                const m = me.memberships.find((x) => x.institute_id === e.target.value);
                if (m) setSwitchTarget({ id: m.institute_id, name: m.name });
              }}
            >
              {me.memberships.map((m) => (
                <option key={m.institute_id} value={m.institute_id}>
                  {m.name}
                </option>
              ))}
            </Select>
          ) : (
            <span className="font-medium">{institute.name}</span>
          )}
          {me.campuses && me.campuses.length > 0 ? (
            <Select
              aria-label="Campus"
              className="!w-auto"
              value={campusId ?? ""}
              onChange={(e) => state.setCampus(e.target.value || null)}
            >
              {me.campuses.length > 1 || me.roles?.some((r) => r.scope.type === "institute") ? (
                <option value="">All my campuses</option>
              ) : null}
              {me.campuses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          ) : null}
          <div className="ml-auto flex items-center gap-3 text-sm">
            <span className="text-text-muted">{me.profile?.display_name || me.user.email}</span>
            <Button variant="secondary" onClick={() => void logout()}>
              Sign out
            </Button>
          </div>
        </header>

        <div className="flex">
          <nav aria-label="Main" className="hidden w-56 shrink-0 border-r border-border bg-surface p-3 md:block">
            <ul className="flex flex-col gap-1">
              <NavLink href="/" label="Dashboard" active={pathname === "/"} />
              {(me.navigation ?? []).map((n) => (
                <NavLink key={n.key} href={n.path} label={n.label}
                  active={pathname === n.path || (n.path !== "/" && pathname.startsWith(n.path + "/"))} />
              ))}
            </ul>
          </nav>
          <main className="min-w-0 flex-1 p-6">
            <div className="mb-4 flex flex-col gap-2">
              {institute.read_only ? (
                <Banner tone="warning">
                  This institute is in read-only mode. You can view and export records, but changes are disabled.
                  {me.billing ? <> <Link className="underline" href="/billing">Review your plan</Link>.</> : null}
                </Banner>
              ) : null}
              {me.billing?.status === "trialing" && me.billing.trial_ends_at ? (
                <Banner tone="info">
                  Free trial: {Math.max(0, Math.ceil((new Date(me.billing.trial_ends_at).getTime() - Date.now()) / 86400000))} days left.{" "}
                  <Link className="underline" href="/billing">Choose a plan</Link>
                </Banner>
              ) : null}
              {me.billing && ["past_due", "grace"].includes(me.billing.status) ? (
                <Banner tone="warning">
                  A payment is overdue.{" "}
                  {me.billing.grace_ends_at ? `Access becomes read-only on ${new Date(me.billing.grace_ends_at).toLocaleDateString()}. ` : ""}
                  <Link className="underline" href="/billing">View invoices</Link>
                </Banner>
              ) : null}
              {error ? <Banner tone="danger">{error}</Banner> : null}
            </div>
            {/* key forces pages to refetch when the active campus changes */}
            <div key={campusId ?? "all"}>{children}</div>
          </main>
        </div>
      </div>

      <Dialog
        open={switchTarget !== null}
        title="Switch institute?"
        onClose={() => setSwitchTarget(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setSwitchTarget(null)}>Cancel</Button>
            <Button onClick={() => void confirmSwitch()}>Switch</Button>
          </>
        }
      >
        <p className="text-sm">
          You are switching from <strong>{institute.name}</strong> to <strong>{switchTarget?.name}</strong>. Any
          unsaved changes on this page will be lost.
        </p>
      </Dialog>
    </AppContext.Provider>
  );
}

function NavLink({ href, label, active }: { href: string; label: string; active: boolean }) {
  return (
    <li>
      <Link
        href={href}
        aria-current={active ? "page" : undefined}
        className={`block rounded-md px-3 py-2 text-sm ${active ? "bg-brand text-on-brand" : "text-text hover:bg-surface-sunken"}`}
      >
        {label}
      </Link>
    </li>
  );
}
