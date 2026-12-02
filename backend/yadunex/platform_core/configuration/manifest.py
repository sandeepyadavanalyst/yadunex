from yadunex.platform_core.common.modules import ModuleManifest, NavItem, Perm

MANIFESTS = [
    ModuleManifest(
        code="config",
        name="Configuration",
        tier="platform",
        toggleable=False,
        depends_on={"institute": "hard", "campus": "hard"},
        permissions=(
            Perm(
                "config.setting.view",
                "View settings",
                default_roles=("director", "coordinator", "campus_admin", "finance_manager", "exam_controller"),
            ),
            Perm("config.setting.configure", "Change settings", sensitive=True, default_roles=("campus_admin",)),
        ),
        nav=(NavItem("settings", "Settings", "/settings", "config.setting.view", "settings", group="Administration"),),
    ),
]
