from django.db.models import Q

from . import scoping
from .models import Student


def search_students(authz, ctx, q, limit):
    visible = scoping.visible_students(authz, "students.student.view", Student.objects.all())
    if visible is None:
        return []
    by_name = Q()
    for term in q.split()[:3]:  # every term must match a name part ("kabir rao")
        by_name &= Q(person_profile__first_name__icontains=term) | Q(person_profile__last_name__icontains=term)
    match = by_name | Q(admission_no__icontains=q) | Q(person_profile__email__iexact=q)
    rows = (
        visible.filter(match)
        .select_related("person_profile", "current_enrollment__section", "current_enrollment__academic_year")
        .order_by("person_profile__first_name", "person_profile__last_name")[:limit]
    )
    out = []
    for s in rows:
        e = s.current_enrollment
        out.append(
            {
                "id": str(s.id),
                "title": s.person_profile.display_name,
                "subtitle": " · ".join(
                    x for x in (s.admission_no, e.section.name if e else "", e.academic_year.label if e else "") if x
                ),
                "url": f"/students/{s.id}",
            }
        )
    return out
