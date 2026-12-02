/**
 * Token session client for native apps (and any non-browser caller).
 *
 * The web apps never see tokens (they go through the BFF with httpOnly cookies). Native apps
 * call the API directly with bearer tokens, so this client owns the token lifecycle:
 *
 *  - tokens live only in the injected `TokenStore` (the mobile app uses the OS keychain/keystore);
 *  - the access token is refreshed shortly before expiry and once on a 401;
 *  - refresh is **single-flight**. The server rotates refresh tokens and treats a replayed one
 *    as theft, revoking the whole session. Two concurrent refreshes with the same token would
 *    therefore sign the user out, so every caller shares one in-flight refresh;
 *  - a rejected refresh clears local state and reports sign-out. A network failure does not:
 *    the tokens are kept so the app can retry when it is back online.
 */
import { ApiError, toProblem } from "./client.ts";
import type { MembershipSummary } from "./types.ts";

export interface StoredSession {
  accessToken: string;
  refreshToken: string;
  /** Epoch milliseconds. */
  accessExpiresAt: number;
  sessionId: string;
  instituteId: string | null;
}

export interface TokenStore {
  load(): Promise<StoredSession | null>;
  save(session: StoredSession): Promise<void>;
  clear(): Promise<void>;
}

export type SignOutReason = "logout" | "expired" | "revoked";

export interface SessionClientOptions {
  /** API origin, e.g. "https://api.yadunex.app". */
  baseUrl: string;
  store: TokenStore;
  clientType: "ios" | "android" | "web";
  deviceName?: string;
  /** Extra headers per request (e.g. the active campus). */
  headers?: () => Record<string, string>;
  onSignedOut?: (reason: SignOutReason) => void;
  /** Injectable for tests. */
  fetch?: typeof fetch;
  now?: () => number;
  /** Refresh when the access token has less than this left. Default 30 s. */
  refreshSkewMs?: number;
}

export type SignInResult =
  | { kind: "mfa_required"; mfaToken: string }
  | { kind: "signed_in"; instituteId: string | null; memberships: MembershipSummary[] };

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  session_id: string;
  institute_id: string | null;
  memberships?: MembershipSummary[];
}

function notSignedIn() {
  return new ApiError({ type: "about:blank", title: "Not signed in", status: 401, code: "NOT_AUTHENTICATED", detail: "", request_id: "" });
}

type Query = Record<string, string | number | undefined | null>;

export function createSessionClient(opts: SessionClientOptions) {
  const doFetch = opts.fetch ?? ((...a: Parameters<typeof fetch>) => fetch(...a));
  const now = opts.now ?? Date.now;
  const skew = opts.refreshSkewMs ?? 30_000;
  const base = opts.baseUrl.replace(/\/+$/, "") + "/api/v1";

  let current: StoredSession | null = null;
  let restored = false;
  let inflight: Promise<StoredSession> | null = null;

  async function raw(method: string, path: string, body?: unknown, token?: string, query?: Query) {
    const qs = query
      ? new URLSearchParams(
          Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== "") as [string, string][],
        ).toString()
      : "";
    const res = await doFetch(`${base}/${path.replace(/^\/+/, "")}${qs ? `?${qs}` : ""}`, {
      method,
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(opts.headers?.() ?? {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    const data: unknown = res.status === 204 ? undefined : await res.json().catch(() => ({}));
    return { res, data };
  }

  async function persist(t: TokenResponse): Promise<StoredSession> {
    const next: StoredSession = {
      accessToken: t.access_token,
      refreshToken: t.refresh_token,
      accessExpiresAt: now() + t.expires_in * 1000,
      sessionId: t.session_id,
      instituteId: t.institute_id,
    };
    // Saved before use: if the app dies now, the rotated refresh token is not lost.
    await opts.store.save(next);
    current = next;
    return next;
  }

  async function signOutLocal(reason: SignOutReason) {
    const had = current !== null;
    current = null;
    await opts.store.clear();
    if (had) opts.onSignedOut?.(reason);
  }

  async function restore(): Promise<StoredSession | null> {
    if (!restored) {
      current = await opts.store.load();
      restored = true;
    }
    return current;
  }

  function refresh(): Promise<StoredSession> {
    if (inflight) return inflight;
    inflight = (async () => {
      const s = await restore();
      if (!s) throw notSignedIn();
      const { res, data } = await raw("POST", "auth/refresh", { refresh_token: s.refreshToken });
      if (!res.ok) {
        const problem = toProblem(res.status, res.statusText, data);
        // 4xx: the server rejected the token (expired, revoked or replayed). 5xx: keep it.
        if (res.status >= 400 && res.status < 500) await signOutLocal("expired");
        throw new ApiError(problem);
      }
      return persist(data as TokenResponse);
    })().finally(() => {
      inflight = null;
    });
    return inflight;
  }

  async function freshToken(): Promise<string | null> {
    const s = await restore();
    if (!s) return null;
    if (inflight) return (await inflight).accessToken;
    if (s.accessExpiresAt - now() <= skew) return (await refresh()).accessToken;
    return s.accessToken;
  }

  async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
    let token = await freshToken();
    for (let attempt = 0; ; attempt++) {
      const { res, data } = await raw(method, path, body, token ?? undefined, query);
      if (res.ok) return data as T;
      const problem = toProblem(res.status, res.statusText, data);
      if (res.status === 401 && token && attempt === 0 && problem.code !== "MFA_REQUIRED") {
        // Another call may already have rotated the tokens; otherwise refresh once and retry.
        token = current && current.accessToken !== token ? current.accessToken : (await refresh()).accessToken;
        continue;
      }
      if (res.status === 401 && token) await signOutLocal("revoked");
      throw new ApiError(problem);
    }
  }

  async function signInResult(data: TokenResponse & { mfa_required?: boolean; mfa_token?: string }): Promise<SignInResult> {
    if (data.mfa_required) return { kind: "mfa_required", mfaToken: data.mfa_token ?? "" };
    const s = await persist(data);
    return { kind: "signed_in", instituteId: s.instituteId, memberships: data.memberships ?? [] };
  }

  async function publicPost(path: string, body: unknown) {
    const { res, data } = await raw("POST", path, body);
    if (!res.ok) throw new ApiError(toProblem(res.status, res.statusText, data));
    return data as TokenResponse & { mfa_required?: boolean; mfa_token?: string };
  }

  const device = { client_type: opts.clientType, device_name: opts.deviceName ?? "" };

  return {
    restore,
    /** Current session snapshot (no network). */
    session: () => current,

    async login(identifier: string, password: string, instituteId?: string | null): Promise<SignInResult> {
      return signInResult(await publicPost("auth/login", { identifier, password, institute_id: instituteId ?? null, ...device }));
    },

    async verifyMfa(mfaToken: string, code: string, instituteId?: string | null): Promise<SignInResult> {
      return signInResult(
        await publicPost("auth/mfa/verify", { mfa_token: mfaToken, code, institute_id: instituteId ?? null, ...device }),
      );
    },

    async switchInstitute(instituteId: string): Promise<StoredSession> {
      if (inflight) await inflight.catch(() => undefined);
      return persist(await request<TokenResponse>("POST", "auth/switch-institute", { institute_id: instituteId }));
    },

    async logout(): Promise<void> {
      // Best effort: revoke server-side (with a fresh token, so an expired access token still
      // revokes the session), but always drop the local session.
      const token = await freshToken().catch(() => null);
      if (token) await raw("POST", "auth/logout", {}, token).catch(() => undefined);
      await signOutLocal("logout");
    },

    refresh,
    get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
    post: <T>(path: string, body: unknown = {}) => request<T>("POST", path, body),
    patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
    put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
    del: <T>(path: string) => request<T>("DELETE", path),
  };
}

export type SessionClient = ReturnType<typeof createSessionClient>;

/** In-memory store, for tests and for platforms without secure storage. */
export function memoryStore(initial: StoredSession | null = null): TokenStore & { value: StoredSession | null } {
  return {
    value: initial,
    async load() {
      return this.value;
    },
    async save(s) {
      this.value = s;
    },
    async clear() {
      this.value = null;
    },
  };
}
