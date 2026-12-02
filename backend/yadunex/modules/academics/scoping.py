"""Where academic records sit in the authorization hierarchy (rbac/scopes.py)."""

from yadunex.platform_core.rbac.scopes import ScopeTarget

from .models import Program, Section, SubjectOffering

# ORM lookups per scope type, used by list endpoints (Authorizer.query_filter).
# Sections are covered directly by campus/org_unit/program/section grants. A grant on ONE of a section's
# offerings also makes the section visible (a teacher can open the class they teach in) — see
# visible_sections(); it is deliberately not a lookup here, because negating a multi-valued join
# (~Q(offerings__id=x)) would hide the whole section when a single offering is denied.
SECTION_FIELDS = {
    "campus": "campus_id",
    "org_unit": "program_level__program__org_unit__path",
    "program": "program_level__program_id",
    "section": "id",
}
OFFERING_FIELDS = {
    "campus": "campus_id",
    "org_unit": "section__program_level__program__org_unit__path",
    "program": "section__program_level__program_id",
    "section": "section_id",
    "subject_offering": "id",
}
TEACHING_FIELDS = {k: f"offering__{v}" if v != "id" else "offering_id" for k, v in OFFERING_FIELDS.items()}
PROGRAM_FIELDS = {"org_unit": "org_unit__path", "program": "id"}


def _s(v):
    return str(v) if v else None


def program_of(p: Program) -> ScopeTarget:
    return ScopeTarget(org_unit_path=p.org_unit.path, program_id=str(p.id))


def section_of(s: Section) -> ScopeTarget:
    program = s.program_level.program
    return ScopeTarget(
        campus_id=_s(s.campus_id), org_unit_path=program.org_unit.path, program_id=str(program.id), section_id=str(s.id)
    )


def offering_of(o: SubjectOffering) -> ScopeTarget:
    base = section_of(o.section)
    return ScopeTarget(
        campus_id=base.campus_id,
        org_unit_path=base.org_unit_path,
        program_id=base.program_id,
        section_id=base.section_id,
        offering_id=str(o.id),
    )


def program_target(scope_id):
    p = Program.objects.select_related("org_unit").filter(id=scope_id).first()
    return program_of(p) if p else None


def section_target(scope_id):
    s = Section.objects.select_related("program_level__program__org_unit").filter(id=scope_id).first()
    return section_of(s) if s else None


def offering_target(scope_id):
    o = SubjectOffering.objects.select_related("section__program_level__program__org_unit").filter(id=scope_id).first()
    return offering_of(o) if o else None


def visible_sections(authz, code: str, qs):
    """Sections the member may see: covered directly, or through a visible subject offering. Returns None if the
    member holds no allow grant for `code` anywhere (caller answers 403)."""
    from django.db.models import Q

    from yadunex.platform_core.rbac.authorizer import ALL, NONE

    direct = authz.query_filter(code, SECTION_FIELDS)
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
        q = q | Q(id__in=offerings.values("section_id"))
    return qs.filter(q)


def can_see_section(authz, code: str, section) -> bool:
    """Object-level twin of visible_sections()."""
    if authz.allows(code, target=section_of(section)):
        return True
    return any(
        authz.allows(code, target=offering_of(o))
        for o in section.offerings.select_related("section__program_level__program__org_unit")
    )
