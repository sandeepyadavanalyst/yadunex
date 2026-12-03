import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { AttendanceOp, AttendanceOpResult } from "@yadunex/api-client";

import { createAttendanceQueue, memoryQueueStore, needsAttention } from "./queue.ts";

/** A server with the backend's semantics: op outcomes are stored by op id; replays return the stored outcome. */
function fakeServer() {
  const outcomes = new Map<string, AttendanceOpResult>();
  let version = 0;
  let online = true;
  let dropResponses = false;
  const calls: string[][] = [];
  const marks = new Map<string, string>();
  const send = async (ops: AttendanceOp[]): Promise<AttendanceOpResult[]> => {
    if (!online) throw new TypeError("Network request failed");
    calls.push(ops.map((o) => o.op_id));
    const results = ops.map((op): AttendanceOpResult => {
      const seen = outcomes.get(op.op_id);
      if (seen) return { ...seen, replayed: true };
      let r: AttendanceOpResult;
      if (op.date > "2099") r = { op_id: op.op_id, status: "rejected", code: "future_date", message: "future" };
      else if (op.base_version !== undefined && op.base_version !== null && op.base_version < version && !op.force) {
        r = { op_id: op.op_id, status: "conflict", version, conflicts: [{ student_id: "s1", server_status: "present", client_status: "absent" }] };
      } else {
        version += 1;
        for (const m of op.marks) marks.set(m.student_id, m.status);
        r = { op_id: op.op_id, status: "applied", version, changed: op.marks.length };
      }
      outcomes.set(op.op_id, r);
      return r;
    });
    if (dropResponses) {
      dropResponses = false;
      throw new TypeError("connection reset after the server applied the batch");
    }
    return results;
  };
  return {
    send,
    calls,
    marks,
    get version() {
      return version;
    },
    setOnline: (v: boolean) => (online = v),
    dropNextResponse: () => (dropResponses = true),
    bump: () => (version += 1),
  };
}

let n = 0;
const newId = () => `op-${++n}`;
const op = (status = "present", extra: Partial<AttendanceOp> = {}) => ({
  section_id: "sec",
  date: "2026-12-03",
  marks: [{ student_id: "s1", status: status as "present" }],
  ...extra,
});

describe("offline attendance queue", () => {
  it("keeps registers taken offline and sends them, in order, when back online", async () => {
    const server = fakeServer();
    const store = memoryQueueStore();
    const q = createAttendanceQueue({ store, send: server.send, newId });
    server.setOnline(false);
    const first = await q.enqueue(op("absent"), "Grade 1 A");
    const second = await q.enqueue(op("present", { section_id: "sec2" }), "Grade 2 A");
    const offline = await q.flush();
    assert.equal(offline.offline, true);
    assert.equal(store.value!.pending.length, 2);
    assert.equal(store.value!.pending[0]!.attempts, 1);
    server.setOnline(true);
    const report = await q.flush();
    assert.deepEqual([report.sent, report.applied], [2, 2]);
    assert.equal(store.value!.pending.length, 0);
    assert.deepEqual(server.calls.at(-1), [first.op.op_id, second.op.op_id]); // taken order preserved
  });

  it("survives an app restart: the queue is persisted before the save returns", async () => {
    const server = fakeServer();
    const store = memoryQueueStore();
    server.setOnline(false);
    await createAttendanceQueue({ store, send: server.send, newId }).enqueue(op(), "Grade 1 A");
    server.setOnline(true);
    const reopened = createAttendanceQueue({ store, send: server.send, newId });
    assert.equal((await reopened.flush()).applied, 1);
  });

  it("a lost response is retried with the SAME op id and applied only once", async () => {
    const server = fakeServer();
    const store = memoryQueueStore();
    const q = createAttendanceQueue({ store, send: server.send, newId });
    const item = await q.enqueue(op("late"), "Grade 1 A");
    server.dropNextResponse();
    assert.equal((await q.flush()).offline, true);
    assert.equal(server.version, 1); // the server applied it…
    assert.equal(store.value!.pending[0]!.op.op_id, item.op.op_id); // …but the phone doesn't know yet
    await q.flush();
    assert.equal(server.version, 1); // the retry was answered from the stored outcome
    assert.equal(store.value!.pending.length, 0);
  });

  it("concurrent flushes share one run (no duplicate sends)", async () => {
    const server = fakeServer();
    const q = createAttendanceQueue({ store: memoryQueueStore(), send: server.send, newId });
    await q.enqueue(op(), "Grade 1 A");
    await Promise.all([q.flush(), q.flush(), q.flush()]);
    assert.equal(server.calls.length, 1);
  });

  it("conflicts wait for the teacher: keep mine re-sends with force as a new op; use theirs discards", async () => {
    const server = fakeServer();
    const store = memoryQueueStore();
    const q = createAttendanceQueue({ store, send: server.send, newId });
    server.bump(); // the office changed the register (version 1) while the phone held version 0
    const item = await q.enqueue(op("absent", { base_version: 0 }), "Grade 1 A");
    const r = await q.flush();
    assert.equal(r.conflicts, 1);
    assert.equal(needsAttention(store.value!), 1);
    await q.keepMine(item.op.op_id);
    const retry = store.value!.pending[0]!;
    assert.notEqual(retry.op.op_id, item.op.op_id);
    assert.equal(retry.op.force, true);
    assert.equal((await q.flush()).applied, 1);
    assert.equal(server.marks.get("s1"), "absent");

    server.bump();
    const second = await q.enqueue(op("late", { base_version: 0 }), "Grade 1 A");
    await q.flush();
    await q.discard(second.op.op_id);
    assert.equal(needsAttention(store.value!), 0);
  });

  it("rejections are kept for review, not retried forever", async () => {
    const server = fakeServer();
    const store = memoryQueueStore();
    const q = createAttendanceQueue({ store, send: server.send, newId });
    await q.enqueue(op("present", { date: "2100-01-01" }), "Grade 1 A");
    await q.enqueue(op("present"), "Grade 1 A");
    const r = await q.flush();
    assert.deepEqual([r.rejected, r.applied], [1, 1]);
    assert.equal(store.value!.failed[0]!.result.code, "future_date");
    assert.equal(store.value!.pending.length, 0);
  });

  it("sends large backlogs in batches of 20", async () => {
    const server = fakeServer();
    const q = createAttendanceQueue({ store: memoryQueueStore(), send: server.send, newId });
    server.setOnline(false);
    for (let i = 0; i < 45; i++) await q.enqueue(op("present", { section_id: `s${i}` }), `S${i}`);
    server.setOnline(true);
    assert.equal((await q.flush()).applied, 45);
    assert.deepEqual(server.calls.map((c) => c.length), [20, 20, 5]);
  });
});
