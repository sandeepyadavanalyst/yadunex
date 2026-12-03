from django.db.models import Q

from yadunex.platform_core.rbac.authorizer import ALL, NONE

from .models import Application


def search_applications(authz, ctx, q, limit):
    from .api import APP_FIELDS

    visible = authz.query_filter("admissions.application.view", APP_FIELDS)
    if visible == NONE:
        return []
    qs = Application.objects.all() if visible == ALL else Application.objects.filter(visible)
    by_name = Q()
    for term in q.split()[:3]:
        by_name &= Q(first_name__icontains=term) | Q(last_name__icontains=term)
    match = by_name | Q(application_no__icontains=q) | Q(email__iexact=q)
    rows = qs.filter(match).select_related("program_level").order_by("-created_at")[:limit]
    return [
        {
            "id": str(a.id),
            "title": f"{a.first_name} {a.last_name}".strip(),
            "subtitle": f"{a.application_no} · {a.program_level.name} · {a.status.replace('_', ' ')}",
            "url": f"/admissions?application={a.id}",
        }
        for a in rows
    ]
