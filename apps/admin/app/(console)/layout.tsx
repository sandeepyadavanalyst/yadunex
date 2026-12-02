"use client";

import { ApiError, type MeContext } from "@yadunex/api-client";
import { Button, Spinner } from "@yadunex/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const NAV = [
  { href: "/", label: "Dashboard" },
  { href: "/institutes", label: "Institutes" },
  { href: "/billing", label: "Billing" },
  { href: "/plans", label: "Plans" },
  { href: "/modules", label: "Module catalog" },
  { href: "/audit", label: "Platform audit" },
];

export default function ConsoleShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<MeContext | null>(null);
  const [denied, setDenied] = useState(false);

  useEffect(() => {
    (async () => {
      const ctx = await api.get<MeContext>("/me/context");
      try {
        await api.get("/platform/dashboard"); // proves staff membership + MFA before rendering anything
        setMe(ctx);
      } catch (e) {
        if (e instanceof ApiError && e.code === "MFA_REQUIRED") router.replace("/mfa-setup");
        else setDenied(true);
      }
    })().catch(() => router.replace("/login"));
  }, [router]);

  const logout = async () => {
    await api.post("/auth/logout").catch(() => undefined);
    router.replace("/login");
  };

  if (denied)
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-4 text-center">
        <p className="text-lg font-semibold">This account is not platform staff.</p>
        <Button variant="secondary" onClick={() => void logout()}>Sign out</Button>
      </main>
    );
  if (!me)
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner />
      </div>
    );

  return (
    <div className="min-h-screen">
      <header className="flex items-center gap-4 bg-slate-900 px-5 py-3 text-white">
        <span className="text-sm font-bold tracking-widest">YADUNEX</span>
        <span className="rounded bg-amber-400 px-2 py-0.5 text-xs font-semibold text-slate-900">PLATFORM CONSOLE</span>
        <nav aria-label="Main" className="ml-4 flex gap-1">
          {NAV.map((n) => {
            const active = n.href === "/" ? pathname === "/" : pathname.startsWith(n.href);
            return (
              <Link key={n.href} href={n.href} aria-current={active ? "page" : undefined}
                className={`rounded-md px-3 py-1.5 text-sm ${active ? "bg-white/15" : "text-slate-300 hover:text-white"}`}>
                {n.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span className="text-slate-300">{me.user.email}</span>
          <button onClick={() => void logout()} className="rounded-md border border-white/30 px-3 py-1.5 hover:bg-white/10">
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl p-6">{children}</main>
    </div>
  );
}
