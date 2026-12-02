from yadunex.platform_core.common.modules import HARD, ModuleManifest, NavItem, Perm

REVIEWERS = ("coordinator", "campus_admin", "director")

MANIFEST = ModuleManifest(
    code="admissions",
    name="Admission & Enrollment",
    tier="core",
    depends_on={"academics": HARD, "students": HARD},
    permissions=(
        Perm("admissions.cycle.view", "View admission cycles", default_roles=REVIEWERS),
        Perm(
            "admissions.cycle.configure", "Open, close and configure admission cycles", default_roles=("campus_admin",)
        ),
        Perm("admissions.application.view", "View applications", default_roles=REVIEWERS),
        Perm(
            "admissions.application.create",
            "Enter applications on behalf of applicants",
            default_roles=("coordinator", "campus_admin"),
        ),
        Perm("admissions.application.update", "Review applications", default_roles=("coordinator", "campus_admin")),
        Perm(
            "admissions.application.approve",
            "Offer seats, reject and enroll",
            sensitive=True,
            default_roles=("campus_admin", "director"),
        ),
    ),
    nav=(NavItem("admissions", "Admissions", "/admissions", "admissions.application.view", "inbox", group="People"),),
)
