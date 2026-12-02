import re

from django.db import IntegrityError, transaction
from django.utils import timezone

from yadunex.platform_core.common.errors import ValidationFailed

from .models import NumberSequence

TOKEN = re.compile(r"\{(INST|CAMPUS|YYYY|YY|AY|SEQ(?::([1-9]))?)\}")


@transaction.atomic
def next_number(code: str, *, campus=None, academic_year_label: str = "", now=None) -> str:
    """Allocate the next number for `code` (e.g. "admission_no") using the institute's configured pattern."""
    from yadunex.platform_core.common.context import require_current
    from yadunex.platform_core.configuration import services as config
    from yadunex.platform_core.tenancy.models import Institute

    cfg = config.get(f"numbering.{code}")
    now = now or timezone.now()
    per_campus = cfg.get("per_campus", False)
    if per_campus and campus is None:
        raise ValidationFailed(f"A campus is required to number {code}")
    period = str(now.year) if cfg.get("reset", "never") == "yearly" else "-"
    campus_id = campus.id if (per_campus and campus is not None) else None
    try:
        with transaction.atomic():
            NumberSequence.objects.get_or_create(campus_id=campus_id, code=code, period_key=period)
    except IntegrityError:  # created concurrently: fine, lock it below
        pass
    seq = NumberSequence.objects.select_for_update().get(campus_id=campus_id, code=code, period_key=period)
    value = seq.next_value
    seq.next_value = value + 1
    seq.save(update_fields=["next_value", "updated_at"])

    inst = Institute.objects.get(id=require_current().tenant_id)

    def render(m: re.Match) -> str:
        tok = m.group(1)
        if tok == "INST":
            return inst.slug.upper()
        if tok == "CAMPUS":
            return campus.code if campus is not None else ""
        if tok == "YYYY":
            return str(now.year)
        if tok == "YY":
            return str(now.year)[-2:]
        if tok == "AY":
            return academic_year_label
        width = int(m.group(2) or 1)
        return str(value).zfill(width)

    return TOKEN.sub(render, cfg["pattern"])
