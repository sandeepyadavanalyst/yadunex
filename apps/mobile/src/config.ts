import Constants from "expo-constants";

const extra = (Constants.expoConfig?.extra ?? {}) as { apiUrl?: string };

/** API origin. Overridable for local development with EXPO_PUBLIC_API_URL. */
export const API_URL: string = process.env.EXPO_PUBLIC_API_URL || extra.apiUrl || "https://api.yadunex.app";

// Bearer tokens must never travel in clear text outside a developer machine.
if (!__DEV__ && !API_URL.startsWith("https://")) {
  throw new Error("Release builds require an https API_URL");
}

export const APP_VERSION: string = Constants.expoConfig?.version ?? "0.0.0";
