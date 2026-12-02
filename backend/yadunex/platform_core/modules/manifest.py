from yadunex.modules.catalog import CATALOG
from yadunex.platform_core.common.modules import ModuleManifest, NavItem, Perm

MANIFESTS = [
    ModuleManifest(
        code="modules",
        name="Module Management",
        tier="platform",
        toggleable=False,
        depends_on={"institute": "hard"},
        permissions=(
            Perm("modules.module.view", "View modules", default_roles=("director",)),
            Perm("modules.module.configure", "Enable and disable modules", sensitive=True),
        ),
        nav=(
            NavItem("modules", "Modules", "/settings/modules", "modules.module.view", "grid", group="Administration"),
        ),
    ),
    *CATALOG,
]
