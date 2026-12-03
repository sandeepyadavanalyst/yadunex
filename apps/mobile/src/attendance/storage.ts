import AsyncStorage from "@react-native-async-storage/async-storage";

import type { QueueState, QueueStore } from "./queue";

/**
 * Attendance data kept on the phone, per institute (switching institutes never mixes registers):
 *  - the offline queue (op ids, marks): not secret, but tenant data — cleared on sign-out once synced;
 *  - the last copy of each register and of the day's class list, so a teacher can open them with no signal.
 */
const queueKey = (instituteId: string) => `yx.attendance.queue.v1:${instituteId}`;
const cacheKey = (instituteId: string, key: string) => `yx.attendance.cache.v1:${instituteId}:${key}`;

export function asyncQueueStore(instituteId: string): QueueStore {
  return {
    async load() {
      const raw = await AsyncStorage.getItem(queueKey(instituteId));
      return raw ? (JSON.parse(raw) as QueueState) : null;
    },
    async save(state) {
      await AsyncStorage.setItem(queueKey(instituteId), JSON.stringify(state));
    },
  };
}

export async function cacheGet<T>(instituteId: string, key: string): Promise<T | null> {
  const raw = await AsyncStorage.getItem(cacheKey(instituteId, key));
  return raw ? (JSON.parse(raw) as T) : null;
}

export async function cacheSet(instituteId: string, key: string, value: unknown): Promise<void> {
  await AsyncStorage.setItem(cacheKey(instituteId, key), JSON.stringify(value));
}

/** Remove cached registers (personal data) — on sign-out. The queue is kept only if it still has unsynced ops. */
export async function clearAttendanceData(keepQueue: boolean): Promise<void> {
  const keys = await AsyncStorage.getAllKeys();
  const drop = keys.filter((k) => k.startsWith("yx.attendance.cache.v1:") || (!keepQueue && k.startsWith("yx.attendance.queue.v1:")));
  if (drop.length) await AsyncStorage.multiRemove(drop);
}
