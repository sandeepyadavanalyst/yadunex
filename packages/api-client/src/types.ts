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
  /** Sidebar section ("Academics", "People", "Administration"); empty = top level. */
  group?: string;
}

export type ThemePreference = "light" | "dark" | "system";
export interface UserPreferences {
  theme?: ThemePreference;
  density?: "comfortable" | "compact";
  sidebar?: "expanded" | "collapsed";
}

export interface MyProfile {
  email: string | null;
  phone_e164: string | null;
  locale: string;
  preferences: UserPreferences;
  mfa_enabled: boolean;
  password_changed_at: string | null;
  profile: { first_name: string; last_name: string; display_name: string; phone: string } | null;
}

export interface AppNotification {
  id: string;
  kind: string;
  level: "info" | "action" | "warning";
  title: string;
  body: string;
  link: string;
  created_at: string;
  read_at: string | null;
}

export interface SearchResults {
  query: string;
  groups: { key: string; label: string; results: { id: string; title: string; subtitle: string; url: string }[] }[];
}

export interface SessionRow {
  id: string;
  client_type: string;
  device_name: string;
  ip: string | null;
  user_agent: string;
  last_used_at: string | null;
  current: boolean;
  institute_id: string | null;
}

export interface MeContext {
  user: { id: string; email: string | null; locale: string; mfa_enabled: boolean; preferences?: UserPreferences };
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
  billing?: BillingSummary | null;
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
  required_feature: string | null;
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
  status_hold: string;
  default_timezone: string;
  default_currency: string;
  created_at: string;
}

export interface PlatformDashboard {
  institutes: { total: number; by_status: Record<string, number> };
  modules: { catalog: number; implemented: number };
}

// --- Billing (Phase 3) -------------------------------------------------------------------------
export type SubscriptionStatus = "trialing" | "active" | "past_due" | "grace" | "suspended" | "cancelled" | "expired";

export interface BillingSummary {
  status: SubscriptionStatus;
  plan: string;
  trial_ends_at: string | null;
  current_period_end: string;
  grace_ends_at: string | null;
  cancel_at_period_end: boolean;
}

export interface Subscription {
  id: string;
  status: SubscriptionStatus;
  plan: { code: string; name: string; version: number };
  scheduled_plan: { code: string; name: string } | null;
  billing_period: string;
  currency: string;
  price: string | null;
  current_period_start: string;
  current_period_end: string;
  trial_ends_at: string | null;
  grace_ends_at: string | null;
  cancel_at_period_end: boolean;
  addons: { code: string; name: string; quantity: number }[];
}

export interface UsageRow {
  feature: string;
  name: string;
  unit: string;
  kind: string;
  limit: number | null;
  used: number | null;
}

export interface TenantBilling {
  subscription: Subscription | null;
  usage: UsageRow[];
  modules: string[];
  features: Record<string, boolean>;
}

export interface PlanVersion {
  id: string;
  plan: string;
  name?: string;
  version_no: number;
  status: "draft" | "published" | "retired";
  trial_days: number;
  trial_limits: Record<string, number | null>;
  published_at: string | null;
  entitlements: Record<string, boolean | number | null>;
  prices: { currency: string; billing_period: string; pricing_model: string; unit_amount: string }[];
}

export interface PlatformPlan {
  code: string;
  name: string;
  visibility: string;
  active: boolean;
  versions: PlanVersion[];
}

export interface InvoiceSummary {
  id: string;
  number: string;
  tenant_id: string;
  institute?: string;
  status: "issued" | "paid" | "void";
  currency: string;
  subtotal: string;
  tax_total: string;
  total: string;
  amount_paid: string;
  balance: string;
  issued_at: string;
  due_at: string;
  paid_at: string | null;
  period_start: string | null;
  period_end: string | null;
  void_reason: string;
  lines?: { kind: string; description: string; quantity: string; unit_amount: string; amount: string }[];
  payments?: { amount: string; method: string; reference: string; received_at: string }[];
}

export interface FeatureDef {
  code: string;
  kind: "module" | "boolean" | "limit" | "metered";
  name: string;
  unit: string;
}

export interface RevenueMetrics {
  mrr: Record<string, string>;
  arr: Record<string, string>;
  subscriptions_by_status: Record<string, number>;
  expiring_30d: number;
  outstanding: Record<string, string>;
}

// --- Academics & timetable (Phase 4) -----------------------------------------------------------
export interface OrgUnit {
  id: string;
  code: string;
  name: string;
  unit_type: string;
  parent_id: string | null;
  campus_id: string | null;
  head_membership_id: string | null;
  status: string;
  path: string;
}

export interface Term { id: string; name: string; sequence: number; start_date: string; end_date: string }

export interface AcademicYear {
  id: string;
  label: string;
  campus_id: string | null;
  start_date: string;
  end_date: string;
  status: "planned" | "current" | "closed";
  terms: Term[];
}

export interface Program {
  id: string;
  code: string;
  name: string;
  org_unit_id: string;
  program_type: string;
  structure: string;
  duration_levels: number;
  total_credits: string | null;
  status: string;
  levels: { id: string; sequence: number; name: string }[];
}

export interface SubjectRef { id: string; code: string; name: string; subject_type: string; credits: string | null; org_unit_id: string | null; status: string }

export interface Room { id: string; campus_id: string; code: string; name: string; capacity: number; room_type: string; status: string }

export interface Section {
  id: string;
  name: string;
  campus_id: string;
  academic_year_id: string;
  academic_year: string;
  program_id: string;
  program_level_id: string;
  program_level: string;
  capacity: number;
  class_teacher_id: string | null;
  default_room_id: string | null;
  status: string;
}

export interface Offering {
  id: string;
  section_id: string;
  section: string;
  subject: SubjectRef;
  term_id: string | null;
  weekly_periods: number;
  campus_id: string;
  teachers: { assignment_id: string; membership_id: string; role: string }[];
}

export interface Teacher { membership_id: string; member_type: string; display_name: string }

export interface CalendarEvent { id: string; academic_year_id: string; campus_id: string | null; title: string; event_type: string; start_date: string; end_date: string; description: string }

export interface Period { id: string; sequence: number; name: string; start_time: string; end_time: string; is_break: boolean }

export interface BellSchedule { id: string; campus_id: string; name: string; working_days: number[]; periods: Period[] }

export interface TimetableVersion {
  id: string;
  name: string;
  campus_id: string;
  academic_year_id: string;
  academic_year: string;
  term_id: string | null;
  status: "draft" | "published" | "superseded";
  published_at: string | null;
  period_template: BellSchedule;
}

export interface Lesson {
  id: string;
  day_of_week: number;
  period_id: string;
  period: string;
  start_time: string;
  end_time: string;
  section_id: string;
  section: string;
  offering_id: string;
  subject: string;
  subject_code: string;
  teacher_id: string | null;
  room_id: string | null;
  room: string | null;
  version?: string;
}

export interface TemplateInfo { code: string; label: string; programs: string[]; subjects: number }

// --- People (Phase 5) ---------------------------------------------------------------------------
export interface PersonSummary { first_name: string; last_name: string; display_name: string; email: string; phone: string; date_of_birth?: string | null; gender?: string }

export interface StudentRow {
  id: string;
  admission_no: string;
  status: string;
  home_campus_id: string;
  admission_date: string;
  has_login: boolean;
  profile: PersonSummary;
  current: { enrollment_id: string; section_id: string; section: string; academic_year: string; roll_no: string } | null;
}

export interface GuardianOnStudent {
  link_id: string;
  guardian_id: string;
  relationship: string;
  is_primary: boolean;
  can_pay_fees: boolean;
  can_view_results: boolean;
  can_pickup: boolean;
  receives_notifications: boolean;
  has_login: boolean;
  profile: PersonSummary;
  children: number;
}

export interface StudentDetail extends StudentRow {
  custom_fields: Record<string, unknown>;
  guardians: GuardianOnStudent[];
  enrollments: { id: string; section: string; academic_year: string; roll_no: string; status: string; start_date: string; end_date: string | null }[];
  status_reason: string;
}

export interface Transfer { id: string; student_id: string; student_name: string; from_section: string; to_section_id: string; to_section_name: string; status: string; reason: string; decision_note: string; created_at: string; decided_at: string | null }

/** Returned in `meta.matches` of a GUARDIAN_MATCH_UNCONFIRMED (409) from :enroll. */
export interface GuardianMatch {
  guardian_id: string;
  email: string;
  existing_name: string;
  applicant_entered_name: string;
  linked_students: number;
}

export interface AdmissionCycle {
  id: string;
  name: string;
  academic_year_id: string;
  academic_year: string;
  campus_id: string | null;
  status: "draft" | "open" | "closed";
  opens_on: string;
  closes_on: string;
  program_level_ids: string[];
  form_fields: { key: string; label: string; type?: string; required?: boolean; options?: string[] }[];
  public: boolean;
  accepting: boolean;
}

export interface ApplicationRow {
  id: string;
  application_no: string;
  status: string;
  cycle_id: string;
  cycle: string;
  campus_id: string;
  program_level_id: string;
  program_level: string;
  first_name: string;
  last_name: string;
  date_of_birth: string | null;
  gender: string;
  email: string;
  phone: string;
  guardians: { first_name: string; last_name?: string; email?: string; phone?: string; relationship?: string }[];
  form_data: Record<string, unknown>;
  source: string;
  offered_section_id: string | null;
  offered_section: string | null;
  student_id: string | null;
  decision_note: string;
  created_at: string;
}

export interface PublicAdmissions {
  institute: { name: string; branding: { primary_color?: string } };
  campuses: { id: string; name: string }[];
  cycles: { id: string; name: string; campus_id: string | null; closes_on: string; form_fields: AdmissionCycle["form_fields"]; levels: { id: string; name: string }[] }[];
}

export interface FacultyRow { id: string; employee_no: string; designation: string; status: string; org_unit: string | null; joined_on: string | null; campus_ids: string[]; teaching_load: number | null; membership_id: string; display_name: string; email: string }
export interface StaffRow { id: string; employee_no: string; designation: string; status: string; org_unit: string | null; campus_id: string | null; reports_to_id: string | null; membership_id: string; display_name: string; email: string }

// --- Phase 6 -------------------------------------------------------------------------------------------------
export interface StoredFileRef {
  id: string;
  name: string;
  content_type: string;
  size: number;
  purpose: string;
  created_at: string;
  url: string;
}

export type AttendanceStatus = "present" | "absent" | "late" | "excused";

export interface AttendanceRegister {
  session_id: string | null;
  version: number;
  taken: boolean;
  section: { id: string; name: string; academic_year: string };
  offering_id: string | null;
  date: string;
  period: number;
  mode: "daily" | "period";
  can_mark: boolean;
  needs_reason: boolean;
  students: { student_id: string; name: string; roll_no: string; status: AttendanceStatus | null; note: string }[];
}

export interface AttendanceOp {
  op_id: string;
  section_id: string;
  offering_id?: string | null;
  date: string;
  period?: number;
  marks: { student_id: string; status: AttendanceStatus; note?: string }[];
  base_version?: number | null;
  force?: boolean;
  reason?: string;
}

export interface AttendanceOpResult {
  op_id: string;
  status: "applied" | "conflict" | "rejected" | "retry";
  replayed?: boolean;
  code?: string;
  message?: string;
  session_id?: string;
  version?: number;
  changed?: number;
  conflicts?: { student_id: string; server_status: AttendanceStatus; client_status: AttendanceStatus }[];
}

export interface MyClass {
  section_id: string;
  section: string;
  offering_id: string | null;
  subject: string | null;
  taken: boolean;
  student_count: number;
}

export interface AttendanceTotals {
  present: number;
  absent: number;
  late: number;
  excused: number;
  sessions: number;
  percentage: string | null;
}

export interface SectionAttendanceSummary {
  section: { id: string; name: string };
  from: string;
  to: string;
  threshold: number;
  registers_taken: number;
  data: (AttendanceTotals & { student_id: string; name: string; roll_no: string })[];
}

export interface StudentAttendanceSummary {
  student: { id: string; name: string };
  from: string;
  to: string;
  threshold: number;
  totals: AttendanceTotals;
  monthly: { month: string; percentage: string | null }[];
  recent: { date: string; status: AttendanceStatus; note: string; subject: string | null }[];
}

export interface LeaveType {
  id: string;
  code: string;
  name: string;
  annual_quota: string | null;
  paid: boolean;
  requires_attachment: boolean;
  active: boolean;
}

export interface LeaveBalance {
  leave_type_id: string;
  code: string;
  name: string;
  quota: string | null;
  used: string;
  pending: string;
  available: string | null;
  requires_attachment: boolean;
}

export interface LeaveRequestRow {
  id: string;
  membership_id: string;
  name: string;
  leave_type: { id: string; name: string; code: string };
  start_date: string;
  end_date: string;
  half_day: boolean;
  days: string;
  reason: string;
  status: "pending" | "approved" | "rejected" | "cancelled";
  attachment: { id: string; name: string } | null;
  decision_note: string;
  decided_at: string | null;
  created_at: string;
}

export interface StaffDayRow {
  membership_id: string;
  name: string;
  member_type: string;
  status: "present" | "absent" | "half_day" | "on_leave" | null;
  check_in: string | null;
  check_out: string | null;
  source: string | null;
  on_leave: boolean;
}

export interface Announcement {
  id: string;
  title: string;
  body: string;
  scope_type: "institute" | "campus" | "section";
  scope_id: string | null;
  scope_label: string;
  groups: ("students" | "guardians" | "staff")[];
  channels: ("email" | "sms" | "push")[];
  sent_at: string;
  sent_by: string;
  attachment: { id: string; name: string } | null;
  read_at: string | null;
  report?: {
    recipients: number;
    in_app: { total: number; read: number };
    channels: Record<string, Partial<Record<"sent" | "failed" | "no_address", number>>>;
  };
}

export interface AudiencePreview {
  recipients: number;
  in_app: number;
  channels: Record<string, { reachable: number; unreachable: number; allowance: number | null; used: number; fits: boolean }>;
}

export interface DocumentRow {
  id: string;
  title: string;
  description: string;
  category: string;
  scope_type: "institute" | "campus" | "section";
  scope_id: string | null;
  scope_label: string;
  audience: "staff" | "everyone";
  file: StoredFileRef;
  published_by: string;
  created_at: string;
}

export interface LmsCourse {
  offering_id: string;
  subject: string;
  section: string;
  items: number;
  completed: number | null;
  mode: "edit" | "staff" | "learner" | "family" | null;
}

export interface LmsItem {
  id: string;
  title: string;
  kind: "text" | "link" | "file";
  body: string;
  url: string;
  file: StoredFileRef | null;
  position: number;
  published: boolean;
  completed: boolean | null;
}
