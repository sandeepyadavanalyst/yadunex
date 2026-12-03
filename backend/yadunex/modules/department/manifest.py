from yadunex.platform_core.common.modules import HARD, ModuleManifest, NavItem, Perm

VIEWERS = (
    "director",
    "coordinator",
    "campus_admin",
    "finance_manager",
    "exam_controller",
    "inventory_manager",
    "faculty",
)

MANIFEST = ModuleManifest(
    code="department",
    name="Department Management",
    tier="core",
    depends_on={"campus": HARD},
    permissions=(
        Perm("department.unit.view", "View departments and organisational units", default_roles=VIEWERS),
        Perm("department.unit.configure", "Create, edit, move and archive departments"),
    ),
    nav=(
        NavItem(
            "departments", "Departments", "/academics/departments", "department.unit.view", "sitemap", group="Academics"
        ),
    ),
)
