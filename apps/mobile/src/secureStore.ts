import type { StoredSession, TokenStore } from "@yadunex/api-client";
import * as SecureStore from "expo-secure-store";

const KEY = "yx.session.v1";

/**
 * Tokens live only in the iOS Keychain / Android Keystore-backed storage:
 *  - WHEN_UNLOCKED_THIS_DEVICE_ONLY: unreadable while the device is locked, never synced to
 *    iCloud Keychain and never restored onto another device from a backup;
 *  - android.allowBackup is off in app.json, so app data is not exported either.
 * Nothing token-related goes to AsyncStorage, logs or crash reports.
 */
const options: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

export const secureTokenStore: TokenStore = {
  async load() {
    const raw = await SecureStore.getItemAsync(KEY, options);
    if (!raw) return null;
    try {
      const s = JSON.parse(raw) as StoredSession;
      return typeof s.refreshToken === "string" && typeof s.accessToken === "string" ? s : null;
    } catch {
      await SecureStore.deleteItemAsync(KEY, options);
      return null;
    }
  },
  async save(session) {
    await SecureStore.setItemAsync(KEY, JSON.stringify(session), options);
  },
  async clear() {
    await SecureStore.deleteItemAsync(KEY, options);
  },
};
