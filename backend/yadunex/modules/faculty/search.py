from django.db.models import Q

from .models import FacultyProfile, StaffProfile


def _match(q):
    by_name = Q()
    for term in q.split()[:3]:
        by_name &= Q(membership__profile__first_name__icontains=term) | Q(
            membership__profile__last_name__icontains=term
        )
    return by_name | Q(employee_no__icontains=q)


def _rows(model, authz, code, q, limit, url, extra):
    # Directories are institute-wide reference data: readable by anyone holding the view permission anywhere.
    if not authz.allows_anywhere(code):
        return []
    rows = model.objects.filter(_match(q)).select_related("membership__profile").order_by("employee_no")[:limit]
    out = []
    for r in rows:
        profile = getattr(r.membership, "profile", None)
        out.append(
            {
                "id": str(r.id),
                "title": profile.display_name if profile else r.employee_no,
                "subtitle": " · ".join(x for x in (r.employee_no, extra(r)) if x),
                "url": url,
            }
        )
    return out


def search_faculty(authz, ctx, q, limit):
    return _rows(FacultyProfile, authz, "faculty.profile.view", q, limit, "/people/faculty", lambda r: r.designation)


def search_staff(authz, ctx, q, limit):
    return _rows(StaffProfile, authz, "staff.profile.view", q, limit, "/people/staff", lambda r: r.designation)
