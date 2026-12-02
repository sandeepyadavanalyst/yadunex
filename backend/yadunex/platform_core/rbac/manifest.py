from yadunex.platform_core.common.modules import ModuleManifest, NavItem, Perm, Setting

MANIFESTS = [
    ModuleManifest(
        code="iam",
        name="User & Access Management",
        tier="platform",
        toggleable=False,
        depends_on={"institute": "hard", "campus": "hard"},
        permissions=(
            Perm("iam.member.view", "View members", default_roles=("director", "campus_admin")),
            Perm("iam.member.create", "Invite members", default_roles=("campus_admin",)),
            Perm("iam.member.update", "Suspend / reactivate members", sensitive=True),
            Perm("iam.role.view", "View roles", default_roles=("director", "campus_admin")),
            Perm("iam.role.configure", "Create and edit roles", sensitive=True, system_critical=True),
            Perm(
                "iam.assignment.assign",
                "Assign roles",
                sensitive=True,
                system_critical=True,
                default_roles=("campus_admin",),
            ),
            Perm("iam.override.configure", "Grant or deny individual permissions", sensitive=True),
        ),
        settings=(
            Setting(
                "iam.password_min_length",
                {"type": "integer", "minimum": 10, "maximum": 128},
                10,
                scopes=("institute",),
                description="Minimum password length (platform floor is 10)",
            ),
        ),
        nav=(NavItem("iam", "Users & Roles", "/iam", "iam.member.view", "users", group="Administration"),),
    ),
]
