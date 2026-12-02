# YADUNEX — Database ER Diagrams (Deliverable #10)

Conventions (all tables unless stated otherwise):
- PK `id UUID` (UUIDv7, time-ordered → index-friendly; ADR-007).
- Tenant tables: `tenant_id UUID NOT NULL`, `UNIQUE(tenant_id, id)`, RLS enabled, composite FKs to tenant parents.
- Campus-scoped tables: `campus_id UUID` (NOT NULL unless the record may be institute-level).
- Audit columns: `created_at`, `created_by`, `updated_at`, `updated_by`, `version INT` (optimistic locking).
- Soft delete where appropriate: `deleted_at`, `deleted_by` (partial unique indexes use `WHERE deleted_at IS NULL`).
- Financial and academic documents are **immutable after issue**. Corrections are new documents (reversal / revision), never UPDATE or DELETE.

Data domains (brief §13):

| Domain | Prefix / app | Tenant column | RLS |
|---|---|---|---|
| 1. Platform | `platform_*` | – | No (app role has SELECT only on catalog tables) |
| 2. Tenant | `tenancy_*` (institute, campus, settings) | `tenant_id` (institute: `id`) | Yes (except `institute` row lookup via a security-definer function) |
| 3. Campus | carried as `campus_id` on tenant tables | — | via tenant |
| 4. Identity | `identity_*` | – (global) | No. Only reachable via identity service. |
| 5. Module | `<module>_*` | `tenant_id` | Yes |
| 6. Transactional | module tables (attendance, payments…) | `tenant_id` | Yes, partitioned where high-volume |
| 7. Audit | `audit_*` | `tenant_id` (nullable for platform events) | Yes (tenant rows) |

---

## 1. Platform, tenancy, identity, RBAC, config, audit

```mermaid
erDiagram
    ORGANIZATION ||--o{ INSTITUTE : owns
    INSTITUTE ||--o{ CAMPUS : has
    INSTITUTE ||--o{ INSTITUTE_DOMAIN : "served at"
    INSTITUTE ||--|| PLATFORM_DATA_PLACEMENT : "placed in"
    INSTITUTE ||--o{ TENANT_MODULE : enables
    PLATFORM_MODULE ||--o{ TENANT_MODULE : "enabled as"
    TENANT_MODULE ||--o{ TENANT_MODULE_CAMPUS : "per campus"

    IDENTITY_USER ||--o{ MEMBERSHIP : "belongs via"
    INSTITUTE ||--o{ MEMBERSHIP : "has members"
    MEMBERSHIP ||--|| PERSON_PROFILE : "profile in tenant"
    IDENTITY_USER ||--o{ AUTH_SESSION : sessions
    IDENTITY_USER ||--o{ MFA_FACTOR : factors
    IDENTITY_USER ||--o{ PLATFORM_STAFF : "may be"

    PLATFORM_PERMISSION ||--o{ ROLE_PERMISSION : "granted in"
    PLATFORM_ROLE_TEMPLATE ||--o{ ROLE : "cloned to"
    INSTITUTE ||--o{ ROLE : defines
    ROLE ||--o{ ROLE_PERMISSION : contains
    MEMBERSHIP ||--o{ ROLE_ASSIGNMENT : holds
    ROLE ||--o{ ROLE_ASSIGNMENT : "assigned as"
    MEMBERSHIP ||--o{ USER_PERMISSION_OVERRIDE : "has overrides"

    CONFIG_DEFINITION ||--o{ CONFIG_VALUE : "valued by"
    INSTITUTE ||--o{ CONFIG_VALUE : configures
    CAMPUS ||--o{ CONFIG_VALUE : overrides

    INSTITUTE ||--o{ AUDIT_LOG : records
    INSTITUTE ||--o{ NUMBER_SEQUENCE : numbers
    INSTITUTE ||--o{ EVENT_OUTBOX : emits

    ORGANIZATION {
        uuid id PK
        string name
        string legal_name
        string status
    }
    INSTITUTE {
        uuid id PK "== tenant_id"
        uuid organization_id FK
        string slug UK "subdomain"
        string legal_name
        string display_name
        string institute_type "school|college|coaching|training|..."
        string status "pending|trialing|active|suspended|deactivated|archived"
        string default_locale
        string default_timezone
        string default_currency
        jsonb branding
        bigint rbac_version
        timestamptz created_at
    }
    INSTITUTE_DOMAIN {
        uuid id PK
        uuid tenant_id FK
        string hostname UK
        string verification_status
        bool is_primary
    }
    PLATFORM_DATA_PLACEMENT {
        uuid tenant_id PK
        string db_alias
        string region
        string storage_bucket
        string status
    }
    CAMPUS {
        uuid id PK
        uuid tenant_id FK
        string code "UK(tenant_id, code)"
        string name
        jsonb address
        string timezone "nullable → inherit"
        string status
    }
    PLATFORM_MODULE {
        string code PK
        string name
        string tier
        jsonb depends_on
        string version
    }
    TENANT_MODULE {
        uuid id PK
        uuid tenant_id FK
        string module_code FK
        string status "enabled|disabled|entitlement_suspended"
        timestamptz status_changed_at
    }
    TENANT_MODULE_CAMPUS {
        uuid id PK
        uuid tenant_id FK
        uuid tenant_module_id FK
        uuid campus_id FK
        bool enabled
    }
    IDENTITY_USER {
        uuid id PK
        citext email UK "nullable"
        string phone_e164 UK "nullable"
        string password_hash "argon2id"
        bool email_verified
        bool phone_verified
        string status
        string preferred_locale
        timestamptz last_login_at
    }
    MFA_FACTOR {
        uuid id PK
        uuid user_id FK
        string type "totp|webauthn|sms"
        bytea secret_encrypted
        timestamptz confirmed_at
    }
    AUTH_SESSION {
        uuid id PK
        uuid user_id FK
        uuid tenant_id "selected institute, nullable"
        string refresh_token_hash
        uuid family_id
        string device_info
        inet ip
        timestamptz expires_at
        timestamptz revoked_at
    }
    PLATFORM_STAFF {
        uuid id PK
        uuid user_id FK
        string platform_role
        bool mfa_enforced
    }
    MEMBERSHIP {
        uuid id PK
        uuid tenant_id FK
        uuid user_id FK "UK(tenant_id,user_id)"
        string member_type "staff|faculty|student|guardian|other"
        string status "invited|active|suspended|ended"
        uuid primary_campus_id FK
        timestamptz joined_at
        timestamptz ended_at
    }
    PERSON_PROFILE {
        uuid id PK
        uuid tenant_id FK
        uuid membership_id FK "nullable: profile may exist before login"
        string first_name
        string last_name
        date date_of_birth
        string gender
        string email
        string phone
        jsonb address
        bytea gov_id_encrypted
        string gov_id_blind_index
        uuid photo_file_id
        jsonb custom_fields
    }
    PLATFORM_PERMISSION {
        string code PK "module.resource.action"
        string module_code
        string realm "tenant|platform"
        bool system_critical
        bool sensitive
    }
    PLATFORM_ROLE_TEMPLATE {
        uuid id PK
        string code UK
        string name
        jsonb permissions
        string default_scope_type
        string segment
    }
    ROLE {
        uuid id PK
        uuid tenant_id FK
        uuid template_id FK "nullable"
        string code "UK(tenant_id, code)"
        string name
        bool is_locked
        string status
    }
    ROLE_PERMISSION {
        uuid id PK
        uuid tenant_id FK
        uuid role_id FK
        string permission_code FK "may include wildcards"
        string effect "allow|deny"
    }
    ROLE_ASSIGNMENT {
        uuid id PK
        uuid tenant_id FK
        uuid membership_id FK
        uuid role_id FK
        string scope_type "institute|campus|org_unit|program|section|subject_offering|self|linked"
        uuid scope_id "nullable for institute/self"
        string source "manual|derived"
        timestamptz valid_from
        timestamptz valid_to
    }
    USER_PERMISSION_OVERRIDE {
        uuid id PK
        uuid tenant_id FK
        uuid membership_id FK
        string permission_code FK
        string effect "allow|deny"
        string scope_type
        uuid scope_id
        string reason
        timestamptz expires_at
    }
    CONFIG_DEFINITION {
        string key PK
        string module_code
        jsonb json_schema
        jsonb default_value
        jsonb allowed_scopes
        bool sensitive
    }
    CONFIG_VALUE {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK "null = institute level"
        string key FK
        jsonb value
        string override_mode "inherit|override_allowed|locked"
        int version
        date effective_from
        bool is_current
        uuid changed_by
        string change_reason
    }
    NUMBER_SEQUENCE {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        string code "e.g. fee_receipt"
        string pattern
        string period_key "e.g. 2026-27"
        bigint next_value
        bool gap_free
    }
    EVENT_OUTBOX {
        uuid id PK
        uuid tenant_id FK
        string event_type
        jsonb payload
        timestamptz occurred_at
        timestamptz published_at
    }
    AUDIT_LOG {
        uuid id PK
        uuid tenant_id "nullable (platform)"
        uuid campus_id
        uuid actor_user_id
        uuid actor_membership_id
        uuid impersonator_user_id
        string action
        string entity_type
        uuid entity_id
        jsonb changes
        string request_id
        inet ip
        string prev_hash
        string hash
        timestamptz occurred_at "partition key (monthly)"
    }
```

## 2. Organization structure & academics

```mermaid
erDiagram
    CAMPUS ||--o{ ORG_UNIT : hosts
    ORG_UNIT ||--o{ ORG_UNIT : "parent of"
    ORG_UNIT ||--o{ PROGRAM : offers
    PROGRAM ||--o{ CURRICULUM_VERSION : "versioned by"
    CURRICULUM_VERSION ||--o{ CURRICULUM_SUBJECT : includes
    SUBJECT ||--o{ CURRICULUM_SUBJECT : "part of"
    PROGRAM ||--o{ PROGRAM_LEVEL : "levels (Grade 5 / Sem 3)"
    ACADEMIC_YEAR ||--o{ TERM : "divided into"
    ACADEMIC_YEAR ||--o{ SECTION : "runs"
    PROGRAM_LEVEL ||--o{ SECTION : "instantiated as"
    CAMPUS ||--o{ SECTION : hosts
    SECTION ||--o{ SUBJECT_OFFERING : "studies"
    SUBJECT ||--o{ SUBJECT_OFFERING : "offered as"
    TERM ||--o{ SUBJECT_OFFERING : "during"
    SUBJECT_OFFERING ||--o{ TEACHING_ASSIGNMENT : "taught by"
    FACULTY_PROFILE ||--o{ TEACHING_ASSIGNMENT : teaches
    ACADEMIC_YEAR ||--o{ ACADEMIC_CALENDAR_EVENT : schedules
    HOLIDAY_CALENDAR ||--o{ ACADEMIC_CALENDAR_EVENT : contains

    ORG_UNIT {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK "null = institute-wide"
        uuid parent_id FK
        string unit_type "faculty|school|department|division|admin_unit"
        string code
        string name
        ltree path "for subtree queries"
        uuid head_membership_id FK
    }
    PROGRAM {
        uuid id PK
        uuid tenant_id FK
        uuid org_unit_id FK
        string code
        string name
        string program_type "grade_band|degree|diploma|course|batch"
        string structure "annual|semester|trimester|modular|rolling"
        int duration_levels
        decimal total_credits
    }
    PROGRAM_LEVEL {
        uuid id PK
        uuid tenant_id FK
        uuid program_id FK
        int sequence
        string name "Grade 5 | Semester 3 | Module A"
    }
    CURRICULUM_VERSION {
        uuid id PK
        uuid tenant_id FK
        uuid program_id FK
        string version_label "2026 regulation"
        date effective_from
        string status
    }
    SUBJECT {
        uuid id PK
        uuid tenant_id FK
        uuid org_unit_id FK
        string code
        string name
        string subject_type "theory|lab|elective|activity"
        decimal credits
    }
    CURRICULUM_SUBJECT {
        uuid id PK
        uuid tenant_id FK
        uuid curriculum_version_id FK
        uuid program_level_id FK
        uuid subject_id FK
        bool is_elective
        string elective_group
    }
    ACADEMIC_YEAR {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK "null = institute-wide"
        string label "2026-27"
        date start_date
        date end_date
        string status "planned|current|closed"
    }
    TERM {
        uuid id PK
        uuid tenant_id FK
        uuid academic_year_id FK
        string name
        date start_date
        date end_date
    }
    SECTION {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid academic_year_id FK
        uuid program_level_id FK
        string name "10-A | CSE-3-B | JEE-Morning-1"
        int capacity
        uuid class_teacher_membership_id FK
        uuid default_room_id FK
    }
    SUBJECT_OFFERING {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid section_id FK
        uuid subject_id FK
        uuid term_id FK
    }
    TEACHING_ASSIGNMENT {
        uuid id PK
        uuid tenant_id FK
        uuid subject_offering_id FK
        uuid faculty_profile_id FK
        string role "primary|assistant|lab"
        date valid_from
        date valid_to
    }
```

## 3. People: students, guardians, faculty, staff, admissions

```mermaid
erDiagram
    PERSON_PROFILE ||--o| STUDENT : "is a"
    PERSON_PROFILE ||--o| GUARDIAN : "is a"
    PERSON_PROFILE ||--o| FACULTY_PROFILE : "is a"
    PERSON_PROFILE ||--o| STAFF_PROFILE : "is a"
    STUDENT ||--o{ GUARDIAN_LINK : "has"
    GUARDIAN ||--o{ GUARDIAN_LINK : "linked to"
    STUDENT ||--o{ ENROLLMENT : "enrolled via"
    SECTION ||--o{ ENROLLMENT : contains
    ENROLLMENT ||--o{ ENROLLMENT_SUBJECT : "takes electives"
    STUDENT ||--o{ STUDENT_TRANSFER : "moves"
    FACULTY_PROFILE ||--o{ FACULTY_CAMPUS_ALLOCATION : "works at"
    STAFF_PROFILE ||--o{ EMPLOYMENT_RECORD : history
    FACULTY_PROFILE ||--o{ EMPLOYMENT_RECORD : history
    ADMISSION_CYCLE ||--o{ APPLICATION : receives
    APPLICATION ||--o{ APPLICATION_DOCUMENT : attaches
    APPLICATION ||--o| STUDENT : "converts to"
    ENQUIRY ||--o| APPLICATION : "becomes"

    STUDENT {
        uuid id PK
        uuid tenant_id FK
        uuid person_profile_id FK
        uuid home_campus_id FK
        string admission_no "UK(tenant_id, admission_no)"
        date admission_date
        string status "active|suspended|withdrawn|graduated|alumni|transferred_out"
        jsonb custom_fields
    }
    GUARDIAN {
        uuid id PK
        uuid tenant_id FK
        uuid person_profile_id FK
        string occupation
    }
    GUARDIAN_LINK {
        uuid id PK
        uuid tenant_id FK
        uuid student_id FK
        uuid guardian_id FK
        string relationship "father|mother|legal_guardian|..."
        bool is_primary
        bool can_pay_fees
        bool can_view_results
        bool can_pickup
        bool receives_notifications
    }
    ENROLLMENT {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid student_id FK
        uuid section_id FK
        uuid academic_year_id FK
        string roll_no
        string status "active|completed|promoted|detained|transferred|withdrawn"
        date start_date
        date end_date
        uuid previous_enrollment_id FK
    }
    STUDENT_TRANSFER {
        uuid id PK
        uuid tenant_id FK
        uuid student_id FK
        string transfer_type "section|program|campus"
        uuid from_enrollment_id FK
        uuid to_enrollment_id FK
        string status "requested|approved|completed|rejected"
        uuid workflow_instance_id
    }
    FACULTY_PROFILE {
        uuid id PK
        uuid tenant_id FK
        uuid person_profile_id FK
        string employee_no
        uuid primary_org_unit_id FK
        jsonb qualifications
        string status
    }
    FACULTY_CAMPUS_ALLOCATION {
        uuid id PK
        uuid tenant_id FK
        uuid faculty_profile_id FK
        uuid campus_id FK
        decimal fte_share
        date valid_from
        date valid_to
    }
    STAFF_PROFILE {
        uuid id PK
        uuid tenant_id FK
        uuid person_profile_id FK
        string employee_no
        uuid org_unit_id FK
        string designation
        uuid reports_to_id FK
    }
    APPLICATION {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid admission_cycle_id FK
        uuid program_id FK
        string application_no
        jsonb form_data
        string status "draft|submitted|under_review|shortlisted|offered|accepted|enrolled|rejected|withdrawn"
        uuid applicant_user_id
    }
```

## 4. Attendance, timetable, leave

```mermaid
erDiagram
    TIMETABLE_VERSION ||--o{ TIMETABLE_SLOT : contains
    PERIOD_TEMPLATE ||--o{ PERIOD_DEFINITION : defines
    TIMETABLE_SLOT }o--|| SUBJECT_OFFERING : schedules
    TIMETABLE_SLOT }o--|| ROOM : "in"
    ATTENDANCE_SESSION ||--o{ ATTENDANCE_RECORD : "has"
    ATTENDANCE_SESSION }o--|| SECTION : "for"
    ATTENDANCE_SESSION }o--o| TIMETABLE_SLOT : "from slot"
    ATTENDANCE_RECORD }o--|| STUDENT : "of"
    LEAVE_POLICY ||--o{ LEAVE_TYPE : defines
    LEAVE_TYPE ||--o{ LEAVE_APPLICATION : "applied as"
    LEAVE_APPLICATION ||--o{ LEAVE_LEDGER_ENTRY : "posts"

    TIMETABLE_VERSION {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid academic_year_id FK
        uuid term_id FK
        string status "draft|published|superseded"
        date effective_from
    }
    TIMETABLE_SLOT {
        uuid id PK
        uuid tenant_id FK
        uuid timetable_version_id FK
        uuid section_id FK
        uuid subject_offering_id FK
        uuid faculty_profile_id FK
        uuid room_id FK
        smallint day_of_week
        uuid period_definition_id FK
    }
    ATTENDANCE_SESSION {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid section_id FK
        uuid subject_offering_id FK "null for daily mode"
        date session_date "partition key"
        string mode "daily|period|session"
        uuid marked_by FK
        timestamptz marked_at
        string source "web|mobile|mobile_offline|qr|device"
        string idempotency_key UK
    }
    ATTENDANCE_RECORD {
        uuid id PK
        uuid tenant_id FK
        uuid attendance_session_id FK
        uuid student_id FK
        date session_date "partition key"
        string status "P|A|L|E|H|OD"
        string remark
    }
    LEAVE_APPLICATION {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid membership_id FK
        uuid leave_type_id FK
        date from_date
        date to_date
        decimal days
        string status
        uuid workflow_instance_id
    }
```

## 5. Fees & payments

```mermaid
erDiagram
    FEE_HEAD ||--o{ FEE_STRUCTURE_LINE : "charged as"
    FEE_STRUCTURE ||--o{ FEE_STRUCTURE_LINE : contains
    FEE_STRUCTURE ||--o{ INSTALLMENT_PLAN : "split into"
    FEE_STRUCTURE ||--o{ FEE_ASSIGNMENT : "applied via"
    STUDENT ||--o{ FEE_ASSIGNMENT : "is billed"
    STUDENT ||--o{ CONCESSION : receives
    FEE_ASSIGNMENT ||--o{ FEE_INVOICE : generates
    FEE_INVOICE ||--o{ FEE_INVOICE_LINE : contains
    FEE_INVOICE ||--o{ PAYMENT_ALLOCATION : "settled by"
    PAYMENT ||--o{ PAYMENT_ALLOCATION : allocates
    PAYMENT ||--o| RECEIPT : "evidenced by"
    PAYMENT ||--o{ PAYMENT_GATEWAY_TXN : "via gateway"
    PAYMENT ||--o{ REFUND : "refunded by"
    FEE_INVOICE ||--o{ CREDIT_NOTE : "corrected by"
    TENANT_PAYMENT_ACCOUNT ||--o{ PAYMENT_GATEWAY_TXN : "merchant"

    FEE_HEAD {
        uuid id PK
        uuid tenant_id FK
        string code
        string name "Tuition|Transport|Hostel|Exam|Library fine"
        string category
        string tax_code
        string ledger_code
        bool refundable
    }
    FEE_STRUCTURE {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK "null = institute-wide"
        uuid academic_year_id FK
        uuid program_id FK
        uuid program_level_id FK
        string quota_category
        string currency
        string status "draft|approved|locked"
        int version
    }
    FEE_INVOICE {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid student_id FK
        string invoice_no "gap-free per sequence"
        date issue_date
        date due_date
        numeric total_amount
        numeric paid_amount
        numeric balance_amount
        string currency
        string status "issued|partially_paid|paid|cancelled|written_off"
    }
    PAYMENT {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid student_id FK
        uuid payer_membership_id FK
        numeric amount
        string currency
        string method "online|cash|cheque|bank_transfer|upi|card|pos"
        string status "initiated|pending|succeeded|failed|reversed"
        string idempotency_key UK
        timestamptz paid_at
    }
    RECEIPT {
        uuid id PK
        uuid tenant_id FK
        uuid payment_id FK
        string receipt_no "gap-free"
        uuid pdf_file_id
        timestamptz issued_at
    }
    PAYMENT_GATEWAY_TXN {
        uuid id PK
        uuid tenant_id FK
        uuid payment_id FK
        string provider
        string provider_order_id UK
        string provider_payment_id
        string status
        jsonb raw_webhook
        bool signature_verified
    }
```

## 6. Examinations & results

```mermaid
erDiagram
    ASSESSMENT_SCHEME ||--o{ ASSESSMENT_COMPONENT : "made of"
    EXAM ||--o{ EXAM_PAPER : schedules
    EXAM_PAPER }o--|| SUBJECT_OFFERING : "for"
    EXAM_PAPER ||--o{ SEATING_ALLOCATION : seats
    EXAM_PAPER ||--o{ MARK_ENTRY : "scored in"
    MARK_ENTRY }o--|| STUDENT : "of"
    GRADING_SCHEME ||--o{ GRADE_BAND : defines
    RESULT_BATCH ||--o{ STUDENT_RESULT : computes
    STUDENT_RESULT ||--o{ SUBJECT_RESULT : details
    RESULT_BATCH }o--|| GRADING_SCHEME : uses

    EXAM {
        uuid id PK
        uuid tenant_id FK
        uuid campus_id FK
        uuid academic_year_id FK
        uuid term_id FK
        string exam_type "unit_test|midterm|final|entrance|practical"
        string status "planned|scheduled|in_progress|marks_entry|moderation|published|closed"
    }
    EXAM_PAPER {
        uuid id PK
        uuid tenant_id FK
        uuid exam_id FK
        uuid subject_offering_id FK
        uuid assessment_component_id FK
        timestamptz starts_at
        int duration_min
        numeric max_marks
        numeric pass_marks
    }
    MARK_ENTRY {
        uuid id PK
        uuid tenant_id FK
        uuid exam_paper_id FK
        uuid student_id FK
        numeric marks
        string absence_code
        string status "draft|submitted|verified|locked"
        int revision
        uuid entered_by FK
        uuid verified_by FK
    }
    GRADING_SCHEME {
        uuid id PK
        uuid tenant_id FK
        string scheme_type "marks|letter|gpa|cgpa|cce"
        int version
    }
    STUDENT_RESULT {
        uuid id PK
        uuid tenant_id FK
        uuid result_batch_id FK
        uuid student_id FK
        uuid enrollment_id FK
        numeric percentage
        numeric gpa
        string grade
        string outcome "pass|fail|promoted|detained|withheld"
        int revision
        timestamptz published_at
    }
```

## 7. Extended modules (structural summary)
To keep this document readable, extended modules are summarized. Their full ERDs are produced in each module's Module Spec at phase start.

| Module | Core entities |
|---|---|
| LMS | `lms_course(tenant, subject_offering?)`, `lms_unit`, `lms_lesson`, `lms_content_item(file/url/video)`, `lms_progress(student, lesson)`, `lms_discussion_thread/post` |
| Assessments | `assignment(subject_offering)`, `assignment_submission(student, files, status, grade)`, `rubric`, `question_bank`, `question`, `quiz`, `quiz_attempt`, `quiz_response` |
| Library | `library_title`, `library_copy(barcode, campus)`, `library_member`, `circulation(issue/return)`, `reservation`, `library_fine → fees` |
| Inventory | `item`, `item_category`, `store(campus)`, `stock_ledger(item, store, qty±, ref)`, `asset(tag, item, location, custodian)`, `asset_maintenance`, `stock_audit` |
| Procurement | `budget`, `purchase_request`, `vendor`, `purchase_order`, `goods_receipt`, `vendor_bill`, `expense_claim`, `expense_payment` |
| Transport | `vehicle`, `driver`, `route`, `route_stop`, `transport_allocation(student, stop, term)`, `trip`, `trip_attendance` |
| Hostel | `hostel_block`, `room`, `bed`, `hostel_allocation`, `mess_plan`, `visitor_log`, `movement_register` |
| Communication | `notification_template`, `notification`, `notification_delivery(channel, status)`, `announcement`, `audience_rule`, `message_thread`, `message`, `device_push_token` |
| Documents | `file_object(tenant, key, mime, size, checksum, scan_status)`, `document`, `document_version`, `folder`, `entity_attachment`, `retention_label` |
| Certificates | `certificate_template(versioned)`, `certificate_request`, `certificate_issue(serial, verification_code, file)` |
| Helpdesk | `ticket_category(sla)`, `ticket`, `ticket_comment`, `ticket_assignment` |
| Events | `event`, `event_registration`, `venue`, `event_attendance` |
| Placement | `company`, `placement_drive`, `eligibility_rule`, `drive_application`, `selection_round`, `offer` |
| Alumni | `alumni_profile(student, consent)`, `alumni_event`, `contribution` |
| Workflow (core) | `workflow_definition(versioned)`, `workflow_step`, `workflow_instance(subject_type, subject_id)`, `workflow_task(assignee)`, `workflow_action_log` |
| Privacy (core) | `consent_record`, `data_subject_request`, `retention_policy`, `legal_hold` |

## 8. Partitioning & volume planning

| Table | Est. rows/yr at 1,000 tenants (avg 2k students) | Strategy |
|---|---|---|
| `attendance_record` | ~2M students × ~200 days × (1–8 periods) ≈ 0.4–3.2 B | Range-partition by `session_date` (monthly); index `(tenant_id, student_id, session_date)`; summary table `attendance_student_summary` maintained incrementally |
| `audit_log` | ~1–2 B | Monthly range partitions; cold partitions moved to cheaper storage / archived to object storage as Parquet |
| `notification_delivery` | ~500M | Monthly partitions, 13-month retention |
| `event_outbox` | high churn | Purge published > 7 days |
| `mark_entry`, `fee_invoice_line`, `payment` | 10–100M | Tenant-leading indexes; no partitioning initially |
