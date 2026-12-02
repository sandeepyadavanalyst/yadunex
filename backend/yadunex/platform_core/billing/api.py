"""Tenant-facing billing (FR-SUB / module #34): own plan, usage vs limits, invoices, plan-change requests.
Readable even while the institute is suspended so it can always see what to pay."""

from rest_framework import serializers
from rest_framework.response import Response

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError

from . import entitlements
from .models import Invoice, Plan, PlanChangeRequest, PlanVersion
from .presenters import invoice_payload, plan_version_payload, subscription_payload


class SubscriptionView(TenantAPIView):
    module_code = "billing"
    permission_map = {"get": "billing.subscription.view"}

    def get(self, request):
        self.require("billing.subscription.view")
        tid = self.ctx.tenant_id
        sub = entitlements.live_subscription(tid)
        snap = entitlements.snapshot(tid)
        modules = sorted(k.split(":", 1)[1] for k, v in snap["features"].items() if k.startswith("module:") and v)
        return Response(
            {
                "subscription": subscription_payload(sub),
                "usage": entitlements.usage_report(tid),
                "modules": modules,
                "features": {k: v for k, v in snap["features"].items() if k.startswith("feature:")},
            }
        )


class AvailablePlansView(TenantAPIView):
    module_code = "billing"
    permission_map = {"get": "billing.subscription.view"}

    def get(self, request):
        self.require("billing.subscription.view")
        versions = (
            PlanVersion.objects.select_related("plan")
            .prefetch_related("entitlements", "prices")
            .filter(status="published", plan__active=True, plan__visibility="public")
            .order_by("plan__sort_order")
        )
        return Response({"data": [{**plan_version_payload(v), "name": v.plan.name} for v in versions]})


class InvoiceListView(TenantAPIView):
    module_code = "billing"
    permission_map = {"get": "billing.invoice.view"}

    def get(self, request):
        self.require("billing.invoice.view")
        rows = Invoice.objects.filter(tenant_id=self.ctx.tenant_id).order_by("-issued_at")[:100]
        return Response({"data": [invoice_payload(i) for i in rows]})


class InvoiceDetailView(TenantAPIView):
    module_code = "billing"
    permission_map = {"get": "billing.invoice.view"}

    def get(self, request, pk):
        self.require("billing.invoice.view")
        inv = Invoice.objects.filter(tenant_id=self.ctx.tenant_id, id=pk).first()  # tenant filter is mandatory
        if inv is None:
            raise NotFoundError()
        return Response(invoice_payload(inv, lines=True))


class PlanChangeRequestSerializer(serializers.Serializer):
    plan_code = serializers.SlugField()
    note = serializers.CharField(required=False, allow_blank=True, max_length=2000, default="")


class PlanChangeRequestView(TenantAPIView):
    module_code = "billing"
    permission_map = {"get": "billing.subscription.view", "post": "billing.subscription.update"}
    allow_when_read_only = True  # a suspended institute must still be able to ask to fix its plan

    def get(self, request):
        self.require("billing.subscription.view")
        rows = (
            PlanChangeRequest.objects.filter(tenant_id=self.ctx.tenant_id)
            .select_related("requested_plan")
            .order_by("-created_at")[:20]
        )
        return Response(
            {
                "data": [
                    {
                        "id": str(r.id),
                        "plan": r.requested_plan.code,
                        "note": r.note,
                        "status": r.status,
                        "created_at": r.created_at,
                    }
                    for r in rows
                ]
            }
        )

    def post(self, request):
        self.require("billing.subscription.update")
        s = PlanChangeRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        plan = Plan.objects.filter(code=s.validated_data["plan_code"], active=True, visibility="public").first()
        if plan is None:
            raise serializers.ValidationError({"plan_code": ["Unknown plan."]})
        req = PlanChangeRequest.objects.create(
            tenant_id=self.ctx.tenant_id,
            requested_plan=plan,
            note=s.validated_data["note"],
            requested_by_id=self.ctx.user_id,
        )
        audit.record("billing.plan_change_request", "billing.plan_change_request", req.id, changes={"plan": plan.code})
        return Response({"id": str(req.id), "status": req.status}, status=201)
