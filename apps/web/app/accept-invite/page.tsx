"use client";

import { Banner, Button, Field, Input } from "@yadunex/ui";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

function AcceptInvite() {
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const [state, setState] = useState<"form" | "done">("form");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/auth/accept-invite", { token, password });
      setState("done");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-lg border border-border bg-surface p-6 shadow-sm">
        <h1 className="mb-2 text-xl font-semibold">Accept invitation</h1>
        {state === "done" ? (
          <div className="flex flex-col gap-4">
            <Banner tone="success">You&apos;re in. Sign in to continue.</Banner>
            <Link className="text-brand underline" href="/login">Go to sign in</Link>
          </div>
        ) : (
          <form onSubmit={submit} className="flex flex-col gap-4">
            <p className="text-sm text-text-muted">
              New to YADUNEX? Choose a password (at least 10 characters). Already have an account? Enter your existing
              password.
            </p>
            {error ? <Banner tone="danger">{error}</Banner> : null}
            <Field label="Password">
              {(p) => (
                <Input {...p} type="password" autoComplete="new-password" required value={password}
                  onChange={(e) => setPassword(e.target.value)} />
              )}
            </Field>
            <Button type="submit" busy={busy} disabled={!token}>Accept invitation</Button>
          </form>
        )}
      </div>
    </main>
  );
}

export default function Page() {
  return (
    <Suspense>
      <AcceptInvite />
    </Suspense>
  );
}
