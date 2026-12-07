# ADR-003: Mobile stack: React Native (Expo, TypeScript), not "React Native with Flutter"

- Status: **Accepted** (2026-12-07, DEC-017, approved by the user)
- Date: 2026-12-02

## Context
The brief lists "React Native with Flutter". These are two competing cross-platform frameworks (JavaScript/TypeScript vs Dart). Using both would double the mobile codebase, skills and testing for no user benefit.

## Decision
Use **React Native with Expo (TypeScript)** for both Android and iOS.

Rationale: the web is React + TypeScript, so we share the generated API client, types, validation schemas (zod), i18n catalogs, design tokens and business helpers (`packages/*`). One language across the frontends; a larger shared hiring pool; EAS build/OTA pipeline; mature support for push, camera, QR, biometrics and secure storage.

## Alternatives considered
| Option | Pros | Cons |
|---|---|---|
| Flutter only | Excellent UI performance and consistency | Dart: no code sharing with the Next.js web; a separate API client/type generation; two frontend skill sets |
| Both RN and Flutter | — | Twice the cost, inconsistent UX, no benefit |
| Native (Kotlin/Swift) | Best platform fidelity | Two codebases, highest cost |

## Consequences
+ Maximum sharing with the web; a single frontend skill set.
− For very heavy native features we write Expo native modules (rare for an ERP).
