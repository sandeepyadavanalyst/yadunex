import type { Problem } from "./types";

export class ApiError extends Error {
  readonly problem: Problem;
  constructor(problem: Problem) {
    super(problem.detail || problem.title);
    this.problem = problem;
  }
  get status() {
    return this.problem.status;
  }
  get code() {
    return this.problem.code;
  }
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const e of this.problem.errors ?? []) out[e.field ?? "_"] = e.message;
    return out;
  }
}

/** Normalises any error body into an RFC 7807 problem. */
export function toProblem(status: number, statusText: string, data: unknown): Problem {
  return data && typeof data === "object" && "code" in data
    ? (data as Problem)
    : { type: "about:blank", title: "Error", status, code: "ERROR", detail: statusText, request_id: "" };
}

export interface ClientOptions {
  /** Base path of the same-origin BFF, e.g. "/bff". */
  basePath: string;
  /** Extra headers per request (e.g. the active campus). */
  headers?: () => Record<string, string>;
  /** Called on 401 so the app can route to login. */
  onUnauthorized?: () => void;
}

type Query = Record<string, string | number | undefined | null>;

/** Browser-side client. Talks ONLY to the app's own BFF; tokens never reach JavaScript. */
export function createClient(opts: ClientOptions) {
  async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
    const qs = query
      ? "?" +
        new URLSearchParams(
          Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== "") as [string, string][],
        ).toString()
      : "";
    const res = await fetch(`${opts.basePath}${path}${qs === "?" ? "" : qs}`, {
      method,
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        // CSRF defence for the cookie-authenticated BFF (checked server-side together with Origin).
        "X-YX-Requested": "1",
        ...(opts.headers?.() ?? {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    if (res.status === 204) return undefined as T;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401 && (data as { code?: string })?.code !== "MFA_REQUIRED") opts.onUnauthorized?.();
      throw new ApiError(toProblem(res.status, res.statusText, data));
    }
    return data as T;
  }
  /** Multipart upload through the BFF (the BFF forwards the bytes unchanged). */
  async function upload<T>(path: string, file: File | Blob, fields: Record<string, string> = {}): Promise<T> {
    const form = new FormData();
    form.append("file", file);
    for (const [k, v] of Object.entries(fields)) form.append(k, v);
    const res = await fetch(`${opts.basePath}${path}`, {
      method: "POST",
      credentials: "same-origin",
      headers: { Accept: "application/json", "X-YX-Requested": "1", ...(opts.headers?.() ?? {}) },
      body: form,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401) opts.onUnauthorized?.();
      throw new ApiError(toProblem(res.status, res.statusText, data));
    }
    return data as T;
  }
  return {
    upload,
    get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
    post: <T>(path: string, body: unknown = {}) => request<T>("POST", path, body),
    patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
    put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
    del: <T>(path: string) => request<T>("DELETE", path),
  };
}

export type ApiClient = ReturnType<typeof createClient>;
