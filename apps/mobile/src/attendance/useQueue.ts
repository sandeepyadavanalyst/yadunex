import type { AttendanceOpResult, SessionClient } from "@yadunex/api-client";
import { useEffect, useState } from "react";
import { AppState } from "react-native";

import { type AttendanceQueue, EMPTY, type QueueState, createAttendanceQueue } from "./queue";
import { asyncQueueStore } from "./storage";

const queues = new Map<string, AttendanceQueue>();
const FLUSH_EVERY_MS = 60_000;

function uuid(): string {
  // RFC 4122 v4 from Math.random is enough for op ids (uniqueness per client; the server scopes them per member).
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function queueFor(api: SessionClient, instituteId: string): AttendanceQueue {
  let q = queues.get(instituteId);
  if (!q) {
    q = createAttendanceQueue({
      store: asyncQueueStore(instituteId),
      newId: uuid,
      send: async (ops) => (await api.post<{ results: AttendanceOpResult[] }>("attendance/sync", { ops })).results,
    });
    queues.set(instituteId, q);
  }
  return q;
}

/** The queue for this institute, its live state, and background flushing (on open, on foreground, every minute). */
export function useAttendanceQueue(api: SessionClient, instituteId: string | null) {
  const [state, setState] = useState<QueueState>(EMPTY);
  useEffect(() => {
    if (!instituteId) return;
    const q = queueFor(api, instituteId);
    const unsubscribe = q.subscribe(setState);
    void q.load().then(setState);
    const flush = () => void q.flush().catch(() => undefined);
    flush();
    const timer = setInterval(flush, FLUSH_EVERY_MS);
    const sub = AppState.addEventListener("change", (s) => s === "active" && flush());
    return () => {
      unsubscribe();
      clearInterval(timer);
      sub.remove();
    };
  }, [api, instituteId]);
  return { queue: instituteId ? queueFor(api, instituteId) : null, state };
}
