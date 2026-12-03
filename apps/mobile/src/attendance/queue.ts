/**
 * Offline attendance queue. A teacher can take registers with no signal: each save becomes an op with its own id,
 * persisted at once, and flushed to POST /attendance/sync when the network allows.
 *
 *  - Safe to retry: the op id is fixed when queued, and the server stores each op's outcome, so a flush whose
 *    response was lost is simply sent again and answered from that record ("replayed").
 *  - Ordered: ops go in the order they were taken, in batches; a network error stops the flush and keeps the rest.
 *  - Single-flight: overlapping flush() calls share one run, so no op is sent twice concurrently.
 *  - Nothing is dropped silently: conflicts (someone changed a mark since) and rejections (e.g. the edit window
 *    closed) move to their own lists for the teacher to resolve or dismiss.
 */
import type { AttendanceOp, AttendanceOpResult } from "@yadunex/api-client";

export interface QueuedOp {
  op: AttendanceOp;
  /** What the teacher sees, e.g. "Grade 1 A · 3 Dec". */
  label: string;
  queuedAt: number;
  attempts: number;
}

export interface QueueState {
  pending: QueuedOp[];
  conflicts: { item: QueuedOp; result: AttendanceOpResult }[];
  failed: { item: QueuedOp; result: AttendanceOpResult }[];
  lastSyncAt: number | null;
}

export interface QueueStore {
  load(): Promise<QueueState | null>;
  save(state: QueueState): Promise<void>;
}

export type SendOps = (ops: AttendanceOp[]) => Promise<AttendanceOpResult[]>;

export const EMPTY: QueueState = { pending: [], conflicts: [], failed: [], lastSyncAt: null };
const BATCH = 20;

export interface FlushReport {
  sent: number;
  applied: number;
  conflicts: number;
  rejected: number;
  offline: boolean;
}

export function createAttendanceQueue(opts: { store: QueueStore; send: SendOps; now?: () => number; newId: () => string }) {
  const now = opts.now ?? Date.now;
  let state: QueueState | null = null;
  let inflight: Promise<FlushReport> | null = null;
  const listeners = new Set<(s: QueueState) => void>();

  async function load(): Promise<QueueState> {
    if (!state) state = (await opts.store.load()) ?? { ...EMPTY, pending: [], conflicts: [], failed: [] };
    return state;
  }

  async function commit(next: QueueState) {
    state = next;
    await opts.store.save(next); // persisted before anyone is told: a crash right after never loses an op
    for (const l of listeners) l(next);
  }

  async function enqueue(op: Omit<AttendanceOp, "op_id">, label: string): Promise<QueuedOp> {
    const s = await load();
    const item: QueuedOp = { op: { ...op, op_id: opts.newId() }, label, queuedAt: now(), attempts: 0 };
    await commit({ ...s, pending: [...s.pending, item] });
    return item;
  }

  function flush(): Promise<FlushReport> {
    if (inflight) return inflight;
    inflight = (async () => {
      const report: FlushReport = { sent: 0, applied: 0, conflicts: 0, rejected: 0, offline: false };
      let s = await load();
      while (s.pending.length) {
        const batch = s.pending.slice(0, BATCH);
        let results: AttendanceOpResult[];
        try {
          results = await opts.send(batch.map((b) => b.op));
        } catch {
          report.offline = true;
          s = { ...s, pending: s.pending.map((p, i) => (i < batch.length ? { ...p, attempts: p.attempts + 1 } : p)) };
          await commit(s);
          break;
        }
        report.sent += batch.length;
        const byId = new Map(results.map((r) => [r.op_id, r]));
        const keep: QueuedOp[] = [];
        const conflicts = [...s.conflicts];
        const failed = [...s.failed];
        for (const item of batch) {
          const r = byId.get(item.op.op_id);
          if (!r || r.status === "retry") keep.push({ ...item, attempts: item.attempts + 1 });
          else if (r.status === "applied") report.applied += 1;
          else if (r.status === "conflict") {
            conflicts.push({ item, result: r });
            report.conflicts += 1;
          } else {
            failed.push({ item, result: r });
            report.rejected += 1;
          }
        }
        s = { ...s, pending: [...keep, ...s.pending.slice(batch.length)], conflicts, failed, lastSyncAt: now() };
        await commit(s);
        if (keep.length === batch.length) break; // nothing progressed: try again later rather than spin
      }
      return report;
    })().finally(() => {
      inflight = null;
    });
    return inflight;
  }

  /** "Keep mine": re-send the teacher's marks with force, as a NEW op (the old op id has its stored outcome). */
  async function keepMine(opId: string): Promise<void> {
    const s = await load();
    const c = s.conflicts.find((x) => x.item.op.op_id === opId);
    if (!c) return;
    const retry: QueuedOp = {
      op: { ...c.item.op, op_id: opts.newId(), force: true, base_version: c.result.version ?? c.item.op.base_version ?? null },
      label: c.item.label,
      queuedAt: now(),
      attempts: 0,
    };
    await commit({ ...s, conflicts: s.conflicts.filter((x) => x !== c), pending: [...s.pending, retry] });
  }

  /** "Use theirs" / dismiss a rejection: the server's register stands. */
  async function discard(opId: string): Promise<void> {
    const s = await load();
    await commit({
      ...s,
      conflicts: s.conflicts.filter((x) => x.item.op.op_id !== opId),
      failed: s.failed.filter((x) => x.item.op.op_id !== opId),
    });
  }

  return {
    load,
    enqueue,
    flush,
    keepMine,
    discard,
    subscribe(l: (s: QueueState) => void) {
      listeners.add(l);
      return () => listeners.delete(l);
    },
  };
}

export type AttendanceQueue = ReturnType<typeof createAttendanceQueue>;

/** Something still needs the teacher: unsynced ops, conflicts or rejections. */
export function needsAttention(s: QueueState): number {
  return s.pending.length + s.conflicts.length + s.failed.length;
}

export function memoryQueueStore(initial: QueueState | null = null): QueueStore & { value: QueueState | null } {
  return {
    value: initial,
    async load() {
      return this.value ? (JSON.parse(JSON.stringify(this.value)) as QueueState) : null;
    },
    async save(s) {
      this.value = JSON.parse(JSON.stringify(s)) as QueueState;
    },
  };
}
