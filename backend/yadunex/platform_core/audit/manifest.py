from yadunex.platform_core.common.modules import ModuleManifest, NavItem, Perm

MANIFESTS = [
    ModuleManifest(
        code="audit",
        name="Audit & System Administration",
        tier="platform",
        toggleable=False,
        depends_on={"institute": "hard"},
        permissions=(
            Perm("audit.log.view", "View the audit log", default_roles=("director",)),
            Perm("audit.log.export", "Export the audit log", sensitive=True),
        ),
        nav=(NavItem("audit", "Audit log", "/audit", "audit.log.view", "shield", group="Administration"),),
    ),
]
