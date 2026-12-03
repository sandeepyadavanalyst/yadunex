/**
 * Backend-for-frontend route handler (server-only). Implements the cookie pattern from
 * docs/09-api-architecture.md §3.1:
 *  - access/refresh tokens live ONLY in httpOnly, SameSite=Strict cookies on the app's own origin;
 *  - every unsafe request must carry X-YX-Requested and a same-origin Origin header (CSRF);
 *  - on 401 the handler refreshes once (rotating refresh token) and retries;
 *  - the client can never choose which backend host or API realm is called.
 */

export interface BffConfig {
  /** e.g. http://localhost:8000 */
  backendUrl: string;
  /** Cookie name prefix, distinct per app so the platform console and portal never share sessions. */
  cookiePrefix: string;
  /** Map a BFF sub-path to a backend path; return null to reject (404). */
  route: (subPath: string) => string | null;
  secureCookies: boolean;
  /** BFF sub-paths forwarded WITHOUT credentials (e.g. invitation acceptance, public admission forms). */
  publicPaths?: (string | RegExp)[];
}

const AUTH_PATHS = new Set(["auth/login", "auth/mfa/verify", "auth/switch-institute", "auth/refresh"]);
const SAFE = new Set(["GET", "HEAD", "OPTIONS"]);

function readCookie(req: Request, name: string): string | undefined {
  const header = req.headers.get("cookie") ?? "";
  for (const part of header.split(/;\s*/)) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i) === name) return decodeURIComponent(part.slice(i + 1));
  }
  return undefined;
}

function cookie(name: string, value: string, maxAge: number, secure: boolean) {
  return `${name}=${encodeURIComponent(value)}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${maxAge}${secure ? "; Secure" : ""}`;
}

function json(status: number, body: unknown, extraHeaders: [string, string][] = []) {
  const headers = new Headers({ "Content-Type": "application/json" });
  for (const [k, v] of extraHeaders) headers.append(k, v);
  return new Response(status === 204 ? null : JSON.stringify(body), { status, headers });
}

function problem(status: number, code: string, detail: string) {
  return json(status, { type: "about:blank", title: detail, status, code, detail, request_id: "" });
}

function isJson(res: Response) {
  const t = res.headers.get("content-type") ?? "";
  return res.status === 204 || t === "" || t.includes("json");
}

/** Headers a file download may carry through to the browser; everything else from the backend is dropped. */
const PASSTHROUGH = ["content-type", "content-disposition", "content-length", "cache-control", "x-content-type-options", "content-security-policy"];

function passthrough(res: Response, cookies: [string, string][]) {
  const headers = new Headers();
  for (const h of PASSTHROUGH) {
    const v = res.headers.get(h);
    if (v) headers.set(h, v);
  }
  if (!headers.has("x-content-type-options")) headers.set("x-content-type-options", "nosniff");
  for (const [k, v] of cookies) headers.append(k, v);
  return new Response(res.body, { status: res.status, headers });
}

export function createBffHandler(cfg: BffConfig) {
  const AT = `${cfg.cookiePrefix}_at`;
  const RT = `${cfg.cookiePrefix}_rt`;
  const MFA = `${cfg.cookiePrefix}_mfa`;

  const setTokens = (t: { access_token: string; refresh_token: string; expires_in: number }): [string, string][] => [
    ["Set-Cookie", cookie(AT, t.access_token, t.expires_in, cfg.secureCookies)],
    ["Set-Cookie", cookie(RT, t.refresh_token, 60 * 60 * 24 * 30, cfg.secureCookies)],
    ["Set-Cookie", cookie(MFA, "", 0, cfg.secureCookies)],
  ];
  const clearAll: [string, string][] = [AT, RT, MFA].map((n) => ["Set-Cookie", cookie(n, "", 0, cfg.secureCookies)]);

  async function call(
    method: string,
    path: string,
    req: Request,
    body: string | ArrayBuffer | undefined,
    access?: string,
    contentType = "application/json",
  ) {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = contentType;
    if (access) headers.Authorization = `Bearer ${access}`;
    for (const h of ["x-campus-id", "accept-language", "x-request-id"]) {
      const v = req.headers.get(h);
      if (v) headers[h] = v;
    }
    const ua = req.headers.get("user-agent");
    if (ua) headers["User-Agent"] = ua;
    return fetch(`${cfg.backendUrl}${path}`, { method, headers, body, cache: "no-store" });
  }

  async function refresh(req: Request) {
    const rt = readCookie(req, RT);
    if (!rt) return null;
    const res = await call("POST", "/api/v1/auth/refresh", req, JSON.stringify({ refresh_token: rt }));
    if (!res.ok) return null;
    return (await res.json()) as { access_token: string; refresh_token: string; expires_in: number };
  }

  return async function handler(req: Request, ctx: { params: Promise<{ path?: string[] }> }) {
    const subPath = ((await ctx.params).path ?? []).join("/");
    const url = new URL(req.url);
    const method = req.method.toUpperCase();

    if (!SAFE.has(method)) {
      const origin = req.headers.get("origin");
      const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
      if (req.headers.get("x-yx-requested") !== "1" || !origin || new URL(origin).host !== host) {
        return problem(403, "CSRF_REJECTED", "Cross-site request rejected");
      }
    }
    // File uploads (multipart) are forwarded byte for byte with their boundary; everything else is JSON text.
    const reqType = req.headers.get("content-type") ?? "";
    const multipart = reqType.toLowerCase().startsWith("multipart/form-data");
    const body = SAFE.has(method) ? undefined : multipart ? await req.arrayBuffer() : await req.text();
    const bodyType = multipart ? reqType : "application/json";

    // --- auth flows: tokens are captured here and turned into cookies -------------------------
    if (subPath === "auth/login" || subPath === "auth/mfa/verify") {
      let payload = typeof body === "string" ? body : "{}"; // auth flows are JSON only
      if (subPath === "auth/mfa/verify") {
        const parsed = JSON.parse(payload || "{}");
        parsed.mfa_token = readCookie(req, MFA);
        payload = JSON.stringify(parsed);
      }
      const res = await call("POST", `/api/v1/${subPath}`, req, payload);
      const data = await res.json();
      if (!res.ok) return json(res.status, data);
      if (data.mfa_required) {
        return json(200, { mfa_required: true }, [["Set-Cookie", cookie(MFA, data.mfa_token, 300, cfg.secureCookies)]]);
      }
      return json(200, { institute_id: data.institute_id, memberships: data.memberships }, setTokens(data));
    }
    if (subPath === "auth/logout") {
      await call("POST", "/api/v1/auth/logout", req, "{}", readCookie(req, AT));
      return json(204, null, clearAll);
    }
    if (AUTH_PATHS.has(subPath) && subPath !== "auth/switch-institute") return problem(404, "NOT_FOUND", "Not found");

    const target = subPath === "auth/switch-institute" ? "/api/v1/auth/switch-institute" : cfg.route(subPath);
    if (!target) return problem(404, "NOT_FOUND", "Not found");
    const path = target + (url.search || "");

    if (cfg.publicPaths?.some((p) => (typeof p === "string" ? p === subPath : p.test(subPath)))) {
      const res = await call(method, path, req, body, undefined, bodyType);
      const text = await res.text();
      return json(res.status, text ? JSON.parse(text) : null);
    }

    let access = readCookie(req, AT);
    let newTokens: Awaited<ReturnType<typeof refresh>> = null;
    if (!access) {
      newTokens = await refresh(req);
      if (!newTokens) return json(401, { code: "AUTH_REQUIRED", status: 401, detail: "Sign in required" }, clearAll);
      access = newTokens.access_token;
    }
    let res = await call(method, path, req, body, access, bodyType);
    if (!isJson(res) && res.status !== 401) return passthrough(res, newTokens ? setTokens(newTokens) : []);
    let text = await res.text();
    // MFA_REQUIRED is a 401 for a *valid* session that lacks a second factor: never refresh or sign out.
    const isMfaRequired = (t: string) => t.includes('"MFA_REQUIRED"');
    if (res.status === 401 && !newTokens && !isMfaRequired(text)) {
      newTokens = await refresh(req);
      if (newTokens) {
        res = await call(method, path, req, body, newTokens.access_token, bodyType);
        if (!isJson(res) && res.status !== 401) return passthrough(res, setTokens(newTokens));
        text = await res.text();
      }
    }
    let out: unknown = text ? JSON.parse(text) : null;
    let cookies: [string, string][] = newTokens ? setTokens(newTokens) : [];
    if (subPath === "auth/switch-institute" && res.ok) {
      cookies = setTokens(out as { access_token: string; refresh_token: string; expires_in: number });
      out = { institute_id: (out as { institute_id: string }).institute_id };
    }
    if (res.status === 401 && !isMfaRequired(text)) cookies = clearAll;
    return json(res.status, out, cookies);
  };
}
