from django.db import migrations
from django.utils import timezone


def seed(apps, schema_editor):
    from yadunex.platform_core.billing.seed import ADDONS, PLANS
    from yadunex.platform_core.common.ids import uuid7

    db = schema_editor.connection.alias
    Plan = apps.get_model("billing", "Plan")
    PlanVersion = apps.get_model("billing", "PlanVersion")
    PlanEntitlement = apps.get_model("billing", "PlanEntitlement")
    PlanPrice = apps.get_model("billing", "PlanPrice")
    Addon = apps.get_model("billing", "Addon")
    now = timezone.now()
    for p in PLANS:
        if Plan.objects.using(db).filter(code=p["code"]).exists():
            continue
        plan = Plan.objects.using(db).create(
            id=uuid7(), code=p["code"], name=p["name"], visibility=p["visibility"], sort_order=p["sort"]
        )
        version = PlanVersion.objects.using(db).create(
            id=uuid7(), plan=plan, version_no=1, status="published", trial_days=p["trial_days"], published_at=now
        )
        PlanEntitlement.objects.using(db).bulk_create(
            [PlanEntitlement(plan_version=version, feature_code=k, value=v) for k, v in p["entitlements"].items()]
        )
        PlanPrice.objects.using(db).bulk_create(
            [
                PlanPrice(plan_version=version, currency=c, billing_period=period, unit_amount=amount)
                for c, period, amount in p["prices"]
            ]
        )
    for a in ADDONS:
        Addon.objects.using(db).get_or_create(
            code=a["code"],
            defaults={"id": uuid7(), "name": a["name"], "entitlements": a["entitlements"], "prices": a["prices"]},
        )


class Migration(migrations.Migration):
    dependencies = [("billing", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
