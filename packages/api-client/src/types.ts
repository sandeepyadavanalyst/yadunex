/**
 * Response types for /api/v1 and /platform/v1.
 *
 * Interim: hand-written to mirror the backend. They will be replaced by types generated from the
 * OpenAPI schema once the APIView endpoints carry full schema annotations (see PR #2 follow-ups).
 */

export interface Problem {
  type: string;
  title: string;
  status: number;
  code: string;
  detail: string;
  request_id: string;
  errors?: { field: string | null; code: string; message: string }[];
  meta?: Record<string, unknown>;
}

export interface Page<T> {
  data: T[];
  page?: { number: number; size: number; total: number; has_more: boolean };
}

export interface MembershipSummary {
  institute_id: string;
  slug: string;
  name: string;
  logo_url: string | null;
  member_type: string;
  membership_id: string;
}

export interface LoginResult {
  mfa_required?: boolean;
  institute_id?: string | null;
  memberships?: MembershipSummary[];
}

export interface NavItem {
  key: string;
  label: string;
  path: string;
  icon: string;
}

export interface MeContext {
  user: { id: string; email: string | null; locale: string; mfa_enabled: boolean };
  memberships: MembershipSummary[];
  institute: null | {
    id: string;
    slug: string;
    name: string;
    branding: { primary_color?: string; logo_url?: string };
    status: string;
    read_only: boolean;
    timezone: string;
    currency: string;
    locale: string;
  };
  profile?: { display_name: string } | null;
  campuses?: { id: string; name: string }[];
  roles?: { assignment_id: string; role: string; role_code: string; scope: { type: string; id: string | null; name: string } }[];
  modules?: Record<string, { enabled: boolean; entitled: boolean }>;
  permissions?: string[];
  navigation?: NavItem[];
}

export interface Campus {
  id: string;
  code: string;
  name: string;
  address: Record<string, unknown>;
  timezone: string;
  contact_email: string;
  contact_phone: string;
  status: "active" | "inactive" | "archived";
  is_head_campus: boolean;
  version: number;
}

export interface Member {
  id: string;
  email: string;
  display_name: string;
  member_type: string;
  status: "invited" | "active" | "suspended" | "ended";
  primary_campus_id: string | null;
  joined_at: string | null;
  roles: { assignment_id: string; role_code: string; scope_type: string; scope_id: string | null }[];
}

export interface Role {
  id: string;
  code: string;
  name: string;
  description: string;
  default_scope_type: string;
  is_locked: boolean;
  status: string;
  permissions: { code: string; effect: "allow" | "deny" }[];
}

export interface SettingValue {
  key: string;
  value: unknown;
  source: "default" | "institute" | "campus";
  version: number;
  override_mode: "override_allowed" | "locked";
  description: string;
  schema: { type?: string; enum?: unknown[]; minimum?: number; maximum?: number };
  scopes: string[];
  default: unknown;
}

export interface ModuleInfo {
  code: string;
  name: string;
  tier: string;
  toggleable: boolean;
  implemented: boolean;
  depends_on: string[];
  enabled: boolean;
  entitled: boolean;
}

export interface AuditEntry {
  id: string;
  occurred_at: string;
  actor_type: string;
  actor_user_id: string | null;
  campus_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  changes: Record<string, [unknown, unknown] | unknown>;
  context: Record<string, unknown>;
  request_id: string;
}

export interface PlatformInstitute {
  id: string;
  slug: string;
  legal_name: string;
  display_name: string;
  institute_type: string;
  status: string;
  status_reason: string;
  default_timezone: string;
  default_currency: string;
  created_at: string;
}

export interface PlatformDashboard {
  institutes: { total: number; by_status: Record<string, number> };
  modules: { catalog: number; implemented: number };
}
