"""Configuration engine (FR-CFG-001..003): typed definitions in manifests, versioned values per tenant,
resolution campus override → institute value → definition default, with institute-level locking."""

import jsonschema
from django.db import transaction
from django.db.models import F, Max

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.errors import NotFoundError, StateTransitionInvalid, ValidationFailed
from yadunex.platform_core.common.modules import Setting, registry

from .models import ConfigValue

LOCKED = ConfigValue.OverrideMode.LOCKED
OVERRIDE_ALLOWED = ConfigValue.OverrideMode.OVERRIDE_ALLOWED


def definition(key: str) -> Setting:
    try:
        return registry.settings()[key]
    except KeyError:
        raise NotFoundError("Unknown setting") from None


def _current(key: str, campus_id):
    return ConfigValue.objects.filter(key=key, campus_id=campus_id, is_current=True).first()


def resolve(key: str, campus_id=None) -> dict:
    d = definition(key)
    inst = _current(key, None)
    if campus_id is not None and "campus" in d.scopes:
        camp = _current(key, campus_id)
        if camp is not None and (inst is None or inst.override_mode == OVERRIDE_ALLOWED):
            return {
                "key": key,
                "value": camp.value,
                "source": "campus",
                "version": camp.version,
                "override_mode": inst.override_mode if inst else OVERRIDE_ALLOWED,
            }
    if inst is not None:
        return {
            "key": key,
            "value": inst.value,
            "source": "institute",
            "version": inst.version,
            "override_mode": inst.override_mode,
        }
    return {"key": key, "value": d.default, "source": "default", "version": 0, "override_mode": OVERRIDE_ALLOWED}


def get(key: str, campus_id=None):
    """The call modules use: `config.get("attendance.min_percentage", campus_id=...)`."""
    return resolve(key, campus_id)["value"]


@transaction.atomic
def set_value(key: str, value, *, campus_id=None, override_mode: str | None = None, reason: str) -> ConfigValue:
    from yadunex.platform_core.tenancy.models import Campus

    d = definition(key)
    scope = "campus" if campus_id else "institute"
    if scope not in d.scopes:
        raise ValidationFailed(f"'{key}' cannot be set at {scope} level")
    if not (reason or "").strip():
        raise ValidationFailed(errors=[{"field": "reason", "code": "required", "message": "A reason is required"}])
    try:
        jsonschema.validate(value, d.schema)
    except jsonschema.ValidationError as exc:
        raise ValidationFailed(errors=[{"field": "value", "code": "schema", "message": exc.message}]) from None
    if campus_id is not None:
        if not Campus.objects.filter(id=campus_id).exists():
            raise NotFoundError("Campus not found")
        inst = _current(key, None)
        if inst is not None and inst.override_mode == LOCKED:
            raise StateTransitionInvalid("This setting is locked at institute level")
        override_mode = OVERRIDE_ALLOWED
    elif override_mode is None:
        prev_inst = _current(key, None)
        override_mode = prev_inst.override_mode if prev_inst else OVERRIDE_ALLOWED
    if override_mode not in (LOCKED, OVERRIDE_ALLOWED):
        raise ValidationFailed(errors=[{"field": "override_mode", "code": "invalid", "message": "Invalid mode"}])

    before = resolve(key, campus_id)
    ConfigValue.objects.select_for_update().filter(key=key, campus_id=campus_id, is_current=True).update(
        is_current=False
    )
    last = ConfigValue.objects.filter(key=key, campus_id=campus_id).aggregate(v=Max("version"))["v"] or 0
    ctx = require_current()
    row = ConfigValue.objects.create(
        key=key,
        campus_id=campus_id,
        value=value,
        override_mode=override_mode,
        version=last + 1,
        is_current=True,
        change_reason=reason,
        changed_by_id=ctx.user_id,
    )
    from yadunex.platform_core.tenancy.models import Institute

    Institute.objects.filter(id=ctx.tenant_id).update(config_version=F("config_version") + 1)
    audit.record(
        "config.set",
        "config.value",
        key,
        campus_id=campus_id,
        changes={"value": [before["value"], value], "override_mode": [before["override_mode"], override_mode]},
        context={"reason": reason, "scope": scope},
    )
    return row


def effective_settings(campus_id=None) -> list[dict]:
    out = []
    for key, d in sorted(registry.settings().items()):
        r = resolve(key, campus_id)
        out.append(
            {**r, "description": d.description, "schema": d.schema, "scopes": list(d.scopes), "default": d.default}
        )
    return out


def history(key: str, campus_id=None) -> list[ConfigValue]:
    definition(key)
    return list(ConfigValue.objects.filter(key=key, campus_id=campus_id).order_by("-version"))
