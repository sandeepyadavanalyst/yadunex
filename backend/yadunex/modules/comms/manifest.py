from yadunex.platform_core.common.modules import SOFT, ModuleManifest, NavItem, Perm

SENDERS = ("director", "coordinator", "campus_admin", "faculty")

MANIFEST = ModuleManifest(
    code="comms",
    name="Communication & Notifications",
    tier="core",
    depends_on={"students": SOFT, "academics": SOFT, "documents": SOFT},
    permissions=(
        Perm("comms.announcement.create", "Send announcements (to the audiences in your scope)", default_roles=SENDERS),
        Perm(
            "comms.announcement.view",
            "See announcements others sent and their delivery reports",
            default_roles=("director", "campus_admin"),
        ),
        Perm(
            "comms.external.create",
            "Send by email / SMS / push (uses the plan's message allowance)",
            sensitive=True,
            default_roles=("director", "campus_admin", "coordinator"),
        ),
    ),
    nav=(NavItem("comms", "Announcements", "/comms", "comms.announcement.create", "megaphone"),),
)
