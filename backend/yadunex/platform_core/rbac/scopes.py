"""Scope registry. Platform core knows only `institute` and `campus`; modules register the scope types they
own (org_unit by `department`, program/section/subject_offering by `academics`) so core never imports a module.

A ScopeTarget describes WHERE a record sits in the hierarchy:
    institute ⊃ campus ⊃ (org_unit path) ⊃ program ⊃ section ⊃ subject_offering
A grant at any node covers every target below it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class ScopeTarget:
    campus_id: str | None = None
    org_unit_path: str | None = None  # "/<id>/<id>/" — ancestors included
    program_id: str | None = None
    section_id: str | None = None
    offering_id: str | None = None
    student_id: str | None = None

    @classmethod
    def of_campus(cls, campus_id) -> ScopeTarget:
        return cls(campus_id=str(campus_id) if campus_id else None)


# scope_type -> function(scope_id) -> ScopeTarget | None (None = does not exist in the current tenant)
_resolvers: dict[str, Callable[[object], ScopeTarget | None]] = {}
# Relationship scopes carry no id: `self` (a student's own records) and `linked` (a guardian's wards) are expanded
# per member into concrete grants, e.g. linked -> [("student", <id>), ...]. Registered by the students module.
_relational: dict[str, Callable[[object], list[tuple[str, str]]]] = {}
RELATIONAL = ("self", "linked")


def register_relational_scope(scope_type: str, expander: Callable[[object], list[tuple[str, str]]]) -> None:
    _relational[scope_type] = expander


def expand_relational(scope_type: str, membership_id) -> list[tuple[str, str]]:
    expander = _relational.get(scope_type)
    return expander(membership_id) if expander else []


def register_scope(scope_type: str, resolver: Callable[[object], ScopeTarget | None]) -> None:
    _resolvers[scope_type] = resolver


def supported_scopes() -> tuple[str, ...]:
    return ("institute", "campus", *sorted(_resolvers), *[r for r in RELATIONAL if r in _relational])


def resolve(scope_type: str, scope_id) -> ScopeTarget | None:
    if scope_type == "institute":
        return ScopeTarget()
    if scope_type == "campus":
        from yadunex.platform_core.tenancy.models import Campus

        return ScopeTarget.of_campus(scope_id) if Campus.objects.filter(id=scope_id).exists() else None
    resolver = _resolvers.get(scope_type)
    return resolver(scope_id) if resolver else None


def covers(scope_type: str, scope_id: str | None, target: ScopeTarget) -> bool:
    if scope_type == "institute":
        return True
    if scope_type == "campus":
        return target.campus_id is not None and target.campus_id == scope_id
    if scope_type == "org_unit":
        return target.org_unit_path is not None and f"/{scope_id}/" in target.org_unit_path
    if scope_type == "program":
        return target.program_id == scope_id
    if scope_type == "section":
        return target.section_id == scope_id
    if scope_type == "subject_offering":
        return target.offering_id == scope_id
    if scope_type == "student":
        return target.student_id is not None and target.student_id == scope_id
    return False
