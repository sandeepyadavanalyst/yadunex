from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.errors import (
    DependencyConflict,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailed,
)
from yadunex.platform_core.common.modules import registry

from .authorizer import Authorizer, pattern_matches
from .models import Permission, Role, RoleAssignment, RolePermission, RoleTemplate, UserPermissionOverride
from .templates import TEMPLATES, template_permissions

ADMIN_ROLE = "institute_admin"


# --- catalog ----------------------------------------------------------------------------------
def sync_catalog(using: str = "default") -> None:
    """Upsert the permission catalog and role templates from module manifests (idempotent)."""
    codes = set()
    for perm in registry.permissions():
        codes.add(perm.code)
        Permission.objects.using(using).update_or_create(
            code=perm.code,
            defaults={
                "module_code": perm.code.split(".")[0],
                "realm": "tenant",
                "description": perm.description,
                "sensitive": perm.sensitive,
                "system_critical": perm.system_critical,
                "active": True,
            },
        )
    Permission.objects.using(using).exclude(code__in=codes).update(active=False)
    for t in TEMPLATES:
        RoleTemplate.objects.using(using).update_or_create(
            code=t["code"],
            defaults={
                "name": t["name"],
                "description": t.get("description", ""),
                "default_scope_type": t["scope"],
                "permissions": template_permissions(t),
                "is_locked": t.get("locked", False),
                "is_default": True,
            },
        )


def bump_rbac_version() -> None:
    from yadunex.platform_core.tenancy.models import Institute

    Institute.objects.filter(id=require_current().tenant_id).update(rbac_version=F("rbac_version") + 1)


def validate_permission_codes(codes: list[str]) -> None:
    catalog = list(registry.permissions())
    bad = [c for c in codes if not any(pattern_matches(c, p.code) for p in catalog)]
    if bad:
        raise ValidationFailed(
            "Unknown permission codes",
            errors=[{"field": "permissions", "code": "unknown_permission", "message": c} for c in bad],
        )


# --- tenant provisioning ------------------------------------------------------------------------
def provision_tenant_roles() -> dict[str, Role]:
    roles = {}
    for tpl in RoleTemplate.objects.filter(is_default=True):
        role, created = Role.objects.get_or_create(
            code=tpl.code,
            defaults={
                "template": tpl,
                "name": tpl.name,
                "description": tpl.description,
                "default_scope_type": tpl.default_scope_type,
                "is_locked": tpl.is_locked,
            },
        )
        if created:
            RolePermission.objects.bulk_create(
                [
                    RolePermission(tenant_id=role.tenant_id, role=role, permission_code=p["code"], effect=p["effect"])
                    for p in tpl.permissions
                ]
            )
        roles[tpl.code] = role
    return roles


def grant_module_defaults(module_code: str) -> int:
    """Module tenant-initialization (FR-MOD-002): give template-derived roles the module's default permissions.
    Roles were cloned at onboarding, possibly before the module existed; explicit grants (incl. denies) win."""
    manifest = registry.get(module_code)
    added = 0
    for perm in manifest.permissions:
        for role in Role.objects.filter(code__in=perm.default_roles, template__isnull=False, is_locked=False):
            if not RolePermission.objects.filter(role=role, permission_code=perm.code).exists():
                RolePermission.objects.create(role=role, tenant_id=role.tenant_id, permission_code=perm.code)
                added += 1
    if added:
        bump_rbac_version()
    return added


# --- roles ------------------------------------------------------------------------------------
@transaction.atomic
def create_role(*, code: str, name: str, description: str = "", permissions: list[dict]) -> Role:
    validate_permission_codes([p["code"] for p in permissions])
    if Role.objects.filter(code=code).exists():
        raise ValidationFailed(errors=[{"field": "code", "code": "unique", "message": "Role code already exists"}])
    role = Role.objects.create(code=code, name=name, description=description)
    _replace_grants(role, permissions)
    audit.record("role.create", "rbac.role", role.id, changes={"permissions": permissions, "name": name})
    bump_rbac_version()
    return role


@transaction.atomic
def update_role(role: Role, *, name=None, description=None, permissions=None) -> Role:
    if role.is_locked:
        raise PermissionDeniedError("This role is locked. Clone it to customize.")
    before = {"name": role.name, "permissions": _grants_of(role)}
    if name is not None:
        role.name = name
    if description is not None:
        role.description = description
    if permissions is not None:
        validate_permission_codes([p["code"] for p in permissions])
        _replace_grants(role, permissions)
    role.version += 1
    role.save()
    audit.record(
        "role.update",
        "rbac.role",
        role.id,
        changes=audit.diff(before, {"name": role.name, "permissions": _grants_of(role)}),
    )
    bump_rbac_version()
    return role


def _grants_of(role: Role) -> list[dict]:
    return [
        {"code": c, "effect": e}
        for c, e in role.grants.order_by("permission_code").values_list("permission_code", "effect")
    ]


def _replace_grants(role: Role, permissions: list[dict]) -> None:
    role.grants.all().delete()
    RolePermission.objects.bulk_create(
        [
            RolePermission(
                role=role, tenant_id=role.tenant_id, permission_code=p["code"], effect=p.get("effect", "allow")
            )
            for p in permissions
        ]
    )


# --- assignments ------------------------------------------------------------------------------
def _validate_scope(scope_type: str, scope_id):
    """Returns the ScopeTarget of the scope node (tenant-scoped lookup: other tenants' ids are "not found")."""
    from .scopes import resolve, supported_scopes

    if scope_type not in supported_scopes():
        raise ValidationFailed(
            errors=[
                {
                    "field": "scope_type",
                    "code": "unsupported",
                    "message": f"Supported scopes: {', '.join(supported_scopes())}",
                }
            ]
        )
    if scope_type in ("institute", "self", "linked"):
        if scope_id is not None:
            raise ValidationFailed(errors=[{"field": "scope_id", "code": "invalid", "message": "Must be empty"}])
        return resolve("institute", None)
    target = resolve(scope_type, scope_id) if scope_id is not None else None
    if target is None:
        raise ValidationFailed(errors=[{"field": "scope_id", "code": "not_found", "message": "Scope not found"}])
    return target


def ensure_can_grant(actor: Authorizer | None, role: Role, target) -> None:
    """Privilege-escalation guard: you cannot hand out permissions you do not hold yourself, at that scope."""
    if actor is None:  # trusted platform/system path
        return
    if not actor.allows("iam.assignment.assign", target=target):
        raise PermissionDeniedError()
    for code, effect in role.grants.values_list("permission_code", "effect"):
        if effect != "allow":
            continue
        if "*" in code:
            if not actor.allows("iam.role.configure", None):
                raise PermissionDeniedError("Only institute-level role administrators can grant wildcard roles")
        elif not actor.allows(code, target=target):
            raise PermissionDeniedError(f"You cannot grant '{code}' because you do not hold it")


@transaction.atomic
def assign_role(
    *, membership, role: Role, scope_type: str, scope_id=None, actor: Authorizer | None, source: str = "manual"
) -> RoleAssignment:
    target = _validate_scope(scope_type, scope_id)
    ensure_can_grant(actor, role, target)
    existing = RoleAssignment.objects.filter(
        membership=membership, role=role, scope_type=scope_type, scope_id=scope_id, valid_to__isnull=True
    ).first()
    if existing:
        return existing
    ctx = require_current()
    assignment = RoleAssignment.objects.create(
        membership=membership,
        role=role,
        scope_type=scope_type,
        scope_id=scope_id,
        source=source,
        assigned_by_id=ctx.user_id,
    )
    audit.record(
        "role.assign",
        "rbac.role_assignment",
        assignment.id,
        changes={
            "membership": str(membership.id),
            "role": role.code,
            "scope_type": scope_type,
            "scope_id": str(scope_id) if scope_id else None,
        },
        campus_id=scope_id if scope_type == "campus" else None,
    )
    bump_rbac_version()
    return assignment


@transaction.atomic
def end_assignment(assignment: RoleAssignment, *, actor: Authorizer | None) -> RoleAssignment:
    from .scopes import resolve

    target = resolve(assignment.scope_type, assignment.scope_id)
    campus_id = target.campus_id if target else None
    if actor is not None and (target is None or not actor.allows("iam.assignment.assign", target=target)):
        raise PermissionDeniedError()
    if assignment.valid_to is not None:
        return assignment
    if assignment.role.code == ADMIN_ROLE and assignment.scope_type == "institute":
        remaining = (
            RoleAssignment.objects.filter(
                Q(valid_to__isnull=True),
                role__code=ADMIN_ROLE,
                scope_type="institute",
                membership__status="active",
            )
            .exclude(id=assignment.id)
            .count()
        )
        if remaining == 0:
            raise DependencyConflict("Cannot remove the last Institute Admin")
    assignment.valid_to = timezone.now()
    assignment.save(update_fields=["valid_to", "updated_at"])
    audit.record("role.unassign", "rbac.role_assignment", assignment.id, campus_id=campus_id)
    bump_rbac_version()
    return assignment


@transaction.atomic
def create_override(
    *,
    membership,
    permission_code: str,
    effect: str,
    scope_type: str,
    scope_id,
    reason: str,
    expires_at=None,
    actor: Authorizer,
) -> UserPermissionOverride:
    validate_permission_codes([permission_code])
    target = _validate_scope(scope_type, scope_id)
    campus_id = target.campus_id
    if not actor.allows("iam.override.configure", target=target):
        raise PermissionDeniedError()
    if effect == "allow" and not actor.allows(permission_code, target=target):
        raise PermissionDeniedError("You cannot grant a permission you do not hold")
    if effect == "deny" and membership.assignments.filter(role__code=ADMIN_ROLE, valid_to__isnull=True).exists():
        perm = Permission.objects.filter(code=permission_code).first()
        if perm is None or perm.system_critical or "*" in permission_code:
            raise PermissionDeniedError("System-critical permissions cannot be denied to an Institute Admin")
    override = UserPermissionOverride.objects.create(
        membership=membership,
        permission_code=permission_code,
        effect=effect,
        scope_type=scope_type,
        scope_id=scope_id,
        reason=reason,
        expires_at=expires_at,
        created_by_id=require_current().user_id,
    )
    audit.record(
        "permission.override",
        "rbac.override",
        override.id,
        campus_id=campus_id,
        changes={"membership": str(membership.id), "permission": permission_code, "effect": effect},
        context={"reason": reason},
    )
    bump_rbac_version()
    return override


def get_role(role_id) -> Role:
    role = Role.objects.filter(id=role_id).first()
    if role is None:
        raise NotFoundError()
    return role
