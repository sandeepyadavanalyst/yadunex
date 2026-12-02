import type { MembershipSummary } from "@yadunex/api-client";

/** What to do right after the password (and MFA, if any) succeeded. */
export type NextStep =
  | { kind: "home" }
  | { kind: "switch"; instituteId: string }
  | { kind: "pick"; memberships: MembershipSummary[] }
  | { kind: "no_access" };

export function afterSignIn(instituteId: string | null, memberships: MembershipSummary[]): NextStep {
  // Bound to an institute already (login carried one): the server validated the membership.
  if (instituteId) return { kind: "home" };
  if (memberships.length === 0) return { kind: "no_access" };
  if (memberships.length === 1) return { kind: "switch", instituteId: memberships[0]!.institute_id };
  return { kind: "pick", memberships };
}

/** Normalises what a user types as their sign-in identifier. */
export function normaliseIdentifier(raw: string): string {
  const v = raw.trim();
  return v.includes("@") ? v.toLowerCase() : v;
}
