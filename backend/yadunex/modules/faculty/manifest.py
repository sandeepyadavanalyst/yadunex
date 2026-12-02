from yadunex.platform_core.common.modules import HARD, ModuleManifest, NavItem, Perm

VIEW = ("director", "coordinator", "campus_admin", "exam_controller")

MANIFESTS = [
    ModuleManifest(
        code="faculty",
        name="Faculty Management",
        tier="core",
        depends_on={"department": HARD, "academics": HARD},
        permissions=(
            Perm("faculty.profile.view", "View the faculty directory", default_roles=(*VIEW, "faculty")),
            Perm("faculty.profile.create", "Add faculty", default_roles=("campus_admin",)),
            Perm(
                "faculty.profile.update", "Edit faculty records and campus allocations", default_roles=("campus_admin",)
            ),
        ),
        nav=(NavItem("faculty", "Faculty", "/people/faculty", "faculty.profile.view", "user-check", group="People"),),
    ),
    ModuleManifest(
        code="staff",
        name="Staff Management",
        tier="standard",
        depends_on={"department": HARD},
        permissions=(
            Perm("staff.profile.view", "View the staff directory", default_roles=VIEW),
            Perm("staff.profile.create", "Add staff", default_roles=("campus_admin",)),
            Perm("staff.profile.update", "Edit staff records", default_roles=("campus_admin",)),
        ),
        nav=(NavItem("staff", "Staff", "/people/staff", "staff.profile.view", "briefcase", group="People"),),
    ),
]
