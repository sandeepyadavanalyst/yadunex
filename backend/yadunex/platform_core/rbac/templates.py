"""Default tenant role templates (docs/05 §3). Super Admin is platform-realm and NOT a tenant template.

Template permissions are assembled from module manifests (`Perm.default_roles`), so each new module
contributes its own defaults without editing this file.
"""

from yadunex.platform_core.common.modules import registry

TEMPLATES = [
    {
        "code": "institute_admin",
        "name": "Institute Admin",
        "scope": "institute",
        "locked": True,
        "wildcards": ["*.*.*"],
        "description": "Full administration of the institute",
    },
    {"code": "director", "name": "Director", "scope": "institute", "description": "Oversight and approvals"},
    {"code": "campus_admin", "name": "Campus Admin", "scope": "campus", "description": "Runs one campus"},
    {"code": "coordinator", "name": "Coordinator", "scope": "campus", "description": "Academic coordination"},
    {"code": "finance_manager", "name": "Finance Manager", "scope": "institute", "description": "Fees and finance"},
    {
        "code": "exam_controller",
        "name": "Examination Controller",
        "scope": "institute",
        "description": "Examinations and results",
    },
    {
        "code": "inventory_manager",
        "name": "Inventory Manager",
        "scope": "campus",
        "description": "Inventory and assets",
    },
    {"code": "faculty", "name": "Faculty", "scope": "campus", "description": "Teaching staff"},
    {"code": "student", "name": "Student", "scope": "self", "description": "Learner"},
    {"code": "guardian", "name": "Guardian", "scope": "linked", "description": "Parent or guardian"},
]


def template_permissions(template: dict) -> list[dict]:
    perms = [{"code": w, "effect": "allow"} for w in template.get("wildcards", [])]
    if not template.get("wildcards"):
        perms += [
            {"code": p.code, "effect": "allow"} for p in registry.permissions() if template["code"] in p.default_roles
        ]
    return perms
