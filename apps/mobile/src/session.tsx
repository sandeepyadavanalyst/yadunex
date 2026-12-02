import { ApiError, createSessionClient, type MeContext, type MembershipSummary, type SessionClient, type SignInResult } from "@yadunex/api-client";
import * as Device from "expo-device";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Platform } from "react-native";

import { API_URL } from "./config";
import { afterSignIn, normaliseIdentifier } from "./flow";
import { secureTokenStore } from "./secureStore";

export type Screen =
  | { name: "boot" }
  | { name: "login"; notice?: string }
  | { name: "mfa"; mfaToken: string }
  | { name: "pick"; memberships: MembershipSummary[]; current: string | null }
  | { name: "home" };

interface SessionValue {
  api: SessionClient;
  screen: Screen;
  signIn(identifier: string, password: string): Promise<void>;
  verifyMfa(code: string): Promise<void>;
  cancelMfa(): void;
  chooseInstitute(instituteId: string): Promise<void>;
  openInstitutePicker(): Promise<void>;
  signOut(): Promise<void>;
}

const Ctx = createContext<SessionValue | null>(null);

export function useSession(): SessionValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useSession outside SessionProvider");
  return v;
}

/**
 * User-facing message for an error. The server answers every credential failure (unknown user,
 * wrong password, lockout, bad MFA code) with the same INVALID_CREDENTIALS, so we do too.
 */
export function describeError(e: unknown, step: "password" | "mfa" | "other" = "other"): string {
  if (e instanceof ApiError) {
    if (e.status === 429) return "Too many attempts. Please wait a minute and try again.";
    if (e.code === "INVALID_CREDENTIALS" || e.code === "VALIDATION_FAILED") {
      if (step === "password") return "Incorrect email or password.";
      if (step === "mfa") return "That code didn't work. Check your authenticator app and try again.";
    }
    if (e.status === 404) return "You don't have access to that institute.";
    return e.problem.title || "Something went wrong.";
  }
  return "Can't reach YADUNEX. Check your connection and try again.";
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [screen, setScreen] = useState<Screen>({ name: "boot" });
  const signedOutNotice = useRef<string | undefined>(undefined);

  const api = useMemo(
    () =>
      createSessionClient({
        baseUrl: API_URL,
        store: secureTokenStore,
        clientType: Platform.OS === "ios" ? "ios" : "android",
        deviceName: (Device.deviceName ?? Device.modelName ?? "").slice(0, 128),
        onSignedOut: (reason) => {
          signedOutNotice.current = reason === "logout" ? undefined : "Your session ended. Please sign in again.";
          setScreen({ name: "login", notice: signedOutNotice.current });
        },
      }),
    [],
  );

  const route = useCallback(
    async (instituteId: string | null, memberships: MembershipSummary[]) => {
      const next = afterSignIn(instituteId, memberships);
      if (next.kind === "home") return setScreen({ name: "home" });
      if (next.kind === "pick") return setScreen({ name: "pick", memberships: next.memberships, current: null });
      if (next.kind === "switch") {
        await api.switchInstitute(next.instituteId);
        return setScreen({ name: "home" });
      }
      await api.logout();
      setScreen({ name: "login", notice: "Your account has no active institute membership." });
    },
    [api],
  );

  const handle = useCallback(
    async (r: SignInResult) => {
      if (r.kind === "mfa_required") return setScreen({ name: "mfa", mfaToken: r.mfaToken });
      await route(r.instituteId, r.memberships);
    },
    [route],
  );

  // Cold start: resume from secure storage.
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const s = await api.restore();
        if (!s) return alive && setScreen({ name: "login" });
        if (s.instituteId) return alive && setScreen({ name: "home" });
        const ctx = await api.get<MeContext>("me/context");
        if (alive) await route(null, ctx.memberships);
      } catch {
        if (alive) setScreen({ name: "login", notice: signedOutNotice.current });
      }
    })();
    return () => {
      alive = false;
    };
  }, [api, route]);

  const value = useMemo<SessionValue>(
    () => ({
      api,
      screen,
      async signIn(identifier, password) {
        await handle(await api.login(normaliseIdentifier(identifier), password));
      },
      async verifyMfa(code) {
        if (screen.name !== "mfa") return;
        await handle(await api.verifyMfa(screen.mfaToken, code));
      },
      cancelMfa() {
        setScreen({ name: "login" });
      },
      async chooseInstitute(instituteId) {
        await api.switchInstitute(instituteId);
        setScreen({ name: "home" });
      },
      async openInstitutePicker() {
        const ctx = await api.get<MeContext>("me/context");
        setScreen({ name: "pick", memberships: ctx.memberships, current: ctx.institute?.id ?? null });
      },
      async signOut() {
        await api.logout();
        setScreen({ name: "login" });
      },
    }),
    [api, screen, handle],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
