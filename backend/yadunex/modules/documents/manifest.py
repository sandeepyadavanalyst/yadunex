from yadunex.platform_core.common.modules import SOFT, ModuleManifest, NavItem, Perm

STAFF = ("director", "coordinator", "campus_admin", "finance_manager", "exam_controller", "faculty")

MANIFEST = ModuleManifest(
    code="documents",
    name="Document Management",
    tier="core",
    depends_on={"students": SOFT, "academics": SOFT},
    permissions=(
        # Family-safe: opens the library page; what's listed is still decided per document (audience + scope).
        Perm(
            "documents.shared.view",
            "Open the documents shared with you",
            default_roles=(
                "director",
                "coordinator",
                "campus_admin",
                "finance_manager",
                "exam_controller",
                "inventory_manager",
                "faculty",
                "student",
                "guardian",
            ),
        ),
        Perm("documents.document.view", "View staff documents", default_roles=STAFF),
        Perm(
            "documents.document.create",
            "Publish documents",
            default_roles=("director", "coordinator", "campus_admin", "faculty"),
        ),
        Perm("documents.document.delete", "Archive documents", default_roles=("director", "campus_admin")),
    ),
    nav=(NavItem("documents", "Documents", "/documents", "documents.shared.view", "file"),),
)
