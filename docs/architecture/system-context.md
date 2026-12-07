# YADUNEX — System Context (C4 Level 1)

| Field | Value |
|---|---|
| Version | 1.0 (for user review) |
| Date | 2026-12-07 |
| Status | **Approved 2026-12-07** (approval pack §23 item 8–10). |
| Parent | [architecture-approval-pack.md](architecture-approval-pack.md) §4 |

## 1. Purpose
This document shows YADUNEX as a single system: who uses it, which external systems it depends on, and where the trust boundaries are. Internal structure is in [component-architecture.md](component-architecture.md).

## 2. Context diagram

```mermaid
flowchart TB
    subgraph PlatformPeople["Platform operator (YADUNEX company)"]
        PSA["SaaS Super Admin"]
        POA["Platform Operations Admin"]
        PSM["Subscription Manager"]
        PBA["Billing Administrator"]
        PSUP["Support Administrator"]
        PAN["Platform Analyst"]
    end

    subgraph TenantPeople["Institute users (per tenant)"]
        OWN["Institute Owner"]
        ADM["Institute Admin / Director / Branch Admin"]
        OPS["Academic Coordinator / Admission Officer /<br/>Accountant / Examination Controller"]
        FAC["Faculty"]
        STU["Student"]
        GUA["Parent / Guardian"]
    end

    APP["Prospective applicant<br/>(anonymous, admission form)"]
    REG["Prospective institute<br/>(registration request)"]
    VER["Third-party verifier<br/>(certificate / receipt check)"]

    YX(("YADUNEX<br/>Multi-tenant education<br/>management SaaS"))

    subgraph External["External systems"]
        PG["Payment gateways<br/>(institute merchant accounts +<br/>platform merchant account)"]
        SMS["SMS provider<br/>(DLT-registered templates)"]
        WA["WhatsApp Business provider<br/>(later)"]
        EML["Email provider<br/>(SPF / DKIM)"]
        PUSH["FCM / APNs push"]
        VC["Video meeting providers<br/>(Zoom / Google Meet / Teams links)"]
        OBJ["Object storage + KMS<br/>(cloud provider)"]
        TAX["GST / e-invoicing<br/>(later, if applicable)"]
        IDP["Institute SSO IdP<br/>(later, enterprise)"]
        ACC["Accounting export targets<br/>(Tally / spreadsheets)"]
    end

    PSA & POA & PSM & PBA & PSUP & PAN -->|"Platform console<br/>(separate host, MFA)"| YX
    OWN & ADM & OPS -->|"Institute web portal"| YX
    FAC -->|"Web + mobile app"| YX
    STU & GUA -->|"Mobile app + web"| YX
    APP -->|"Public admission form"| YX
    REG -->|"Public registration form"| YX
    VER -->|"Public verification page"| YX

    YX -->|"Create order / refund"| PG
    PG -->|"Signed webhooks + settlement reports"| YX
    YX --> SMS & WA & EML & PUSH
    YX -->|"Store meeting links only"| VC
    YX --> OBJ
    YX -.-> TAX
    YX -.->|"SAML / OIDC"| IDP
    YX -->|"File export"| ACC
```

Dashed lines are post-MVP integrations.

## 3. Actors

| Actor | Realm | Primary channel | Typical goals |
|---|---|---|---|
| SaaS Super Admin | Platform | Platform console | Approve tenants, manage plans, platform security policy |
| Platform Operations Admin | Platform | Platform console | Tenant health, maintenance windows, incident handling |
| Subscription Manager | Platform | Platform console | Plans, trials, upgrades, entitlement overrides |
| Billing Administrator | Platform | Platform console | SaaS invoices, payments, reconciliation, dunning |
| Support Administrator | Platform | Platform console | Support tickets; requests time-boxed support access to a tenant |
| Platform Analyst | Platform | Platform console | Aggregated, non-personal metrics only |
| Institute Owner | Tenant | Web | Contract, billing, ownership, data export; final authority in tenant |
| Institute Admin, Director, Branch Admin | Tenant | Web, mobile (read) | Configure and run the institute or a branch |
| Academic Coordinator, Admission Officer, Accountant, Examination Controller | Tenant | Web | Run academic, admission, finance and exam operations |
| Faculty | Tenant | Mobile-first + web | Attendance, assignments, marks, resources, online classes |
| Student | Tenant | Mobile + web | Timetable, attendance, assignments, results, fees view |
| Parent/Guardian | Tenant | Mobile-first | Fees, attendance, results, communication, consent |
| Applicant | Anonymous → tenant | Web | Submit an admission application |
| Prospective institute | Anonymous → platform | Web | Request a tenant |
| Third-party verifier | Anonymous | Web | Verify a certificate or receipt by code |

## 4. External systems

| System | Direction | Data exchanged | Trust notes |
|---|---|---|---|
| Payment gateway | Both | Order amount, reference, payer contact (minimal); status webhooks; settlement files | Webhooks verified by signature; amounts re-checked against server records; idempotent processing |
| SMS provider | Out | Phone number, templated message | DLT template IDs; no sensitive content in SMS |
| Email provider | Out | Email, message | Per-tenant sender identity; no attachments containing sensitive PII without access control (links instead) |
| Push (FCM/APNs) | Out | Device token, short notification | Payload must not contain sensitive data; app fetches detail after authentication |
| Video meeting providers | Link only | Meeting URL stored on a session | No integration credentials in MVP |
| Object storage + KMS | Out | Files under tenant prefixes; encryption keys | Private buckets; presigned URLs after authorization |
| SSO IdP (later) | Both | Assertions | Per-tenant configuration; never cross-tenant |
| Accounting export | Out | Ledger export files | Generated as tenant-scoped, audited exports |

## 5. Trust boundaries

| ID | Boundary | Crossed by | Primary controls |
|---|---|---|---|
| TB-1 | Internet → edge | All clients | TLS, WAF, rate limits, bot protection |
| TB-2 | Edge → application | API calls | Authentication, CSRF/Origin checks (web), token validation (mobile) |
| TB-3 | Platform realm ↔ tenant realm | Platform staff | Separate app, host, session and permission namespace; tenant data only via a support access grant |
| TB-4 | Tenant A ↔ Tenant B | Any tenant user, any job | Membership-derived context, ORM scoping, RLS, composite FKs, tenant-prefixed storage/cache |
| TB-5 | Application → database | Application roles | Non-owner role, `NOBYPASSRLS`, transaction-local tenant GUC |
| TB-6 | Application → external providers | Outbound calls | Secrets in a vault; minimal data; adapters |
| TB-7 | External providers → application | Webhooks | Signature verification, replay protection, idempotency |
| TB-8 | Anonymous public endpoints | Applicants, verifiers, registrants | Rate limits, CAPTCHA, no data disclosure beyond the specific record |

Threats per boundary are analysed in [tenant-threat-model.md](../security/tenant-threat-model.md).

## 6. Key data flows (high level)

| Flow | Path | Notes |
|---|---|---|
| Daily attendance | Faculty mobile → API → DB (tenant) → notify → guardian push/SMS | Offline queue on device; idempotent sync |
| Online fee payment | Guardian app → API (create order) → gateway → webhook → API → receipt → notify | Money goes to the institute's merchant account (assumption ASM-004) |
| Admission | Public form → API (tenant resolved from URL, no authorization granted) → application record → staff review | Anonymous input is untrusted, rate-limited, stored only in that tenant |
| Tenant registration | Public form → platform registration queue → Super Admin approval → provisioning | No tenant exists until approval |
| Platform metrics | Scheduled job per tenant → aggregated, non-PII metrics table → platform console | Platform staff never query raw tenant tables |
