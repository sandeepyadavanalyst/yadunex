import { createBffHandler } from "@yadunex/api-client/bff";

/** Only tenant-portal API areas are reachable through this BFF; the platform realm is not. */
const ALLOWED = [/^me(\/|$)/, /^institute$/, /^campuses(\/|$)/, /^iam\//, /^config\//, /^modules(\/|$)/, /^audit\//, /^billing\//, /^academics\//, /^timetable\//, /^students\//, /^admissions\//, /^people\//, /^search$/, /^files(\/|$)/, /^attendance\//, /^leave\//, /^hr\//, /^comms\//, /^documents(\/|$)/, /^lms\//,
  /^auth\/accept-invite$/, /^auth\/password\/(forgot|reset)$/, /^public\/admissions\/[a-z0-9-]+(\/cycles\/[0-9a-f-]{36}\/applications)?$/];

const handler = createBffHandler({
  backendUrl: process.env.YX_BACKEND_URL ?? "http://127.0.0.1:8000",
  cookiePrefix: "yxw",
  secureCookies: process.env.NODE_ENV === "production",
  publicPaths: ["auth/accept-invite", "auth/password/forgot", "auth/password/reset", /^public\/admissions\//],
  route: (sub) => (ALLOWED.some((r) => r.test(sub)) ? `/api/v1/${sub}` : null),
});

export const GET = handler;
export const POST = handler;
export const PATCH = handler;
export const PUT = handler;
export const DELETE = handler;
export const dynamic = "force-dynamic";
