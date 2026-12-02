"""Sellable capabilities (docs/06 §2). Values: module/boolean → bool; limit → int or None (unlimited);
metered → monthly allowance int or None. Module features are derived from the module catalog."""

from dataclasses import dataclass

from yadunex.platform_core.common.modules import registry


@dataclass(frozen=True)
class FeatureDef:
    code: str
    kind: str  # module | boolean | limit | metered
    name: str
    unit: str = ""


STATIC_FEATURES = [
    FeatureDef("limit:max_campuses", "limit", "Campuses", "campuses"),
    FeatureDef("limit:max_users", "limit", "Users (all member types)", "users"),
    FeatureDef("limit:max_students", "limit", "Students", "students"),
    FeatureDef("limit:max_faculty", "limit", "Faculty", "faculty"),
    FeatureDef("limit:storage_gb", "limit", "File storage", "GB"),
    FeatureDef("limit:audit_retention_years", "limit", "Audit retention", "years"),
    FeatureDef("rate:api_requests_per_min", "limit", "API requests per minute", "requests/min"),
    FeatureDef("metered:sms_messages", "metered", "SMS per month", "messages"),
    FeatureDef("metered:email_messages", "metered", "Emails per month", "messages"),
    FeatureDef("feature:custom_domain", "boolean", "Custom domain"),
    FeatureDef("feature:sso", "boolean", "Single sign-on (SAML/OIDC)"),
    FeatureDef("feature:public_api", "boolean", "Public API & webhooks"),
    FeatureDef("feature:dedicated_db", "boolean", "Dedicated database"),
]


def all_features() -> dict[str, FeatureDef]:
    out = {f.code: f for f in STATIC_FEATURES}
    for m in registry.all():
        if m.toggleable:
            out[f"module:{m.code}"] = FeatureDef(f"module:{m.code}", "module", m.name)
    return out


def default_value(feature: FeatureDef):
    """What a tenant gets for a feature nobody granted: nothing."""
    return False if feature.kind in ("module", "boolean") else 0
