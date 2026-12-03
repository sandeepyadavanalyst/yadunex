"use client";

import type { MyProfile, SessionRow, ThemePreference } from "@yadunex/api-client";
import {
  Badge,
  Button,
  Card,
  DataTable,
  Field,
  FormErrors,
  Input,
  PageHeader,
  PageSkeleton,
  Tabs,
  useConfirm,
  useToast,
} from "@yadunex/ui";
import { applyTheme } from "@yadunex/ui/theme";
import { Monitor, Moon, Smartphone, Sun } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useEffect, useState } from "react";
import { ApiError } from "@yadunex/api-client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/context";
import { errorText, useLoad } from "@/lib/hooks";
import { timeAgo } from "@/lib/time";

const TABS = [
  { value: "profile", label: "Profile" },
  { value: "security", label: "Password & sign-in" },
  { value: "sessions", label: "Devices" },
  { value: "preferences", label: "Preferences" },
];

function fieldErrors(e: unknown): Record<string, string> {
  if (e instanceof ApiError) {
    const f = e.fieldErrors();
    return Object.keys(f).length ? f : { _: e.message };
  }
  return { _: errorText(e) };
}

function ProfilePage() {
  const router = useRouter();
  const params = useSearchParams();
  const tab = TABS.some((t) => t.value === params.get("tab")) ? params.get("tab")! : "profile";
  const profile = useLoad(() => api.get<MyProfile>("/me/profile"), []);
  if (!profile.data) return <PageSkeleton rows={3} />;
  return (
    <>
      <PageHeader title="Profile & security" subtitle={profile.data.email ?? undefined} />
      <Tabs label="Account sections" tabs={TABS} value={tab} onChange={(v) => router.replace(`/profile?tab=${v}`)} />
      {tab === "profile" ? <ProfileForm data={profile.data} onSaved={profile.reload} /> : null}
      {tab === "security" ? <Security data={profile.data} onChanged={profile.reload} /> : null}
      {tab === "sessions" ? <Sessions /> : null}
      {tab === "preferences" ? <Preferences data={profile.data} onSaved={profile.reload} /> : null}
    </>
  );
}

function ProfileForm({ data, onSaved }: { data: MyProfile; onSaved: () => Promise<void> }) {
  const { reload, me } = useApp();
  const toast = useToast();
  const [form, setForm] = useState({ first_name: data.profile?.first_name ?? "", last_name: data.profile?.last_name ?? "", phone: data.profile?.phone ?? "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const ro = !!me.institute?.read_only;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!form.first_name.trim()) errs.first_name = "Enter your first name.";
    if (form.phone && !/^[+\d][\d\s-]{5,19}$/.test(form.phone)) errs.phone = "Enter a valid phone number.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      await api.patch("/me/profile", form);
      await Promise.all([onSaved(), reload()]);
      toast.success("Profile saved");
    } catch (err) {
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={`Your profile at ${me.institute?.name}`}>
      <form onSubmit={submit} className="flex max-w-lg flex-col gap-4" noValidate>
        <FormErrors errors={errors} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="First name" error={errors.first_name}>
            {(p) => <Input {...p} autoComplete="given-name" value={form.first_name} disabled={ro} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />}
          </Field>
          <Field label="Last name" error={errors.last_name}>
            {(p) => <Input {...p} autoComplete="family-name" value={form.last_name} disabled={ro} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />}
          </Field>
        </div>
        <Field label="Phone" error={errors.phone} hint="Used by this institute to contact you.">
          {(p) => <Input {...p} type="tel" autoComplete="tel" value={form.phone} disabled={ro} onChange={(e) => setForm({ ...form, phone: e.target.value })} />}
        </Field>
        <Field label="Sign-in email" hint="Your sign-in email is shared by all your institutes. Ask an administrator to change it.">
          {(p) => <Input {...p} value={data.email ?? ""} disabled readOnly />}
        </Field>
        <div>
          <Button type="submit" busy={busy} disabled={ro}>
            Save profile
          </Button>
        </div>
      </form>
    </Card>
  );
}

function Security({ data, onChanged }: { data: MyProfile; onChanged: () => Promise<void> }) {
  const toast = useToast();
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [enrol, setEnrol] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [mfaError, setMfaError] = useState<string | null>(null);

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (!pw.current_password) errs.current_password = "Enter your current password.";
    if (pw.new_password.length < 10) errs.new_password = "Use at least 10 characters.";
    if (pw.new_password !== pw.confirm) errs.confirm = "The new passwords don't match.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      await api.post("/me/password", { current_password: pw.current_password, new_password: pw.new_password });
      setPw({ current_password: "", new_password: "", confirm: "" });
      await onChanged();
      toast.success("Password changed", "Your other devices have been signed out.");
    } catch (err) {
      setErrors(fieldErrors(err));
    } finally {
      setBusy(false);
    }
  }

  async function confirmMfa(e: FormEvent) {
    e.preventDefault();
    setMfaError(null);
    try {
      await api.post("/me/mfa/totp:confirm", { code });
      setEnrol(null);
      setCode("");
      await onChanged();
      toast.success("Two-step verification is on");
    } catch (err) {
      setMfaError(errorText(err));
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Change password">
        <form onSubmit={changePassword} className="flex flex-col gap-4" noValidate>
          <FormErrors errors={errors} />
          <Field label="Current password" error={errors.current_password}>
            {(p) => <Input {...p} type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />}
          </Field>
          <Field label="New password" error={errors.new_password} hint="At least 10 characters.">
            {(p) => <Input {...p} type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />}
          </Field>
          <Field label="Confirm new password" error={errors.confirm}>
            {(p) => <Input {...p} type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} />}
          </Field>
          <p className="text-xs text-text-muted">
            {data.password_changed_at ? `Last changed ${timeAgo(data.password_changed_at)}. ` : ""}Changing it signs out your other devices.
          </p>
          <div>
            <Button type="submit" busy={busy}>
              Change password
            </Button>
          </div>
        </form>
      </Card>

      <Card title="Two-step verification" actions={<Badge tone={data.mfa_enabled ? "success" : "warning"}>{data.mfa_enabled ? "On" : "Off"}</Badge>}>
        {data.mfa_enabled ? (
          <p className="text-sm text-text-muted">Signing in asks for a code from your authenticator app as well as your password.</p>
        ) : enrol ? (
          <form onSubmit={confirmMfa} className="flex flex-col gap-4">
            <ol className="list-decimal pl-5 text-sm text-text-muted">
              <li>Open an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password…).</li>
              <li>
                Add an account with this key, or{" "}
                <a className="text-brand underline" href={enrol.otpauth_uri}>
                  open it in the app
                </a>{" "}
                on this device.
              </li>
            </ol>
            <code data-testid="totp-secret" className="rounded-md bg-surface-sunken p-3 font-mono text-sm break-all">
              {enrol.secret}
            </code>
            <Field label="6-digit code from the app" error={mfaError ?? undefined}>
              {(p) => <Input {...p} inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />}
            </Field>
            <div className="flex gap-2">
              <Button type="submit">Turn on</Button>
              <Button type="button" variant="secondary" onClick={() => setEnrol(null)}>
                Cancel
              </Button>
            </div>
          </form>
        ) : (
          <div className="flex flex-col items-start gap-3">
            <p className="text-sm text-text-muted">Protect your account with a code from your phone, so a stolen password alone can&apos;t be used.</p>
            <Button
              onClick={async () => {
                try {
                  setEnrol(await api.post("/me/mfa/totp:enroll"));
                } catch (err) {
                  setMfaError(errorText(err));
                }
              }}
            >
              Set up two-step verification
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}

function Sessions() {
  const toast = useToast();
  const confirm = useConfirm();
  const sessions = useLoad(() => api.get<{ data: SessionRow[] }>("/me/sessions"), []);
  async function revoke(s: SessionRow) {
    const ok = await confirm({
      title: "Sign out this device?",
      description: `${s.device_name || describeAgent(s.user_agent)} will need to sign in again.`,
      confirmLabel: "Sign out device",
    });
    if (!ok) return;
    try {
      await api.post(`/me/sessions/${s.id}:revoke`);
      await sessions.reload();
      toast.success("Device signed out");
    } catch (err) {
      toast.error("Couldn't sign the device out", errorText(err));
    }
  }
  return (
    <Card title="Devices signed in to your account">
      <DataTable
        caption="Signed-in devices"
        loading={sessions.loading}
        rows={sessions.data?.data ?? []}
        rowKey={(s) => s.id}
        empty="No active sessions."
        columns={[
          {
            key: "device",
            header: "Device",
            render: (s) => (
              <span className="flex items-center gap-2">
                {s.client_type === "web" ? <Monitor aria-hidden size={16} /> : <Smartphone aria-hidden size={16} />}
                <span>{s.device_name || describeAgent(s.user_agent)}</span>
                {s.current ? <Badge tone="success">This device</Badge> : null}
              </span>
            ),
          },
          { key: "ip", header: "IP address", hideBelow: "sm", render: (s) => <span className="font-mono text-xs">{s.ip ?? "—"}</span> },
          { key: "used", header: "Last active", render: (s) => (s.last_used_at ? timeAgo(s.last_used_at) : "—") },
          {
            key: "act",
            header: "",
            className: "text-right",
            render: (s) =>
              s.current ? null : (
                <Button variant="ghost" onClick={() => void revoke(s)}>
                  Sign out
                </Button>
              ),
          },
        ]}
      />
    </Card>
  );
}

function describeAgent(ua: string): string {
  if (!ua) return "Unknown device";
  const browser = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "Browser";
  const os = /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "macOS" : /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iOS" : /Linux/.test(ua) ? "Linux" : "";
  return os ? `${browser} on ${os}` : browser;
}

function Preferences({ data, onSaved }: { data: MyProfile; onSaved: () => Promise<void> }) {
  const toast = useToast();
  const [theme, setTheme] = useState<ThemePreference>(data.preferences.theme ?? "system");
  useEffect(() => setTheme(data.preferences.theme ?? "system"), [data.preferences.theme]);
  async function save(next: ThemePreference) {
    setTheme(next);
    applyTheme(next);
    try {
      await api.patch("/me/profile", { preferences: { theme: next } });
      await onSaved();
      toast.success("Preference saved", "It applies on every device you sign in to.");
    } catch (err) {
      toast.error("Couldn't save the preference", errorText(err));
    }
  }
  const options = [
    { value: "light" as const, label: "Light", icon: <Sun aria-hidden size={20} /> },
    { value: "dark" as const, label: "Dark", icon: <Moon aria-hidden size={20} /> },
    { value: "system" as const, label: "Match my device", icon: <Monitor aria-hidden size={20} /> },
  ];
  return (
    <Card title="Appearance">
      <fieldset>
        <legend className="mb-3 text-sm text-text-muted">Theme</legend>
        <div className="grid max-w-lg gap-3 sm:grid-cols-3">
          {options.map((o) => (
            <label
              key={o.value}
              className={`flex cursor-pointer flex-col items-center gap-2 rounded-lg border p-4 text-sm ${theme === o.value ? "border-brand bg-brand-soft" : "border-border hover:bg-surface-sunken"}`}
            >
              <input type="radio" name="theme" value={o.value} checked={theme === o.value} onChange={() => void save(o.value)} className="sr-only" />
              {o.icon}
              {o.label}
            </label>
          ))}
        </div>
      </fieldset>
    </Card>
  );
}

export default function Page() {
  return (
    <Suspense>
      <ProfilePage />
    </Suspense>
  );
}
