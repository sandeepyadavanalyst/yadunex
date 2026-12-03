from yadunex.platform_core.common.modules import HARD, SOFT, ModuleManifest, NavItem, Perm, Setting

STAFF_VIEW = ("director", "coordinator", "campus_admin", "finance_manager", "exam_controller", "faculty")
ADMINS = ("coordinator", "campus_admin")

MANIFEST = ModuleManifest(
    code="students",
    name="Student Information",
    tier="core",
    depends_on={"academics": HARD, "documents": SOFT, "comms": SOFT},
    permissions=(
        Perm("students.student.view", "View students", default_roles=(*STAFF_VIEW, "student", "guardian")),
        Perm("students.student.create", "Create students", default_roles=ADMINS),
        Perm("students.student.update", "Edit student records", default_roles=ADMINS),
        Perm("students.student.delete", "Withdraw students", sensitive=True, default_roles=ADMINS),
        Perm("students.student.import", "Bulk import students", default_roles=ADMINS),
        Perm("students.student.assign", "Give students and guardians a login", default_roles=ADMINS),
        Perm(
            "students.sensitive_profile.view",
            "View date of birth and other sensitive details",
            sensitive=True,
            default_roles=("campus_admin", "student", "guardian"),
        ),
        Perm("students.guardian.view", "View guardians", default_roles=(*ADMINS, "director", "faculty", "guardian")),
        Perm("students.guardian.update", "Add, edit and unlink guardians", default_roles=ADMINS),
        Perm("students.transfer.create", "Request section, program or campus transfers", default_roles=ADMINS),
        Perm(
            "students.transfer.approve", "Approve or reject transfers", sensitive=True, default_roles=("campus_admin",)
        ),
        Perm("students.promotion.publish", "Promote sections to the next academic year", sensitive=True),
    ),
    settings=(
        Setting(
            "students.custom_fields",
            {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["key", "label"],
                    "properties": {
                        "key": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,31}$"},
                        "label": {"type": "string"},
                        "required": {"type": "boolean"},
                    },
                },
            },
            [],
            scopes=("institute",),
            description="Extra fields captured for every student",
        ),
    ),
    nav=(NavItem("students", "Students", "/students", "students.student.view", "users", group="People"),),
)
