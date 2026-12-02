"""Default plan catalog (docs/06 §4). Placeholder commercial values: names, prices and limits are data
and are expected to be changed by platform staff (open decision D9)."""

from decimal import Decimal

CORE = [
    "dashboard",
    "department",
    "academics",
    "admissions",
    "students",
    "faculty",
    "attendance",
    "fees",
    "comms",
    "documents",
    "reports",
]
STANDARD = ["staff", "timetable", "hr_attendance", "leave", "exams", "results", "assessments", "certificates"]
PROFESSIONAL = ["lms", "library", "inventory", "transport", "hostel", "helpdesk", "events", "procurement"]
ENTERPRISE = ["placement", "alumni"]
UNLIMITED = None


def _modules(*groups):
    return {f"module:{m}": True for g in groups for m in g}


def _limits(campuses, users, students, faculty, storage, api, sms, email, retention):
    return {
        "limit:max_campuses": campuses,
        "limit:max_users": users,
        "limit:max_students": students,
        "limit:max_faculty": faculty,
        "limit:storage_gb": storage,
        "rate:api_requests_per_min": api,
        "metered:sms_messages": sms,
        "metered:email_messages": email,
        "limit:audit_retention_years": retention,
    }


def _flags(custom_domain=False, sso=False, public_api=False, dedicated_db=False):
    return {
        "feature:custom_domain": custom_domain,
        "feature:sso": sso,
        "feature:public_api": public_api,
        "feature:dedicated_db": dedicated_db,
    }


def _prices(monthly, annual):
    return [("USD", "monthly", Decimal(monthly)), ("USD", "annual", Decimal(annual))]


PLANS = [
    {
        "code": "trial",
        "name": "Free Trial",
        "sort": 0,
        "visibility": "public",
        "trial_days": 30,
        "entitlements": {
            **_modules(CORE, STANDARD, PROFESSIONAL),
            **_limits(1, 500, 200, 30, 2, 300, 100, 2000, 1),
            **_flags(),
        },
        "prices": _prices("0", "0"),
    },
    {
        "code": "basic",
        "name": "Basic",
        "sort": 1,
        "visibility": "public",
        "trial_days": 0,
        "entitlements": {**_modules(CORE), **_limits(1, 1500, 500, 50, 10, 600, 1000, 10000, 2), **_flags()},
        "prices": _prices("49", "490"),
    },
    {
        "code": "standard",
        "name": "Standard",
        "sort": 2,
        "visibility": "public",
        "trial_days": 0,
        "entitlements": {
            **_modules(CORE, STANDARD),
            **_limits(3, 8000, 2500, 250, 50, 1500, 5000, 50000, 3),
            **_flags(custom_domain=True),
        },
        "prices": _prices("149", "1490"),
    },
    {
        "code": "professional",
        "name": "Professional",
        "sort": 3,
        "visibility": "public",
        "trial_days": 0,
        "entitlements": {
            **_modules(CORE, STANDARD, PROFESSIONAL),
            **_limits(10, 35000, 10000, 1000, 250, 5000, 20000, 250000, 5),
            **_flags(custom_domain=True, public_api=True),
        },
        "prices": _prices("399", "3990"),
    },
    {
        "code": "enterprise",
        "name": "Enterprise",
        "sort": 4,
        "visibility": "public",
        "trial_days": 0,
        "entitlements": {
            **_modules(CORE, STANDARD, PROFESSIONAL, ENTERPRISE),
            **_limits(UNLIMITED, UNLIMITED, UNLIMITED, UNLIMITED, 1000, 15000, 100000, 1000000, 7),
            **_flags(custom_domain=True, sso=True, public_api=True),
        },
        "prices": _prices("999", "9990"),
    },
    {
        "code": "custom_enterprise",
        "name": "Custom Enterprise",
        "sort": 5,
        "visibility": "private",
        "trial_days": 0,
        "entitlements": {
            **_modules(CORE, STANDARD, PROFESSIONAL, ENTERPRISE),
            **_limits(UNLIMITED, UNLIMITED, UNLIMITED, UNLIMITED, UNLIMITED, 50000, UNLIMITED, UNLIMITED, 10),
            **_flags(custom_domain=True, sso=True, public_api=True, dedicated_db=True),
        },
        "prices": _prices("0", "0"),
    },
]

ADDONS = [
    {
        "code": "extra_campus",
        "name": "Additional campus",
        "entitlements": {"limit:max_campuses": 1},
        "prices": [
            {"currency": "USD", "billing_period": "monthly", "unit_amount": "25.00"},
            {"currency": "USD", "billing_period": "annual", "unit_amount": "250.00"},
        ],
    },
    {
        "code": "storage_50gb",
        "name": "Extra 50 GB storage",
        "entitlements": {"limit:storage_gb": 50},
        "prices": [
            {"currency": "USD", "billing_period": "monthly", "unit_amount": "10.00"},
            {"currency": "USD", "billing_period": "annual", "unit_amount": "100.00"},
        ],
    },
    {
        "code": "sms_10k",
        "name": "10,000 SMS per month",
        "entitlements": {"metered:sms_messages": 10000},
        "prices": [
            {"currency": "USD", "billing_period": "monthly", "unit_amount": "30.00"},
            {"currency": "USD", "billing_period": "annual", "unit_amount": "300.00"},
        ],
    },
    {
        "code": "transport",
        "name": "Transport module",
        "entitlements": {"module:transport": True},
        "prices": [
            {"currency": "USD", "billing_period": "monthly", "unit_amount": "40.00"},
            {"currency": "USD", "billing_period": "annual", "unit_amount": "400.00"},
        ],
    },
]
