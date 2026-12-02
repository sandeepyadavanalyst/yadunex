from django.db import transaction

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import DependencyConflict, NotFoundError, ValidationFailed
from yadunex.platform_core.rbac.scopes import ScopeTarget

from .models import OrgUnit


def org_unit_target(scope_id) -> ScopeTarget | None:
    unit = OrgUnit.objects.filter(id=scope_id).first()
    if unit is None:
        return None
    return ScopeTarget(campus_id=str(unit.campus_id) if unit.campus_id else None, org_unit_path=unit.path)


def target_of(unit: OrgUnit) -> ScopeTarget:
    return ScopeTarget(campus_id=str(unit.campus_id) if unit.campus_id else None, org_unit_path=unit.path)


def _parent(parent_id) -> OrgUnit | None:
    if parent_id is None:
        return None
    parent = OrgUnit.objects.filter(id=parent_id).first()
    if parent is None:
        raise ValidationFailed(errors=[{"field": "parent_id", "code": "not_found", "message": "Parent not found"}])
    if parent.status != "active":
        raise ValidationFailed(errors=[{"field": "parent_id", "code": "archived", "message": "Parent is archived"}])
    return parent


def _head(membership_id):
    from yadunex.platform_core.tenancy.models import Membership

    if membership_id is None:
        return None
    m = Membership.objects.filter(id=membership_id, status="active").first()  # tenant-scoped lookup
    if m is None:
        raise ValidationFailed(
            errors=[{"field": "head_membership_id", "code": "not_found", "message": "No active member with this id"}]
        )
    return m.id


def _check_campus(campus_id, parent: OrgUnit | None) -> None:
    from yadunex.platform_core.tenancy.models import Campus

    if campus_id is not None and not Campus.objects.filter(id=campus_id).exists():
        raise ValidationFailed(errors=[{"field": "campus_id", "code": "not_found", "message": "Campus not found"}])
    if parent is not None and parent.campus_id is not None and parent.campus_id != campus_id:
        raise ValidationFailed(
            errors=[
                {"field": "campus_id", "code": "mismatch", "message": "A unit must be on the same campus as its parent"}
            ]
        )


@transaction.atomic
def create_unit(*, code: str, name: str, unit_type: str, parent_id=None, campus_id=None, head_membership_id=None):
    parent = _parent(parent_id)
    _check_campus(campus_id, parent)
    if OrgUnit.objects.filter(code=code).exists():
        raise ValidationFailed(errors=[{"field": "code", "code": "unique", "message": "Code already in use"}])
    unit = OrgUnit(
        code=code,
        name=name,
        unit_type=unit_type,
        parent=parent,
        campus_id=campus_id,
        head_membership_id=_head(head_membership_id),
        path="",
    )
    unit.path = f"{parent.path if parent else '/'}{unit.id}/"
    unit.save()
    audit.record(
        "department.create",
        "department.org_unit",
        unit.id,
        campus_id=campus_id,
        changes={"code": code, "name": name, "parent": str(parent_id) if parent_id else None},
    )
    return unit


@transaction.atomic
def update_unit(unit: OrgUnit, *, name=None, unit_type=None, head_membership_id="__keep__", parent_id="__keep__"):
    before = {"name": unit.name, "unit_type": unit.unit_type, "parent": str(unit.parent_id or "")}
    if name is not None:
        unit.name = name
    if unit_type is not None:
        unit.unit_type = unit_type
    if head_membership_id != "__keep__":  # explicit None clears the head
        unit.head_membership_id = _head(head_membership_id)
    if parent_id != "__keep__":
        new_parent = _parent(parent_id)
        if new_parent is not None and f"/{unit.id}/" in new_parent.path:
            raise ValidationFailed(
                errors=[
                    {
                        "field": "parent_id",
                        "code": "cycle",
                        "message": "A unit cannot be moved under its own descendant",
                    }
                ]
            )
        _check_campus(unit.campus_id, new_parent)
        old_path = unit.path
        unit.parent = new_parent
        unit.path = f"{new_parent.path if new_parent else '/'}{unit.id}/"
        for d in OrgUnit.objects.filter(path__startswith=old_path).exclude(id=unit.id):
            d.path = unit.path + d.path[len(old_path) :]
            d.save(update_fields=["path", "updated_at"])
        from yadunex.platform_core.rbac.services import bump_rbac_version

        bump_rbac_version()  # org-unit scopes now cover a different subtree
    unit.save()
    audit.record(
        "department.update",
        "department.org_unit",
        unit.id,
        campus_id=unit.campus_id,
        changes=audit.diff(
            before, {"name": unit.name, "unit_type": unit.unit_type, "parent": str(unit.parent_id or "")}
        ),
    )
    return unit


@transaction.atomic
def archive_unit(unit: OrgUnit, *, reason: str) -> OrgUnit:
    if unit.children.filter(status="active").exists():
        raise DependencyConflict("Archive or move the sub-units first")
    from django.apps import apps

    if apps.is_installed("yadunex.modules.academics"):
        Program = apps.get_model("academics", "Program")
        if Program.objects.filter(org_unit=unit, status="active").exists():
            raise DependencyConflict("Programs still belong to this unit")
    unit.status = "archived"
    unit.save(update_fields=["status", "updated_at"])
    audit.record(
        "department.archive", "department.org_unit", unit.id, campus_id=unit.campus_id, context={"reason": reason}
    )
    return unit


def get_unit(unit_id) -> OrgUnit:
    unit = OrgUnit.objects.filter(id=unit_id).first()
    if unit is None:
        raise NotFoundError()
    return unit
