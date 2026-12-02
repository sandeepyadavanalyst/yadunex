from yadunex.platform_core.common.modules import HARD, SOFT, ModuleManifest, NavItem, Perm

MANIFEST = ModuleManifest(
    code="timetable",
    name="Timetable & Scheduling",
    tier="standard",
    depends_on={"academics": HARD, "students": SOFT, "faculty": SOFT},
    permissions=(
        Perm(
            "timetable.timetable.view",
            "View timetables",
            default_roles=("director", "coordinator", "campus_admin", "exam_controller", "faculty"),
        ),
        Perm(
            "timetable.timetable.update",
            "Edit draft timetables and period structures",
            default_roles=("coordinator", "campus_admin"),
        ),
        Perm("timetable.timetable.publish", "Publish timetables", default_roles=("coordinator", "campus_admin")),
    ),
    nav=(NavItem("timetable", "Timetable", "/timetable", "timetable.timetable.view", "calendar", group="Academics"),),
)
