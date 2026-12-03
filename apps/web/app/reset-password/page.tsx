"use client";

import { Banner, Button, Field, FormErrors, Input } from "@yadunex/ui";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useEffect, useState } from "react";
import { ApiError } from "@yadunex/api-client";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

function ResetForm() {
  const params = useSearchParams();
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [expired, setExpired] = useState(false);

  // Read the token once, then drop it from the address bar so it isn't kept in history or shared screenshots.
  useEffect(() => {
    const t = params.get("token");
    if (t) {
      setToken(t);
      window.history.replaceState(null, "", "/reset-password");
    }
  }, [params]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (password.length < 10) errs.password = "Use at least 10 characters.";
    if (password !== confirm) errs.confirm = "The passwords don't match.";
    setErrors(errs);
    if (Object.keys(errs).length || !token) return;
    setBusy(true);
    try {
      await api.post("/auth/password/reset", { token, password });
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setExpired(true);
      else setErrors({ password: errorText(err) });
    } finally {
      setBusy(false);
    }
  }

  const invalid = expired || (token === null && !params.get("token"));
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6 shadow-md">
        <p className="text-sm font-semibold tracking-widest text-brand">YADUNEX</p>
        <h1 className="mt-1 mb-4 text-xl font-semibold">Choose a new password</h1>
        {done ? (
          <div className="flex flex-col gap-4">
            <Banner tone="success">Your password was changed. For your security you&apos;ve been signed out everywhere.</Banner>
            <Link href="/login" className="rounded-md bg-brand px-4 py-2 text-center text-sm font-medium text-on-brand">
              Sign in
            </Link>
          </div>
        ) : invalid ? (
          <div className="flex flex-col gap-4">
            <Banner tone="warning">This reset link is invalid or has expired. Links work once and last an hour.</Banner>
            <Link href="/forgot-password" className="text-sm text-brand hover:underline">
              Send a new link
            </Link>
          </div>
        ) : (
          <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
            <FormErrors errors={errors} />
            <Field label="New password" error={errors.password} hint="At least 10 characters. A short sentence works well.">
              {(p) => <Input {...p} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />}
            </Field>
            <Field label="Confirm new password" error={errors.confirm}>
              {(p) => <Input {...p} type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />}
            </Field>
            <Button type="submit" busy={busy}>
              Change password
            </Button>
          </form>
        )}
      </div>
    </main>
  );
}

export default function ResetPassword() {
  return (
    <Suspense>
      <ResetForm />
    </Suspense>
  );
}
