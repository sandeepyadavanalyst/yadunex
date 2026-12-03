"use client";

import type { LoginResult, MembershipSummary } from "@yadunex/api-client";
import { Banner, Button, Field, Input } from "@yadunex/ui";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

type Step = "credentials" | "mfa" | "institute";

function safeNext(next: string | null) {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [step, setStep] = useState<Step>("credentials");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [memberships, setMemberships] = useState<MembershipSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function afterAuth(result: LoginResult) {
    const list = result.memberships ?? [];
    if (result.institute_id) return router.replace(safeNext(params.get("next")));
    if (list.length === 1 && list[0]) return choose(list[0].institute_id);
    if (list.length === 0) {
      setError("Your account is not linked to any active institute. Contact your institute administrator.");
      return;
    }
    setMemberships(list);
    setStep("institute");
  }

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const submitCredentials = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const r = await api.post<LoginResult>("/auth/login", { identifier, password, client_type: "web" });
      if (r.mfa_required) setStep("mfa");
      else await afterAuth(r);
    });
  };

  const submitMfa = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => afterAuth(await api.post<LoginResult>("/auth/mfa/verify", { code, client_type: "web" })));
  };

  async function choose(instituteId: string) {
    await run(async () => {
      await api.post("/auth/switch-institute", { institute_id: instituteId });
      window.localStorage.removeItem("yx.activeCampus");
      router.replace(safeNext(params.get("next")));
    });
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6 shadow-md">
        <p className="text-sm font-semibold tracking-widest text-brand">YADUNEX</p>
        <h1 className="mb-5 mt-1 text-xl font-semibold">
          {step === "credentials" ? "Sign in" : step === "mfa" ? "Verification code" : "Choose institute"}
        </h1>
        {error ? (
          <div className="mb-4">
            <Banner tone="danger">{error}</Banner>
          </div>
        ) : null}

        {step === "credentials" && (
          <form onSubmit={submitCredentials} className="flex flex-col gap-4">
            <Field label="Email or phone">
              {(p) => (
                <Input {...p} autoComplete="username" required value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)} />
              )}
            </Field>
            <Field label="Password">
              {(p) => (
                <Input {...p} type="password" autoComplete="current-password" required value={password}
                  onChange={(e) => setPassword(e.target.value)} />
              )}
            </Field>
            <Button type="submit" busy={busy}>Sign in</Button>
            <Link href="/forgot-password" className="text-center text-sm text-brand hover:underline">
              Forgot your password?
            </Link>
          </form>
        )}

        {step === "mfa" && (
          <form onSubmit={submitMfa} className="flex flex-col gap-4">
            <Field label="6-digit code from your authenticator app">
              {(p) => (
                <Input {...p} inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required
                  value={code} onChange={(e) => setCode(e.target.value)} />
              )}
            </Field>
            <Button type="submit" busy={busy}>Verify</Button>
          </form>
        )}

        {step === "institute" && (
          <ul className="flex flex-col gap-2" aria-label="Your institutes">
            {memberships.map((m) => (
              <li key={m.institute_id}>
                <button
                  type="button"
                  onClick={() => void choose(m.institute_id)}
                  className="w-full rounded-md border border-border px-4 py-3 text-left hover:bg-surface-sunken"
                >
                  <span className="block font-medium">{m.name}</span>
                  <span className="text-sm capitalize text-text-muted">{m.member_type}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
