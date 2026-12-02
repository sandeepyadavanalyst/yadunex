"""Where academic records sit in the authorization hierarchy (rbac/scopes.py)."""

from yadunex.platform_core.rbac.scopes import ScopeTarget

from .models import Program, Section, SubjectOffering

# ORM lookups per scope type, used by list endpoints (Authorizer.query_filter).
SECTION_FIELDS = {
    "campus": "campus_id",
    "org_unit": "program_level__program__org_unit__path",
    "program": "program_level__program_id",
    "section": "id",
    "subject_offering": "offerings__id",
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
