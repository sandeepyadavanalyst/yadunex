"use client";

import { Banner, Button, Field, Input } from "@yadunex/ui";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/hooks";

/** Platform staff must enrol an authenticator before the console unlocks (FR-PLT-013). */
export default function MfaSetup() {
  const router = useRouter();
  const [enrolment, setEnrolment] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);

  const start = async () => {
    setError(null);
    try {
      setEnrolment(await api.post("/me/mfa/totp:enroll"));
    } catch (e) {
      setError(errorText(e));
    }
  };
  const confirm = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/me/mfa/totp:confirm", { code });
      router.replace("/");
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-900 p-4">
      <div className="flex w-full max-w-md flex-col gap-4 rounded-lg bg-surface p-6 shadow-xl">
        <h1 className="text-xl font-semibold">Set up two-factor authentication</h1>
        <p className="text-sm text-text-muted">The platform console requires an authenticator app for every staff account.</p>
        {error ? <Banner tone="danger">{error}</Banner> : null}
        {!enrolment ? (
          <Button onClick={() => void start()}>Start setup</Button>
        ) : (
          <form onSubmit={confirm} className="flex flex-col gap-4">
            <div className="rounded-md bg-surface-sunken p-3 text-sm">
              <p className="mb-1">Add this key to your authenticator app:</p>
              <code data-testid="totp-secret" className="break-all font-mono text-base">{enrolment.secret}</code>
            </div>
            <Field label="Enter the 6-digit code to confirm">
              {(p) => <Input {...p} inputMode="numeric" pattern="\d{6}" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value)} />}
            </Field>
            <Button type="submit">Confirm and continue</Button>
          </form>
        )}
      </div>
    </main>
  );
}
