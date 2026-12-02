"""Platform realm billing API: plan catalog (versioned), subscriptions, entitlement overrides, usage,
invoices, payments, plan-change requests and revenue metrics."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.billing import entitlements
from yadunex.platform_core.billing import services as billing
from yadunex.platform_core.billing.features import all_features
from yadunex.platform_core.billing.models import (
    Addon,
    EntitlementOverride,
    Invoice,
    Plan,
    PlanChangeRequest,
    PlanVersion,
)
from yadunex.platform_core.billing.presenters import invoice_payload, plan_version_payload, subscription_payload
from yadunex.platform_core.common.api import PlatformAPIView
from yadunex.platform_core.common.errors import NotFoundError
from yadunex.platform_core.tenancy.models import Institute


def _institute(pk) -> Institute:
    inst = Institute.objects.filter(id=pk).first()
    if inst is None:
        raise NotFoundError()
    return inst


# --- catalog -------------------------------------------------------------------------------------
class FeatureCatalogView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view"}

    def get(self, request):
        return Response(
            {
                "data": [
                    {"code": f.code, "kind": f.kind, "name": f.name, "unit": f.unit} for f in all_features().values()
                ],
                "addons": [
                    {"code": a.code, "name": a.name, "entitlements": a.entitlements, "prices": a.prices}
                    for a in Addon.objects.filter(active=True)
                ],
            }
        )


class PlanListView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view", "post": "platform.plan.manage"}

    def get(self, request):
        plans = Plan.objects.prefetch_related("versions__entitlements", "versions__prices").order_by("sort_order")
        return Response(
            {
                "data": [
                    {
                        "code": p.code,
                        "name": p.name,
                        "visibility": p.visibility,
                        "active": p.active,
                        "versions": [plan_version_payload(v) for v in p.versions.order_by("-version_no")],
                    }
                    for p in plans
                ]
            }
        )

    def post(self, request):
        code = serializers.SlugField().run_validation(request.data.get("code"))
        name = serializers.CharField(max_length=128).run_validation(request.data.get("name"))
        visibility = serializers.ChoiceField(["public", "private"]).run_validation(
            request.data.get("visibility", "public")
        )
        if Plan.objects.filter(code=code).exists():
            raise serializers.ValidationError({"code": ["A plan with this code exists."]})
        with transaction.atomic():
            plan = Plan.objects.create(code=code, name=name, visibility=visibility, sort_order=Plan.objects.count())
            draft = billing.create_draft_version(plan, request.user.id)
        return Response({"code": plan.code, "draft": plan_version_payload(draft)}, status=201)


class PlanDraftView(PlatformAPIView):
    platform_permission_map = {"post": "platform.plan.manage"}

    def post(self, request, code):
        plan = Plan.objects.filter(code=code).first()
        if plan is None:
            raise NotFoundError()
        return Response(plan_version_payload(billing.create_draft_version(plan, request.user.id)), status=201)


class PriceInput(serializers.Serializer):
    currency = serializers.RegexField(r"^[A-Z]{3}$")
    billing_period = serializers.ChoiceField(["monthly", "quarterly", "annual"])
    pricing_model = serializers.ChoiceField(["flat", "per_campus", "per_student"], default="flat")
    unit_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))


class DraftUpdateSerializer(serializers.Serializer):
    entitlements = serializers.DictField(child=serializers.JSONField(allow_null=True), required=False)
    trial_limits = serializers.DictField(child=serializers.JSONField(allow_null=True), required=False)
    trial_days = serializers.IntegerField(min_value=0, max_value=365, required=False)
    prices = PriceInput(many=True, required=False)


class PlanVersionView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view", "patch": "platform.plan.manage"}

    def _get(self, pk) -> PlanVersion:
        v = PlanVersion.objects.select_related("plan").filter(id=pk).first()
        if v is None:
            raise NotFoundError()
        return v

    def get(self, request, pk):
        return Response(plan_version_payload(self._get(pk)))

    def patch(self, request, pk):
        s = DraftUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        v = billing.update_draft(
            self._get(pk),
            entitlements_=d.get("entitlements"),
            prices=d.get("prices"),
            trial_days=d.get("trial_days"),
            trial_limits=d.get("trial_limits"),
            actor_user_id=request.user.id,
        )
        return Response(plan_version_payload(v))


class PlanVersionPublishView(PlatformAPIView):
    platform_permission_map = {"post": "platform.plan.manage"}

    def post(self, request, pk):
        v = PlanVersion.objects.filter(id=pk).first()
        if v is None:
            raise NotFoundError()
        return Response(plan_version_payload(billing.publish_version(v, request.user.id)))


# --- subscriptions ---------------------------------------------------------------------------------
class SubscriptionView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view", "post": "platform.billing.manage"}

    def get(self, request, pk):
        inst = _institute(pk)
        sub = entitlements.live_subscription(inst.id)
        events = sub.events.order_by("-created_at")[:50] if sub else []
        return Response(
            {
                "subscription": subscription_payload(sub),
                "entitlements": entitlements.snapshot(inst.id)["features"],
                "usage": entitlements.usage_report(inst.id),
                "events": [
                    {
                        "event": e.event,
                        "from": e.from_status,
                        "to": e.to_status,
                        "detail": e.detail,
                        "reason": e.reason,
                        "at": e.created_at,
                    }
                    for e in events
                ],
            }
        )

    def post(self, request, pk):
        inst = _institute(pk)
        plan_code = serializers.SlugField().run_validation(request.data.get("plan_code"))
        period = serializers.ChoiceField(["monthly", "quarterly", "annual"]).run_validation(
            request.data.get("billing_period", "monthly")
        )
        currency = serializers.RegexField(r"^[A-Z]{3}$").run_validation(request.data.get("currency", "USD"))
        sub = billing.start_subscription(
            inst.id, plan_code=plan_code, billing_period=period, currency=currency, actor_user_id=request.user.id
        )
        return Response(subscription_payload(sub), status=201)


class SubscriptionCommandView(PlatformAPIView):
    platform_permission_map = {"post": "platform.billing.manage"}

    def post(self, request, pk, command):
        inst = _institute(pk)
        sub = entitlements.live_subscription(inst.id)
        reason = str(request.data.get("reason", ""))
        if command == "reactivate":
            sub = billing.reactivate(
                inst.id,
                plan_code=request.data.get("plan_code"),
                reason=reason or "reactivated",
                actor_user_id=request.user.id,
            )
            return Response(subscription_payload(entitlements.live_subscription(inst.id)))
        if sub is None:
            raise NotFoundError("This institute has no live subscription")
        if command == "change-plan":
            plan_code = serializers.SlugField().run_validation(request.data.get("plan_code"))
            period = request.data.get("billing_period")
            result = billing.change_plan(sub, plan_code, billing_period=period, actor_user_id=request.user.id)
            return Response({**result, "subscription": subscription_payload(entitlements.live_subscription(inst.id))})
        if command == "cancel":
            billing.cancel(
                sub,
                at_period_end=bool(request.data.get("at_period_end", True)),
                reason=reason,
                actor_user_id=request.user.id,
            )
        elif command == "set-addon":
            billing.set_addon(
                sub,
                str(request.data.get("addon_code", "")),
                serializers.IntegerField(min_value=0).run_validation(request.data.get("quantity")),
                actor_user_id=request.user.id,
            )
        return Response(subscription_payload(entitlements.live_subscription(inst.id)))


class OverrideSerializer(serializers.Serializer):
    feature_code = serializers.CharField(max_length=128)
    value = serializers.JSONField(allow_null=True)
    reason = serializers.CharField()
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class OverrideListView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view", "post": "platform.billing.manage"}

    def get(self, request, pk):
        inst = _institute(pk)
        rows = EntitlementOverride.objects.filter(tenant=inst).order_by("-created_at")
        return Response(
            {
                "data": [
                    {
                        "id": str(o.id),
                        "feature_code": o.feature_code,
                        "value": o.value,
                        "reason": o.reason,
                        "expires_at": o.expires_at,
                        "revoked_at": o.revoked_at,
                    }
                    for o in rows
                ]
            }
        )

    def post(self, request, pk):
        inst = _institute(pk)
        s = OverrideSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        billing._validate_entitlements({d["feature_code"]: d["value"]})
        o = EntitlementOverride.objects.create(
            tenant=inst,
            feature_code=d["feature_code"],
            value=d["value"],
            reason=d["reason"],
            expires_at=d.get("expires_at"),
            created_by_id=request.user.id,
        )
        entitlements.invalidate(inst.id)
        audit.platform_record(
            "entitlement.override",
            "billing.override",
            o.id,
            actor_user_id=request.user.id,
            target_tenant_id=inst.id,
            changes={d["feature_code"]: d["value"]},
            context={"reason": d["reason"]},
        )
        return Response({"id": str(o.id)}, status=201)


class OverrideRevokeView(PlatformAPIView):
    platform_permission_map = {"post": "platform.billing.manage"}

    def post(self, request, pk, override_id):
        o = EntitlementOverride.objects.filter(tenant_id=pk, id=override_id, revoked_at__isnull=True).first()
        if o is None:
            raise NotFoundError()
        o.revoked_at = timezone.now()
        o.save(update_fields=["revoked_at", "updated_at"])
        entitlements.invalidate(pk)
        audit.platform_record(
            "entitlement.override.revoke", "billing.override", o.id, actor_user_id=request.user.id, target_tenant_id=pk
        )
        return Response(status=204)


# --- invoices & payments ----------------------------------------------------------------------------
class InvoiceListView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view"}

    def get(self, request):
        qs = Invoice.objects.order_by("-issued_at")
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        if tenant := request.query_params.get("tenant_id"):
            qs = qs.filter(tenant_id=tenant)
        names = dict(Institute.objects.values_list("id", "display_name"))
        return Response({"data": [{**invoice_payload(i), "institute": names.get(i.tenant_id, "")} for i in qs[:500]]})


class InvoiceDetailView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view"}

    def get(self, request, pk):
        inv = Invoice.objects.filter(id=pk).first()
        if inv is None:
            raise NotFoundError()
        return Response(invoice_payload(inv, lines=True))


class PaymentInput(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    method = serializers.ChoiceField(["bank_transfer", "cheque", "cash", "card", "upi", "gateway"])
    reference = serializers.CharField(max_length=128)


class InvoiceCommandView(PlatformAPIView):
    platform_permission_map = {"post": "platform.billing.manage"}

    def post(self, request, pk, command):
        inv = Invoice.objects.filter(id=pk).first()
        if inv is None:
            raise NotFoundError()
        if command == "record-payment":
            s = PaymentInput(data=request.data)
            s.is_valid(raise_exception=True)
            billing.record_payment(inv, actor_user_id=request.user.id, **s.validated_data)
        else:
            billing.void_invoice(inv, reason=str(request.data.get("reason", "")), actor_user_id=request.user.id)
        inv.refresh_from_db()
        return Response(invoice_payload(inv, lines=True))


class PlanChangeRequestListView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view"}

    def get(self, request):
        rows = (
            PlanChangeRequest.objects.select_related("requested_plan", "tenant")
            .filter(status="open")
            .order_by("-created_at")
        )
        return Response(
            {
                "data": [
                    {
                        "id": str(r.id),
                        "institute_id": str(r.tenant_id),
                        "institute": r.tenant.display_name,
                        "plan": r.requested_plan.code,
                        "note": r.note,
                        "created_at": r.created_at,
                    }
                    for r in rows
                ]
            }
        )


class PlanChangeRequestResolveView(PlatformAPIView):
    platform_permission_map = {"post": "platform.billing.manage"}

    def post(self, request, pk, outcome):
        r = PlanChangeRequest.objects.filter(id=pk, status="open").first()
        if r is None:
            raise NotFoundError()
        r.status = outcome
        r.resolved_by_id = request.user.id
        r.save(update_fields=["status", "resolved_by_id", "updated_at"])
        return Response({"id": str(r.id), "status": r.status})


class RevenueView(PlatformAPIView):
    platform_permission_map = {"get": "platform.billing.view"}

    def get(self, request):
        return Response(billing.revenue_metrics())
