"""Institute / campus / section audience scopes shared by modules that publish to an audience (comms, documents).
Sections are resolved lazily through the app registry, so no module hard-imports academics for this."""

from django.apps import apps

from yadunex.platform_core.rbac.scopes import ScopeTarget


def scope_target(scope_type, scope_id) -> ScopeTarget | None:
    if scope_type == "institute":
        return ScopeTarget()
    if scope_type == "campus":
        return ScopeTarget(campus_id=str(scope_id)) if scope_id else None
    if scope_type == "section" and scope_id and apps.is_installed("yadunex.modules.academics"):
        from yadunex.modules.academics.scoping import section_of

        Section = apps.get_model("academics", "Section")
        s = Section.objects.select_related("program_level__program__org_unit").filter(id=scope_id).first()
        return section_of(s) if s else None
    return None


def scope_label(scope_type, scope_id) -> str:
    if scope_type == "institute":
        return "Whole institute"
    if scope_type == "campus":
        from yadunex.platform_core.tenancy.models import Campus

        return Campus.objects.filter(id=scope_id).values_list("name", flat=True).first() or "Campus"
    Section = apps.get_model("academics", "Section")
    return Section.objects.filter(id=scope_id).values_list("name", flat=True).first() or "Section"
