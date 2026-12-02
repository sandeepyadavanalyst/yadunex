import { createBffHandler } from "@yadunex/api-client/bff";

/** The platform console BFF reaches ONLY the platform realm and the user's own `me` endpoints.
 *  Separate cookie names (yxa_*) mean a portal session can never be replayed here and vice versa. */
const handler = createBffHandler({
  backendUrl: process.env.YX_BACKEND_URL ?? "http://127.0.0.1:8000",
  cookiePrefix: "yxa",
  secureCookies: process.env.NODE_ENV === "production",
  route: (sub) => {
    if (sub.startsWith("platform/")) return `/platform/v1/${sub.slice("platform/".length)}`;
    if (/^me\/(context|mfa\/totp:(enroll|confirm))$/.test(sub)) return `/api/v1/${sub}`;
    return null;
  },
});

export const GET = handler;
export const POST = handler;
export const PATCH = handler;
export const dynamic = "force-dynamic";
