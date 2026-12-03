"use client";

import type { AppNotification, MeContext, NavItem, SearchResults, ThemePreference } from "@yadunex/api-client";
import {
  Avatar,
  Banner,
  Breadcrumbs,
  Button,
  CommandPalette,
  type CommandGroup,
  ConfirmProvider,
  Dialog,
  Drawer,
  Kbd,
  NavIcon,
  PageSkeleton,
  Popover,
  Select,
  ToastProvider,
  applyBrand,
  formatDate,
} from "@yadunex/ui";
import { applyTheme, readTheme, watchSystemTheme } from "@yadunex/ui/theme";
import { Bell, ChevronsLeft, ChevronsRight, LogOut, Menu, Monitor, Moon, Search, Sun, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { CAMPUS_KEY, api } from "@/lib/api";
import { AppContext, type AppState, CrumbContext } from "@/lib/context";
import { errorText } from "@/lib/hooks";
import { activeNav, crumbsFor, groupNavigation } from "@/lib/nav";
import { chooseTheme } from "@/lib/theme";
import { timeAgo } from "@/lib/time";

const SIDEBAR_KEY = "yx.sidebar";
const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
const SEARCH_ICON: Record<string, string> = { students: "users", applications: "inbox", sections: "book", faculty: "user-check", staff: "briefcase" };

export default function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<MeContext | null>(null);
  const [campusId, setCampusId] = useState<string | null>(null);
  const [switchTarget, setSwitchTarget] = useState<{ id: string; name: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const [crumb, setCrumb] = useState<string | null>(null);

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
    // The account's saved theme wins over this browser's: it follows the user across devices.
    const saved = ctx.user.preferences?.theme;
    if (saved && saved !== readTheme()) applyTheme(saved);
    setMe(ctx);
  }, [router]);

  useEffect(() => {
    reload().catch(() => router.replace("/login"));
  }, [reload, router]);
  useEffect(() => {
    setCollapsed(window.localStorage.getItem(SIDEBAR_KEY) === "collapsed");
    return watchSystemTheme();
  }, []);
  useEffect(() => applyBrand(me?.institute?.branding.primary_color), [me?.institute?.branding.primary_color]);
  useEffect(() => setDrawer(false), [pathname]);

  // Ctrl/⌘+K toggles the palette; "/" opens it when not typing in a field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && e.target.closest("input, textarea, select, [contenteditable]");
      if ((e.key === "k" || e.key === "K") && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setPalette((p) => !p);
      } else if (e.key === "/" && !typing) {
        e.preventDefault();
        setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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

  const nav: NavItem[] = useMemo(
    () => [{ key: "dashboard", label: "Dashboard", path: "/", icon: "dashboard", group: "" }, ...(me?.navigation ?? [])],
    [me?.navigation],
  );

  const logout = useCallback(async () => {
    await api.post("/auth/logout").catch(() => undefined);
    window.localStorage.removeItem(CAMPUS_KEY);
    router.replace("/login");
  }, [router]);

  const searchRemote = useCallback(
    async (q: string): Promise<CommandGroup[]> => {
      const r = await api.get<SearchResults>("/search", { q });
      return r.groups.map((g) => ({
        label: g.label,
        items: g.results.map((res) => ({
          id: `${g.key}-${res.id}`,
          label: res.title,
          hint: res.subtitle,
          icon: <NavIcon name={SEARCH_ICON[g.key] ?? "file"} />,
          run: () => router.push(res.url),
        })),
      }));
    },
    [router],
  );

  if (!state || !me?.institute) {
    return (
      <div className="min-h-screen p-6">
        <PageSkeleton />
      </div>
    );
  }

  const institute = me.institute;
  const others = me.memberships.filter((m) => m.institute_id !== institute.id);
  const groups = groupNavigation(nav);
  const current = activeNav(nav, pathname);
  const displayName = me.profile?.display_name || me.user.email || "You";

  const toggleCollapsed = () => {
    const next = !collapsed;
    setCollapsed(next);
    window.localStorage.setItem(SIDEBAR_KEY, next ? "collapsed" : "expanded");
  };

  const commands: CommandGroup[] = [
    {
      label: "Go to",
      items: nav.map((n) => ({
        id: `nav-${n.key}`,
        label: n.label,
        hint: n.group || undefined,
        keywords: n.path,
        icon: <NavIcon name={n.icon} />,
        run: () => router.push(n.path),
      })),
    },
    {
      label: "Actions",
      items: [
        { id: "profile", label: "My profile & security", keywords: "account password mfa sessions", icon: <UserRound size={18} />, run: () => router.push("/profile") },
        { id: "notifications", label: "Notifications", keywords: "inbox alerts", icon: <Bell size={18} />, run: () => router.push("/notifications") },
        { id: "theme-light", label: "Theme: light", keywords: "appearance", icon: <Sun size={18} />, run: () => chooseTheme("light") },
        { id: "theme-dark", label: "Theme: dark", keywords: "appearance night", icon: <Moon size={18} />, run: () => chooseTheme("dark") },
        { id: "theme-system", label: "Theme: match system", keywords: "appearance auto", icon: <Monitor size={18} />, run: () => chooseTheme("system") },
        ...others.map((m) => ({
          id: `switch-${m.institute_id}`,
          label: `Switch to ${m.name}`,
          keywords: "institute",
          icon: <NavIcon name="building" />,
          run: () => setSwitchTarget({ id: m.institute_id, name: m.name }),
        })),
        { id: "logout", label: "Sign out", icon: <LogOut size={18} />, run: () => void logout() },
      ],
    },
  ];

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

  const navList = (compact: boolean) => (
    <div className="flex flex-col gap-4">
      {groups.map((g) => (
        <div key={g.label || "top"}>
          {g.label && !compact ? (
            <p className="mb-1 px-3 text-xs font-medium tracking-wide text-text-muted uppercase">{g.label}</p>
          ) : g.label ? (
            <hr className="mx-2 mb-2 border-border" />
          ) : null}
          <ul className="flex flex-col gap-0.5">
            {g.items.map((n) => {
              const active = current?.key === n.key;
              return (
                <li key={n.key}>
                  <Link
                    href={n.path}
                    aria-current={active ? "page" : undefined}
                    title={compact ? n.label : undefined}
                    aria-label={compact ? n.label : undefined}
                    className={cx(
                      "flex items-center gap-3 rounded-md px-3 py-2 text-sm",
                      compact && "justify-center px-0",
                      active ? "bg-brand text-on-brand" : "text-text hover:bg-surface-sunken",
                    )}
                  >
                    <NavIcon name={n.icon} />
                    {compact ? null : <span className="truncate">{n.label}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </div>
  );

  return (
    <AppContext.Provider value={state}>
      <ToastProvider>
        <ConfirmProvider>
          <CrumbContext.Provider value={setCrumb}>
            <a
              href="#main"
              className="sr-only z-50 rounded-md bg-brand px-3 py-2 text-on-brand focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
            >
              Skip to main content
            </a>
            <div className="min-h-screen">
              <header
                data-print="hide"
                className="sticky top-0 z-30 flex h-[53px] items-center gap-2 border-b border-border bg-surface px-3 sm:gap-3 sm:px-4"
              >
                <button type="button" onClick={() => setDrawer(true)} aria-label="Open navigation" className="rounded-md p-2 hover:bg-surface-sunken md:hidden">
                  <Menu aria-hidden size={20} />
                </button>
                <Link href="/" className="hidden text-sm font-bold tracking-widest text-brand sm:inline">
                  YADUNEX
                </Link>
                <span aria-hidden className="hidden text-border sm:inline">
                  |
                </span>
                {others.length ? (
                  <Select
                    aria-label="Institute"
                    className="!w-auto max-w-[10rem] sm:max-w-none"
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
                  <span className="truncate font-medium">{institute.name}</span>
                )}
                {me.campuses && me.campuses.length > 0 ? (
                  <Select
                    aria-label="Campus"
                    className="hidden !w-auto sm:block"
                    value={campusId ?? ""}
                    onChange={(e) => state.setCampus(e.target.value || null)}
                  >
                    {me.campuses.length > 1 || me.roles?.some((r) => r.scope.type === "institute") ? <option value="">All my campuses</option> : null}
                    {me.campuses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </Select>
                ) : null}

                <button
                  type="button"
                  onClick={() => setPalette(true)}
                  className="ml-auto flex items-center gap-2 rounded-md border border-border bg-surface-sunken px-3 py-1.5 text-sm text-text-muted hover:border-border-strong lg:min-w-[16rem]"
                  aria-keyshortcuts="Control+K"
                >
                  <Search aria-hidden size={16} />
                  {/* Accessible name = visible text (WCAG 2.5.3); still "Search" when the label is visually hidden. */}
                  <span className="sr-only lg:not-sr-only">Search…</span>
                  <span className="ml-auto hidden lg:inline">
                    <Kbd>Ctrl K</Kbd>
                  </span>
                </button>
                <div className="flex items-center gap-1">
                  <NotificationBell />
                  <UserMenu name={displayName} email={me.user.email} onLogout={() => void logout()} />
                </div>
              </header>

              <div className="flex">
                <nav
                  aria-label="Main"
                  data-print="hide"
                  className={cx(
                    "sticky top-[53px] hidden h-[calc(100vh-53px)] shrink-0 flex-col justify-between overflow-y-auto border-r border-border bg-surface p-2 md:flex",
                    collapsed ? "w-16" : "w-60",
                  )}
                >
                  {navList(collapsed)}
                  <button
                    type="button"
                    onClick={toggleCollapsed}
                    aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                    aria-expanded={!collapsed}
                    className="mt-4 flex items-center justify-center gap-2 rounded-md px-3 py-2 text-sm text-text-muted hover:bg-surface-sunken"
                  >
                    {collapsed ? <ChevronsRight aria-hidden size={18} /> : <ChevronsLeft aria-hidden size={18} />}
                    {collapsed ? null : "Collapse"}
                  </button>
                </nav>
                <Drawer open={drawer} onClose={() => setDrawer(false)} title={institute.name}>
                  {me.campuses && me.campuses.length > 1 ? (
                    <Select aria-label="Campus" className="mb-3" value={campusId ?? ""} onChange={(e) => state.setCampus(e.target.value || null)}>
                      <option value="">All my campuses</option>
                      {me.campuses.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </Select>
                  ) : null}
                  <nav aria-label="Main (mobile)">{navList(false)}</nav>
                </Drawer>

                <main id="main" tabIndex={-1} className="min-w-0 flex-1 p-4 outline-none sm:p-6">
                  <Breadcrumbs
                    items={crumbsFor(nav, pathname, crumb)}
                    renderLink={(href, label, className) => (
                      <Link href={href} className={className}>
                        {label}
                      </Link>
                    )}
                  />
                  <div className="mb-4 flex flex-col gap-2 empty:hidden">
                    {institute.read_only ? (
                      <Banner tone="warning">
                        This institute is in read-only mode. You can view and export records, but changes are disabled.
                        {me.billing ? (
                          <>
                            {" "}
                            <Link className="underline" href="/billing">
                              Review your plan
                            </Link>
                            .
                          </>
                        ) : null}
                      </Banner>
                    ) : null}
                    {me.billing?.status === "trialing" && me.billing.trial_ends_at ? (
                      <Banner tone="info">
                        Free trial: {Math.max(0, Math.ceil((new Date(me.billing.trial_ends_at).getTime() - Date.now()) / 86400000))} days left.{" "}
                        <Link className="underline" href="/billing">
                          Choose a plan
                        </Link>
                      </Banner>
                    ) : null}
                    {me.billing && ["past_due", "grace"].includes(me.billing.status) ? (
                      <Banner tone="warning">
                        A payment is overdue. {me.billing.grace_ends_at ? `Access becomes read-only on ${formatDate(me.billing.grace_ends_at)}. ` : ""}
                        <Link className="underline" href="/billing">
                          View invoices
                        </Link>
                      </Banner>
                    ) : null}
                    {error ? <Banner tone="danger">{error}</Banner> : null}
                  </div>
                  {/* key forces pages to refetch when the active campus changes */}
                  <div key={campusId ?? "all"}>{children}</div>
                </main>
              </div>
            </div>

            <CommandPalette open={palette} onClose={() => setPalette(false)} commands={commands} search={searchRemote} />

            <Dialog
              open={switchTarget !== null}
              title="Switch institute?"
              onClose={() => setSwitchTarget(null)}
              footer={
                <>
                  <Button variant="secondary" onClick={() => setSwitchTarget(null)}>
                    Cancel
                  </Button>
                  <Button onClick={() => void confirmSwitch()}>Switch</Button>
                </>
              }
            >
              <p className="text-sm">
                You are switching from <strong>{institute.name}</strong> to <strong>{switchTarget?.name}</strong>. Any unsaved changes on this page
                will be lost.
              </p>
            </Dialog>
          </CrumbContext.Provider>
        </ConfirmProvider>
      </ToastProvider>
    </AppContext.Provider>
  );
}

const POLL_MS = 60_000;

function NotificationBell() {
  const router = useRouter();
  const [items, setItems] = useState<AppNotification[]>([]);
  const [unread, setUnread] = useState(0);

  const load = useCallback(async () => {
    try {
      const r = await api.get<{ data: AppNotification[]; unread: number }>("/me/notifications", { limit: 8 });
      setItems(r.data);
      setUnread(r.unread);
    } catch {
      /* the bell is best effort */
    }
  }, []);

  useEffect(() => {
    void load();
    const t = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, POLL_MS);
    window.addEventListener("focus", load);
    window.addEventListener("yx:notifications", load);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("focus", load);
      window.removeEventListener("yx:notifications", load);
    };
  }, [load]);

  async function open(n: AppNotification, close: () => void) {
    close();
    if (!n.read_at) {
      await api.post("/me/notifications:read", { ids: [n.id] }).catch(() => undefined);
      void load();
    }
    if (n.link) router.push(n.link);
  }

  return (
    <Popover
      label="Notifications"
      width="w-[min(22rem,calc(100vw-1.5rem))]"
      trigger={(p) => (
        <button
          type="button"
          {...p}
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
          className="relative rounded-md p-2 text-text-muted hover:bg-surface-sunken hover:text-text"
        >
          <Bell aria-hidden size={20} />
          {unread ? (
            <span className="absolute top-1 right-1 min-w-4 rounded-full bg-danger px-1 text-center text-[10px] leading-4 font-semibold text-on-danger">
              {unread > 9 ? "9+" : unread}
            </span>
          ) : null}
        </button>
      )}
    >
      {(close) => (
        <div>
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <p className="font-semibold">Notifications</p>
            {unread ? (
              <button
                type="button"
                className="text-xs text-brand hover:underline"
                onClick={async () => {
                  await api.post("/me/notifications:read", {}).catch(() => undefined);
                  void load();
                }}
              >
                Mark all read
              </button>
            ) : null}
          </div>
          {items.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-text-muted">You&apos;re all caught up.</p>
          ) : (
            <ul className="max-h-96 overflow-y-auto">
              {items.map((n) => (
                <li key={n.id} className="border-b border-border last:border-0">
                  <button type="button" onClick={() => void open(n, close)} className="flex w-full gap-3 px-4 py-3 text-left hover:bg-surface-sunken">
                    <span
                      aria-hidden
                      className={cx("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : n.level === "action" ? "bg-warning" : "bg-brand")}
                    />
                    <span className="min-w-0 flex-1">
                      <span className={cx("block text-sm", !n.read_at && "font-medium")}>
                        {n.title}
                        {!n.read_at ? <span className="sr-only"> (unread)</span> : null}
                      </span>
                      {n.body ? <span className="block truncate text-xs text-text-muted">{n.body}</span> : null}
                      <span className="block text-xs text-text-muted">{timeAgo(n.created_at)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="border-t border-border px-4 py-2 text-center">
            <Link href="/notifications" onClick={close} className="text-sm text-brand hover:underline">
              View all
            </Link>
          </div>
        </div>
      )}
    </Popover>
  );
}

function UserMenu({ name, email, onLogout }: { name: string; email: string | null; onLogout: () => void }) {
  const [theme, setTheme] = useState<ThemePreference>("system");
  useEffect(() => setTheme(readTheme()), []);
  const options: { value: ThemePreference; label: string; icon: ReactNode }[] = [
    { value: "light", label: "Light", icon: <Sun aria-hidden size={16} /> },
    { value: "dark", label: "Dark", icon: <Moon aria-hidden size={16} /> },
    { value: "system", label: "System", icon: <Monitor aria-hidden size={16} /> },
  ];
  return (
    <Popover
      label="Account"
      width="w-64"
      trigger={(p) => (
        <button type="button" {...p} aria-label={`Account menu for ${name}`} className="rounded-full p-0.5 hover:ring-2 hover:ring-border">
          <Avatar name={name} />
        </button>
      )}
    >
      {(close) => (
        <div className="py-2">
          <div className="border-b border-border px-4 pb-3">
            <p className="truncate font-medium">{name}</p>
            {email ? <p className="truncate text-xs text-text-muted">{email}</p> : null}
          </div>
          <Link href="/profile" onClick={close} className="flex items-center gap-2 px-4 py-2 text-sm hover:bg-surface-sunken">
            <UserRound aria-hidden size={16} /> Profile &amp; security
          </Link>
          <div className="px-4 py-2">
            <p id="theme-label" className="mb-1.5 text-xs text-text-muted">
              Theme
            </p>
            <div role="radiogroup" aria-labelledby="theme-label" className="grid grid-cols-3 gap-1 rounded-md bg-surface-sunken p-1">
              {options.map((o) => (
                <button
                  key={o.value}
                  type="button"
                  role="radio"
                  aria-checked={theme === o.value}
                  onClick={() => {
                    setTheme(o.value);
                    chooseTheme(o.value);
                  }}
                  className={cx(
                    "flex flex-col items-center gap-0.5 rounded px-1 py-1.5 text-xs",
                    theme === o.value ? "bg-surface text-text shadow-xs" : "text-text-muted hover:text-text",
                  )}
                >
                  {o.icon}
                  {o.label}
                </button>
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              close();
              onLogout();
            }}
            className="flex w-full items-center gap-2 border-t border-border px-4 py-2 text-left text-sm hover:bg-surface-sunken"
          >
            <LogOut aria-hidden size={16} /> Sign out
          </button>
        </div>
      )}
    </Popover>
  );
}
