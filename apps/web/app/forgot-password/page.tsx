"use client";

import { Banner, Button, Field, Input } from "@yadunex/ui";
import Link from "next/link";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

export default function ForgotPassword() {
  const [identifier, setIdentifier] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/password/forgot", { identifier });
      setSent(true);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6 shadow-md">
        <p className="text-sm font-semibold tracking-widest text-brand">YADUNEX</p>
        <h1 className="mt-1 mb-2 text-xl font-semibold">Reset your password</h1>
        {sent ? (
          <div className="flex flex-col gap-4">
            <Banner tone="success">
              If an account exists for <strong>{identifier}</strong>, we&apos;ve emailed a link to reset the password. It works once and
              expires in an hour.
            </Banner>
            <p className="text-sm text-text-muted">Didn&apos;t get it? Check spam, or ask your institute administrator.</p>
            <Link href="/login" className="text-sm text-brand hover:underline">
              Back to sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={submit} className="flex flex-col gap-4">
            <p className="text-sm text-text-muted">Enter the email you sign in with and we&apos;ll send you a reset link.</p>
            {error ? <Banner tone="danger">{error}</Banner> : null}
            <Field label="Email">
              {(p) => (
                <Input {...p} type="email" autoComplete="username" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
              )}
            </Field>
            <Button type="submit" busy={busy}>
              Send reset link
            </Button>
            <Link href="/login" className="text-center text-sm text-brand hover:underline">
              Back to sign in
            </Link>
          </form>
        )}
      </div>
    </main>
  );
}
