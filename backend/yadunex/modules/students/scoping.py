"""Who may see which student / guardian (see rbac/scopes.py and academics/scoping.py).

A student is visible when a grant covers it directly (institute, home campus, the org unit / program / section of
its current enrollment, or the student itself — `self` for students, `linked` for guardians), OR when a grant covers
one of the subject offerings of its current section (a subject teacher sees the class they teach).
"""

from django.db.models import Q

from yadunex.modules.academics.models import SubjectOffering
from yadunex.modules.academics.scoping import OFFERING_FIELDS, offering_of
from yadunex.platform_core.rbac.authorizer import ALL, NONE
from yadunex.platform_core.rbac.scopes import ScopeTarget

from .models import Guardian, GuardianLink, Student

STUDENT_FIELDS = {
    "campus": "home_campus_id",
    "org_unit": "current_enrollment__section__program_level__program__org_unit__path",
    "program": "current_enrollment__section__program_level__program_id",
    "section": "current_enrollment__section_id",
    "student": "id",
}


def _s(v):
    return str(v) if v else None


def student_target(student: Student) -> ScopeTarget:
    e = student.current_enrollment
    if e is None:
        return ScopeTarget(campus_id=_s(student.home_campus_id), student_id=str(student.id))
    program = e.section.program_level.program
    return ScopeTarget(
        campus_id=_s(student.home_campus_id),
        org_unit_path=program.org_unit.path,
        program_id=str(program.id),
        section_id=str(e.section_id),
        student_id=str(student.id),
    )


def student_scope_target(scope_id):
    s = (
        Student.objects.select_related("current_enrollment__section__program_level__program__org_unit")
        .filter(id=scope_id)
        .first()
    )
    return student_target(s) if s else None


def expand_self(membership_id) -> list[tuple[str, str]]:
    return [
        ("student", str(i)) for i in Student.objects.filter(membership_id=membership_id).values_list("id", flat=True)
    ]


def expand_linked(membership_id) -> list[tuple[str, str]]:
    return [
        ("student", str(i))
        for i in GuardianLink.objects.filter(guardian__membership_id=membership_id).values_list("student_id", flat=True)
    ]


def visible_students(authz, code: str, qs):
    """None → no allow grant anywhere (403). Otherwise the visible queryset."""
    direct = authz.query_filter(code, STUDENT_FIELDS)
    via_offering = authz.query_filter(code, OFFERING_FIELDS)
    if direct == ALL:
        return qs
    if direct == NONE and via_offering == NONE:
        return None if not authz.has_any_allow(code) else qs.none()
    q = Q(pk__in=[]) if direct == NONE else direct
    if via_offering != NONE:
        offerings = (
            SubjectOffering.objects.all() if via_offering == ALL else SubjectOffering.objects.filter(via_offering)
        )
        q = q | Q(current_enrollment__section_id__in=offerings.values("section_id"))
    return qs.filter(q)


def can_see_student(authz, code: str, student: Student) -> bool:
    if authz.allows(code, target=student_target(student)):
        return True
    e = student.current_enrollment
    if e is None:
        return False
    return any(
        authz.allows(code, target=offering_of(o))
        for o in SubjectOffering.objects.select_related("section__program_level__program__org_unit").filter(
            section_id=e.section_id
        )
    )


def visible_guardians(authz, code: str, membership_id, qs):
    """Guardians of visible students, plus the member's own guardian record."""
    students = visible_students(authz, code, Student.objects.all())
    own = Q(membership_id=membership_id) if membership_id else Q(pk__in=[])
    if students is None:
        return qs.filter(own) if membership_id else None
    return qs.filter(own | Q(id__in=GuardianLink.objects.filter(student__in=students).values("guardian_id")))


def can_see_guardian(authz, code: str, membership_id, guardian: Guardian) -> bool:
    if membership_id and guardian.membership_id == membership_id:
        return True
    return any(
        can_see_student(authz, code, link.student)
        for link in guardian.links.select_related(
            "student__current_enrollment__section__program_level__program__org_unit"
        )
    )


def my_students(membership_id):
    """Students the member acts for: themselves (a student login) and the children they're linked to as guardian."""
    if not membership_id:
        return Student.objects.none()
    return (
        Student.objects.filter(
            Q(membership_id=membership_id) | Q(guardian_links__guardian__membership_id=membership_id)
        )
        .exclude(status__in=Student.INACTIVE)
        .distinct()
    )
