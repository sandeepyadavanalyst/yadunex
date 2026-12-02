import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { ApiError } from "./client.ts";
import { createSessionClient, memoryStore, type SignOutReason, type StoredSession } from "./session.ts";

/**
 * Fake API with the backend's token semantics: refresh tokens rotate, a replayed (retired)
 * refresh token revokes the whole session, access tokens expire on a fake clock.
 */
function fakeServer(opts: { mfa?: boolean; accessTtl?: number } = {}) {
  let clock = 1_000_000;
  let seq = 0;
  const ttl = opts.accessTtl ?? 600;
  const state = {
    revoked: false,
    refresh: "",
    retired: new Set<string>(),
    access: new Map<string, number>(), // token -> expiry (ms)
    tenant: null as string | null,
    refreshCalls: 0,
    logoutCalls: 0,
    log: [] as string[],
  };
  const memberships = [
    { institute_id: "i1", slug: "a", name: "A", logo_url: null, member_type: "staff", membership_id: "m1" },
    { institute_id: "i2", slug: "b", name: "B", logo_url: null, member_type: "guardian", membership_id: "m2" },
  ];
  function issue() {
    const at = `at${++seq}`;
    const rt = `rt${seq}`;
    state.access.set(at, clock + ttl * 1000);
    if (state.refresh) state.retired.add(state.refresh);
    state.refresh = rt;
    return { token_type: "Bearer", access_token: at, refresh_token: rt, expires_in: ttl, session_id: "s1", institute_id: state.tenant };
  }
  const json = (status: number, body: unknown) =>
    new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  const problem = (status: number, code: string) => json(status, { type: "about:blank", title: code, status, code, detail: "", request_id: "r" });

  const fetchImpl = async (url: string | URL | Request, init?: RequestInit) => {
    const path = String(url).replace("https://api.test/api/v1/", "");
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    const auth = (init?.headers as Record<string, string> | undefined)?.Authorization?.replace("Bearer ", "");
    state.log.push(`${init?.method} ${path}`);
    await Promise.resolve(); // let concurrent callers interleave
    if (path === "auth/login") {
      if (body.password !== "pw") return problem(401, "INVALID_CREDENTIALS");
      assert.equal(body.client_type, "ios");
      if (opts.mfa) return json(200, { mfa_required: true, mfa_token: "mfa1" });
      return json(200, { ...issue(), memberships });
    }
    if (path === "auth/mfa/verify") {
      if (body.code !== "123456") return problem(401, "INVALID_MFA_CODE");
      return json(200, { ...issue(), memberships });
    }
    if (path === "auth/refresh") {
      state.refreshCalls++;
      if (state.retired.has(body.refresh_token)) {
        state.revoked = true; // replay => theft => revoke the family
        return problem(401, "INVALID_CREDENTIALS");
      }
      if (state.revoked || body.refresh_token !== state.refresh) return problem(401, "INVALID_CREDENTIALS");
      return json(200, issue());
    }
    const exp = auth ? state.access.get(auth) : undefined;
    if (state.revoked || exp === undefined || exp <= clock) return problem(401, "NOT_AUTHENTICATED");
    if (path === "auth/logout") {
      state.logoutCalls++;
      state.revoked = true;
      return json(204, null);
    }
    if (path === "auth/switch-institute") {
      if (!memberships.some((m) => m.institute_id === body.institute_id)) return problem(404, "NOT_FOUND");
      state.tenant = body.institute_id;
      return json(200, issue());
    }
    if (path.startsWith("me/context")) return json(200, { tenant: state.tenant, token: auth });
    return problem(404, "NOT_FOUND");
  };

  return {
    state,
    fetch: fetchImpl as typeof fetch,
    now: () => clock,
    advance: (seconds: number) => {
      clock += seconds * 1000;
    },
  };
}

function setup(server = fakeServer(), initial: StoredSession | null = null) {
  const store = memoryStore(initial);
  const signedOut: SignOutReason[] = [];
  const client = createSessionClient({
    baseUrl: "https://api.test/",
    store,
    clientType: "ios",
    deviceName: "Test phone",
    fetch: server.fetch,
    now: server.now,
    onSignedOut: (r) => signedOut.push(r),
  });
  return { client, store, server, signedOut };
}

describe("session client", () => {
  it("signs in, stores tokens securely and calls the API with a bearer token", async () => {
    const { client, store } = setup();
    const r = await client.login("u@x.test", "pw");
    assert.equal(r.kind, "signed_in");
    assert.equal(r.kind === "signed_in" && r.memberships.length, 2);
    assert.equal(store.value?.refreshToken, "rt1");
    const me = await client.get<{ token: string }>("me/context");
    assert.equal(me.token, "at1");
  });

  it("wrong password raises and stores nothing", async () => {
    const { client, store } = setup();
    await assert.rejects(client.login("u@x.test", "nope"), (e: unknown) => e instanceof ApiError && e.status === 401);
    assert.equal(store.value, null);
  });

  it("MFA: password alone yields a challenge, not tokens", async () => {
    const { client, store } = setup(fakeServer({ mfa: true }));
    const r = await client.login("u@x.test", "pw");
    assert.deepEqual(r, { kind: "mfa_required", mfaToken: "mfa1" });
    assert.equal(store.value, null);
    await assert.rejects(client.verifyMfa("mfa1", "000000"));
    assert.equal(store.value, null);
    const ok = await client.verifyMfa("mfa1", "123456");
    assert.equal(ok.kind, "signed_in");
    assert.ok((await store.load())?.accessToken);
  });

  it("refreshes proactively before the access token expires", async () => {
    const { client, server, store } = setup();
    await client.login("u@x.test", "pw");
    server.advance(590); // within the 30 s skew
    const me = await client.get<{ token: string }>("me/context");
    assert.equal(me.token, "at2");
    assert.equal(store.value?.refreshToken, "rt2");
    assert.equal(server.state.refreshCalls, 1);
  });

  it("concurrent requests share ONE refresh, so rotation never trips reuse detection", async () => {
    const { client, server, signedOut } = setup();
    await client.login("u@x.test", "pw");
    server.advance(700); // expired
    const results = await Promise.all(Array.from({ length: 8 }, () => client.get<{ token: string }>("me/context")));
    assert.equal(server.state.refreshCalls, 1);
    assert.equal(server.state.revoked, false);
    assert.ok(results.every((r) => r.token === "at2"));
    assert.deepEqual(signedOut, []);
  });

  it("concurrent 401s (server-side expiry) also share one refresh and retry once", async () => {
    const server = fakeServer();
    const { client } = setup(server);
    await client.login("u@x.test", "pw");
    server.state.access.set("at1", 0); // server considers it expired; client clock does not
    const results = await Promise.all(Array.from({ length: 5 }, () => client.get<{ token: string }>("me/context")));
    assert.equal(server.state.refreshCalls, 1);
    assert.equal(server.state.revoked, false);
    assert.ok(results.every((r) => r.token === "at2"));
  });

  it("a rejected refresh signs out locally and clears secure storage", async () => {
    const { client, server, store, signedOut } = setup();
    await client.login("u@x.test", "pw");
    server.state.revoked = true; // e.g. revoked from the web "sessions" page
    server.advance(700);
    await assert.rejects(client.get("me/context"));
    assert.equal(store.value, null);
    assert.deepEqual(signedOut, ["expired"]);
    assert.equal(client.session(), null);
  });

  it("revocation is honoured mid-session (valid token, revoked session)", async () => {
    const { client, server, store, signedOut } = setup();
    await client.login("u@x.test", "pw");
    server.state.revoked = true;
    await assert.rejects(client.get("me/context"), (e: unknown) => e instanceof ApiError && e.status === 401);
    assert.equal(store.value, null);
    assert.equal(signedOut.length, 1);
  });

  it("a network failure during refresh keeps the tokens", async () => {
    const server = fakeServer();
    const { client, store } = setup(server);
    await client.login("u@x.test", "pw");
    server.advance(700);
    const original = server.fetch;
    const failing = setup({ ...server, fetch: (async () => {
      throw new TypeError("Network request failed");
    }) as typeof fetch }, store.value);
    await assert.rejects(failing.client.get("me/context"), TypeError);
    assert.equal(failing.store.value?.refreshToken, "rt1");
    assert.ok(original);
  });

  it("restores a stored session on a cold start", async () => {
    const server = fakeServer();
    const first = setup(server);
    await first.client.login("u@x.test", "pw");
    const second = setup(server, first.store.value);
    assert.equal((await second.client.restore())?.accessToken, "at1");
    assert.equal((await second.client.get<{ token: string }>("me/context")).token, "at1");
  });

  it("switches institute: new tokens bound to the chosen membership, old refresh token retired", async () => {
    const { client, server, store } = setup();
    await client.login("u@x.test", "pw");
    const s = await client.switchInstitute("i2");
    assert.equal(s.instituteId, "i2");
    assert.equal(store.value?.instituteId, "i2");
    assert.equal((await client.get<{ tenant: string }>("me/context")).tenant, "i2");
    assert.ok(server.state.retired.has("rt1"));
  });

  it("switching to an institute without a membership fails and keeps the current session", async () => {
    const { client, store } = setup();
    await client.login("u@x.test", "pw");
    await assert.rejects(client.switchInstitute("other"), (e: unknown) => e instanceof ApiError && e.status === 404);
    assert.equal(store.value?.accessToken, "at1");
  });

  it("logout revokes server-side (refreshing an expired token first) and clears storage", async () => {
    const { client, server, store, signedOut } = setup();
    await client.login("u@x.test", "pw");
    server.advance(700);
    await client.logout();
    assert.equal(server.state.logoutCalls, 1);
    assert.equal(store.value, null);
    assert.deepEqual(signedOut, ["logout"]);
  });

  it("logout still clears local state when offline", async () => {
    const server = fakeServer();
    const first = setup(server);
    await first.client.login("u@x.test", "pw");
    const offline = setup({ ...server, fetch: (async () => {
      throw new TypeError("offline");
    }) as typeof fetch }, first.store.value);
    await offline.client.logout();
    assert.equal(offline.store.value, null);
  });

  it("never sends the refresh token anywhere but the refresh endpoint", async () => {
    const seen: string[] = [];
    const server = fakeServer();
    const spy = (async (url: string | URL | Request, init?: RequestInit) => {
      const blob = JSON.stringify(init?.headers ?? {}) + String(init?.body ?? "");
      if (blob.includes("rt") && !String(url).endsWith("auth/refresh")) seen.push(String(url));
      return server.fetch(url, init);
    }) as typeof fetch;
    const { client } = setup({ ...server, fetch: spy });
    await client.login("u@x.test", "pw");
    server.advance(700);
    await client.get("me/context");
    await client.switchInstitute("i1");
    await client.logout();
    assert.deepEqual(seen, []);
  });
});
