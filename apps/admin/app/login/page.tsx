"use client";

import type { LoginResult } from "@yadunex/api-client";
import { Banner, Button, Field, Input } from "@yadunex/ui";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

export default function Login() {
  const router = useRouter();
  const [step, setStep] = useState<"credentials" | "mfa">("credentials");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (step === "credentials") {
        const r = await api.post<LoginResult>("/auth/login", { identifier, password });
        if (r.mfa_required) {
          setStep("mfa");
          return;
        }
      } else {
        await api.post("/auth/mfa/verify", { code });
      }
      router.replace("/");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-900 p-4">
      <form onSubmit={submit} className="flex w-full max-w-sm flex-col gap-4 rounded-lg bg-surface p-6 shadow-xl">
        <div>
          <p className="text-xs font-semibold tracking-widest text-text-muted">YADUNEX</p>
          <h1 className="text-xl font-semibold">Platform console</h1>
        </div>
        {error ? <Banner tone="danger">{error}</Banner> : null}
        {step === "credentials" ? (
          <>
            <Field label="Email">{(p) => <Input {...p} type="email" autoComplete="username" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} />}</Field>
            <Field label="Password">{(p) => <Input {...p} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
          </>
        ) : (
          <Field label="Authenticator code">
            {(p) => <Input {...p} inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value)} />}
          </Field>
        )}
        <Button type="submit" busy={busy}>{step === "credentials" ? "Sign in" : "Verify"}</Button>
        <p className="text-xs text-text-muted">Restricted to platform staff. All activity is audited.</p>
      </form>
    </main>
  );
}
