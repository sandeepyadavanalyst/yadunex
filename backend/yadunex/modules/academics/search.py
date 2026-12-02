from .models import Section
from .scoping import visible_sections


def search_sections(authz, ctx, q, limit):
    visible = visible_sections(authz, "academics.section.view", Section.objects.all())
    if visible is None:
        return []
    rows = (
        visible.filter(name__icontains=q)
        .select_related("academic_year", "program_level")
        .order_by("-academic_year__start_date", "name")[:limit]
    )
    return [
        {
            "id": str(s.id),
            "title": s.name,
            "subtitle": f"{s.program_level.name} · {s.academic_year.label}",
            "url": f"/academics/sections/{s.id}",
        }
        for s in rows
    ]
