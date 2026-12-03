from yadunex.platform_core.common.modules import HARD, ModuleManifest, NavItem, Perm

MANIFEST = ModuleManifest(
    code="lms",
    name="Learning Management System",
    tier="professional",
    depends_on={"academics": HARD, "students": HARD, "faculty": HARD},
    permissions=(
        Perm(
            "lms.content.view",
            "View course content and progress",
            default_roles=("director", "coordinator", "campus_admin", "faculty"),
        ),
        Perm("lms.content.create", "Publish course content", default_roles=("coordinator", "campus_admin", "faculty")),
    ),
    nav=(NavItem("lms", "Courses", "/lms", "lms.content.view", "graduation-cap", group="Academics"),),
)
