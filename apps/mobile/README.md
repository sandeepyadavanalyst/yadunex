# YADUNEX mobile (Expo / React Native)

The P5 app shell: sign-in, two-step verification, institute switching and a home screen driven
by `/me/context` (roles, and "My children" / "My record" for guardians and students).

## Run

```bash
pnpm install
EXPO_PUBLIC_API_URL=http://<your-LAN-IP>:8000 pnpm --filter @yadunex/mobile start
```

Release builds refuse a non-https `API_URL`.

## How authentication works

The web apps never see tokens (their BFF keeps them in httpOnly cookies). The app calls the API
directly with bearer tokens, using `createSessionClient` from `@yadunex/api-client`:

- **Storage:** tokens are kept only in `expo-secure-store` with `WHEN_UNLOCKED_THIS_DEVICE_ONLY`.
  They are not readable while the device is locked, not synced to iCloud Keychain, and not
  restored to another device. `android.allowBackup` is off.
- **Refresh:** the access token lives 10 minutes. It is refreshed shortly before expiry, and once
  on a 401. Refresh is single-flight: the server rotates refresh tokens and revokes the whole
  session when a retired one is replayed, so concurrent refreshes must never race.
- **Sign-out:** a rejected refresh clears the keychain and returns to the sign-in screen. A network
  error keeps the tokens. Logout revokes server-side, refreshing first if needed, and always
  clears locally.
- **Institutes:** after sign-in the session is unbound. A single membership is selected
  automatically; otherwise the user picks one. Switching issues new tokens bound to that
  membership and retires the old refresh token.
- **Force update:** `/me/context` returns `client.min_app_version` (`YX_MIN_APP_VERSION` on the
  server). Older apps show an update screen.

## Tests

- `pnpm --filter @yadunex/api-client test`: session client against a fake server with the
  backend's rotation and reuse-detection semantics (concurrency, revocation, offline, logout).
- `pnpm --filter @yadunex/mobile test`: post-sign-in routing and version comparison.
- `backend/tests/test_mobile_auth.py`: the same flows against the real API.
- `e2e/smoke.mjs`: the session client against the running stack.
- CI also bundles the app with Metro (`expo export --platform android`).
