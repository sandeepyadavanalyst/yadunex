from yadunex.platform_core.common.modules import HARD, ModuleManifest, NavItem, Perm, Setting

ALL_STAFF = (
    "director",
    "coordinator",
    "campus_admin",
    "finance_manager",
    "exam_controller",
    "inventory_manager",
    "faculty",
)
ACADEMIC_ADMINS = ("coordinator", "campus_admin")

MANIFEST = ModuleManifest(
    code="academics",
    name="Academic Management",
    tier="core",
    depends_on={"department": HARD},
    permissions=(
        Perm("academics.year.view", "View academic years, terms and calendar", default_roles=ALL_STAFF),
        Perm("academics.year.configure", "Manage academic years and terms"),
        Perm("academics.program.view", "View programs, levels and curricula", default_roles=ALL_STAFF),
        Perm("academics.program.configure", "Manage programs, levels and curricula"),
        Perm("academics.subject.view", "View subjects", default_roles=ALL_STAFF),
        Perm("academics.subject.configure", "Manage subjects"),
        Perm("academics.section.view", "View sections (classes / batches)", default_roles=ALL_STAFF),
        Perm("academics.section.create", "Create sections", default_roles=ACADEMIC_ADMINS),
        Perm("academics.section.update", "Edit sections, assign class teachers", default_roles=ACADEMIC_ADMINS),
        Perm("academics.section.delete", "Archive sections", default_roles=ACADEMIC_ADMINS),
        Perm("academics.offering.view", "View subject offerings", default_roles=ALL_STAFF),
        Perm("academics.offering.create", "Add subjects to sections", default_roles=ACADEMIC_ADMINS),
        Perm("academics.offering.delete", "Remove subjects from sections", default_roles=ACADEMIC_ADMINS),
        Perm("academics.teaching.view", "View teaching assignments", default_roles=ALL_STAFF),
        Perm("academics.teaching.assign", "Assign teachers to subject offerings", default_roles=ACADEMIC_ADMINS),
        Perm("academics.room.view", "View rooms", default_roles=ALL_STAFF),
        Perm("academics.room.configure", "Manage rooms", default_roles=ACADEMIC_ADMINS),
        Perm("academics.calendar.view", "View the academic calendar", default_roles=ALL_STAFF),
        Perm("academics.calendar.configure", "Manage holidays and calendar events", default_roles=ACADEMIC_ADMINS),
        Perm("academics.template.configure", "Apply an institute template (K-12, college, coaching)", sensitive=True),
    ),
    settings=(
        Setting(
            "academics.teacher_role_code",
            {"type": "string", "minLength": 1},
            "faculty",
            scopes=("institute",),
            description="Role given automatically to teachers for the sections and subjects they teach",
        ),
        Setting(
            "academics.terminology.section",
            {"type": "string", "enum": ["Section", "Class", "Batch", "Division"]},
            "Section",
            description="What sections are called in this institute",
        ),
        Setting(
            "academics.terminology.level",
            {"type": "string", "enum": ["Grade", "Class", "Year", "Semester", "Level", "Module"]},
            "Grade",
            description="What program levels are called",
        ),
    ),
    nav=(NavItem("academics", "Academics", "/academics", "academics.section.view", "book", group="Academics"),),
)
