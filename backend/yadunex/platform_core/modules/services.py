"""Tenant module enablement (docs/04 §4). Disabling never deletes data."""

from django.db import transaction

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.errors import (
    DependencyConflict,
    ModuleDisabled,
    ModuleNotEntitled,
    NotFoundError,
    StateTransitionInvalid,
)
from yadunex.platform_core.common.modules import ModuleManifest, registry

from .models import PlatformModule, TenantModule


def is_entitled(module_code: str) -> bool:
    """Subscription entitlement (ADR-006). Core platform modules are always available."""
    from yadunex.platform_core.billing import entitlements

    manifest = _manifest(module_code)
    return (not manifest.toggleable) or entitlements.module_entitled(module_code)


def sync_catalog(using: str = "default") -> None:
    for m in registry.all():
        PlatformModule.objects.using(using).update_or_create(
            code=m.code,
            defaults={
                "name": m.name,
                "tier": m.tier,
                "toggleable": m.toggleable,
                "implemented": m.implemented,
                "depends_on": m.depends_on,
                "version": m.version,
            },
        )


def _manifest(code: str) -> ModuleManifest:
    try:
        return registry.get(code)
    except KeyError:
        raise NotFoundError("Unknown module") from None


def enabled_codes() -> set[str]:
    """Enabled AND entitled. A module that drops out of the subscription stops being usable but keeps
    its data and its 'enabled' record, so re-entitlement restores it instantly (docs/04 §4)."""
    toggled = set(TenantModule.objects.filter(status=TenantModule.Status.ENABLED).values_list("module_code", flat=True))
    return {c for c in toggled if is_entitled(c)} | {m.code for m in registry.all() if not m.toggleable}


def is_enabled(code: str) -> bool:
    manifest = _manifest(code)
    if not manifest.toggleable:
        return True
    return (
        is_entitled(code) and TenantModule.objects.filter(module_code=code, status=TenantModule.Status.ENABLED).exists()
    )


def ensure_enabled(code: str) -> None:
    if not is_entitled(code):
        raise ModuleNotEntitled()
    if not is_enabled(code):
        raise ModuleDisabled()


def _set_status(code: str, status: str) -> None:
    ctx = require_current()
    TenantModule.objects.update_or_create(module_code=code, defaults={"status": status, "changed_by_id": ctx.user_id})


@transaction.atomic
def enable(code: str, *, with_dependencies: bool = False) -> list[str]:
    manifest = _manifest(code)
    if not manifest.toggleable:
        raise StateTransitionInvalid("Core modules are always enabled")
    if not is_entitled(code):
        raise ModuleNotEntitled()
    enabled = enabled_codes()
    order: list[str] = []

    def plan(c, path=()):
        for dep in _manifest(c).hard_dependencies():
            if dep not in enabled and dep not in order:
                plan(dep, (*path, c))
        if c not in enabled and c not in order:
            order.append(c)

    plan(code)
    missing = [c for c in order if c != code]
    if missing and not with_dependencies:
        raise DependencyConflict(
            f"Enable required modules first: {', '.join(missing)}", meta={"missing_dependencies": missing}
        )
    if not order:
        # Already enabled: still make sure template roles carry the module's defaults (idempotent). Covers
        # modules enabled before their permissions existed (e.g. catalog placeholders enabled in Phase 2).
        from yadunex.platform_core.rbac.services import grant_module_defaults

        grant_module_defaults(code)
    for c in order:
        if not is_entitled(c):
            raise ModuleNotEntitled(f"Module '{c}' is not in your subscription")
        _set_status(c, TenantModule.Status.ENABLED)
        from yadunex.platform_core.rbac.services import grant_module_defaults

        grant_module_defaults(c)
        audit.record("module.enable", "modules.tenant_module", c)
    return order


@transaction.atomic
def disable(code: str) -> None:
    manifest = _manifest(code)
    if not manifest.toggleable:
        raise StateTransitionInvalid("Core modules cannot be disabled")
    enabled = enabled_codes()
    dependents = sorted(m.code for m in registry.all() if m.code in enabled and code in m.hard_dependencies())
    if dependents:
        raise DependencyConflict(
            f"Disable dependent modules first: {', '.join(dependents)}", meta={"dependents": dependents}
        )
    if code not in enabled:
        return
    _set_status(code, TenantModule.Status.DISABLED)
    audit.record("module.disable", "modules.tenant_module", code)


def tenant_catalog() -> list[dict]:
    enabled = enabled_codes()
    return [
        {
            "code": m.code,
            "name": m.name,
            "tier": m.tier,
            "toggleable": m.toggleable,
            "implemented": m.implemented,
            "depends_on": m.hard_dependencies(),
            "enabled": m.code in enabled,
            "entitled": is_entitled(m.code),
            "required_feature": f"module:{m.code}" if m.toggleable else None,
        }
        for m in registry.all()
    ]


def sync_module_defaults_all_tenants() -> int:
    """Grant every enabled module's default permissions to template roles in every tenant (idempotent).
    Run after deploying a release that adds permissions to existing modules (`manage.py sync_catalog`)."""
    from yadunex.platform_core.common.context import tenant_context
    from yadunex.platform_core.rbac.services import grant_module_defaults
    from yadunex.platform_core.tenancy.models import Institute

    added = 0
    for tenant_id in Institute.objects.values_list("id", flat=True):
        with tenant_context(tenant_id):
            for code in TenantModule.objects.filter(status=TenantModule.Status.ENABLED).values_list(
                "module_code", flat=True
            ):
                if code in {m.code for m in registry.all() if m.implemented}:
                    added += grant_module_defaults(code)
    return added
