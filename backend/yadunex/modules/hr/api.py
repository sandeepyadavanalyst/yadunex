from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from yadunex.platform_core.common.api import TenantAPIView
from yadunex.platform_core.common.errors import NotFoundError, PermissionDeniedError
from yadunex.platform_core.rbac.authorizer import ALL
from yadunex.platform_core.tenancy.models import Membership

from . import services
from .models import LeaveRequest, LeaveType, StaffAttendance


def _name(m: Membership) -> str:
    return getattr(getattr(m, "profile", None), "display_name", "") or m.invite_email or ""


def request_payload(r: LeaveRequest) -> dict:
    return {
        "id": str(r.id),
        "membership_id": str(r.membership_id),
        "name": _name(r.membership),
        "leave_type": {"id": str(r.leave_type_id), "name": r.leave_type.name, "code": r.leave_type.code},
        "start_date": r.start_date,
        "end_date": r.end_date,
        "half_day": r.half_day,
        "days": str(r.days),
        "reason": r.reason,
        "status": r.status,
        "attachment": {"id": str(r.attachment_id), "name": r.attachment.original_name} if r.attachment_id else None,
        "decision_note": r.decision_note,
        "decided_at": r.decided_at,
        "created_at": r.created_at,
    }


class _Leave(TenantAPIView):
    module_code = "leave"

    def me(self) -> Membership:
        m = Membership.objects.select_related("profile").filter(id=self.ctx.membership_id).first()
        if m is None:
            raise PermissionDeniedError()
        return m

    def campus_filter(self, code: str, field: str = "membership__primary_campus_id") -> Q | None:
        """Members whose campus the caller holds `code` for (None = nobody)."""
        allowed = self.authz.allowed_campuses(code)
        if allowed == ALL:
            return Q()
        if not allowed:
            return None
        return Q(**{f"{field}__in": allowed})


class LeaveTypeIn(serializers.Serializer):
    code = serializers.RegexField(r"^[a-z][a-z0-9_]{1,31}$")
    name = serializers.CharField(max_length=100)
    annual_quota = serializers.DecimalField(
        max_digits=5, decimal_places=1, min_value=0, allow_null=True, required=False
    )
    paid = serializers.BooleanField(default=True)
    requires_attachment = serializers.BooleanField(default=False)
    active = serializers.BooleanField(default=True)


class LeaveTypesView(_Leave):
    def get(self, request):
        if not (self.authz.has_any_allow("leave.request.create") or self.authz.has_any_allow("leave.type.configure")):
            raise PermissionDeniedError()
        services.ensure_default_types()
        return Response(
            {
                "data": [
                    {
                        "id": str(t.id),
                        "code": t.code,
                        "name": t.name,
                        "annual_quota": None if t.annual_quota is None else str(t.annual_quota),
                        "paid": t.paid,
                        "requires_attachment": t.requires_attachment,
                        "active": t.active,
                    }
                    for t in LeaveType.objects.order_by("name")
                ]
            }
        )

    def post(self, request):
        self.require("leave.type.configure")
        s = LeaveTypeIn(data=request.data)
        s.is_valid(raise_exception=True)
        t = services.save_type(**s.validated_data)
        return Response({"id": str(t.id)}, status=201)


class BalancesView(_Leave):
    def get(self, request):
        if not self.authz.has_any_allow("leave.request.create"):
            raise PermissionDeniedError()
        services.ensure_default_types()
        dec = ("quota", "used", "pending", "available")
        rows = [{**b, **{k: None if b[k] is None else str(b[k]) for k in dec}} for b in services.balances(self.me())]
        return Response({"data": rows})


class ApplyIn(serializers.Serializer):
    leave_type_id = serializers.UUIDField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    half_day = serializers.BooleanField(default=False)
    reason = serializers.CharField(max_length=500)
    attachment_id = serializers.UUIDField(required=False, allow_null=True)


class LeaveRequestsView(_Leave):
    """?view=mine (default) | approvals | all — approvals/all are limited to the campuses the caller may see."""

    def get(self, request):
        qs = LeaveRequest.objects.select_related("leave_type", "membership__profile", "attachment").order_by(
            "-start_date"
        )
        view = request.query_params.get("view", "mine")
        if view == "mine":
            qs = qs.filter(membership_id=self.ctx.membership_id)
        else:
            code = "leave.request.approve" if view == "approvals" else "leave.request.view"
            f = self.campus_filter(code)
            if f is None:
                raise PermissionDeniedError()
            qs = qs.filter(f).exclude(membership_id=self.ctx.membership_id if view == "approvals" else None)
        if status := request.query_params.get("status"):
            qs = qs.filter(status=status)
        return Response({"data": [request_payload(r) for r in qs[:300]]})

    def post(self, request):
        if not self.authz.has_any_allow("leave.request.create"):
            raise PermissionDeniedError()
        s = ApplyIn(data=request.data)
        s.is_valid(raise_exception=True)
        services.ensure_default_types()
        r = services.apply(self.me(), **s.validated_data)
        return Response(
            request_payload(
                LeaveRequest.objects.select_related("leave_type", "membership__profile", "attachment").get(id=r.id)
            ),
            status=201,
        )


class LeaveDecisionView(_Leave):
    def post(self, request, pk, action):
        r = LeaveRequest.objects.select_related("leave_type", "membership__profile", "attachment").filter(id=pk).first()
        if r is None:
            raise NotFoundError()
        if action == "cancel":
            r = services.cancel(r, by=self.ctx.membership_id)
        else:
            target = services.member_target(r.membership)
            if not self.authz.allows("leave.request.approve", target=target):
                if self.authz.allows("leave.request.view", target=target) or r.membership_id == self.ctx.membership_id:
                    raise PermissionDeniedError()
                raise NotFoundError()
            r = services.decide(
                r,
                approve=action == "approve",
                decided_by=self.ctx.membership_id,
                note=str(request.data.get("note", "")),
            )
        return Response(request_payload(r))


def can_read_leave_attachment(authz, ctx, f) -> bool:
    r = LeaveRequest.objects.select_related("membership").filter(id=f.owner_id).first()
    if r is None:
        return False
    if str(r.membership_id) == str(ctx.membership_id):
        return True
    target = services.member_target(r.membership)
    return authz.allows("leave.request.approve", target=target) or authz.allows("leave.request.view", target=target)


# --- staff attendance --------------------------------------------------------------------------------------
class _Hr(TenantAPIView):
    module_code = "hr_attendance"

    def me(self) -> Membership:
        m = Membership.objects.filter(id=self.ctx.membership_id).first()
        if m is None:
            raise PermissionDeniedError()
        return m


class CheckView(_Hr):
    def post(self, request, direction):
        self.require_anywhere("hr_attendance.checkin.create")
        rec = services.check(self.me(), direction=direction)
        return Response({"date": rec.date, "status": rec.status, "check_in": rec.check_in, "check_out": rec.check_out})

    def require_anywhere(self, code):
        if not self.authz.has_any_allow(code):
            raise PermissionDeniedError()


class MyStaffAttendanceView(_Hr):
    def get(self, request):
        if not self.authz.has_any_allow("hr_attendance.checkin.create"):
            raise PermissionDeniedError()
        today = timezone.localdate()
        recs = StaffAttendance.objects.filter(
            membership_id=self.ctx.membership_id, date__gte=today.replace(day=1)
        ).order_by("-date")
        return Response(
            {
                "today": next(
                    (
                        {"status": r.status, "check_in": r.check_in, "check_out": r.check_out}
                        for r in recs
                        if r.date == today
                    ),
                    None,
                ),
                "data": [
                    {
                        "date": r.date,
                        "status": r.status,
                        "check_in": r.check_in,
                        "check_out": r.check_out,
                        "source": r.source,
                    }
                    for r in recs
                ],
            }
        )


class DayMarkIn(serializers.Serializer):
    membership_id = serializers.UUIDField()
    status = serializers.ChoiceField([s.value for s in StaffAttendance.Status if s != StaffAttendance.Status.ON_LEAVE])
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class DayIn(serializers.Serializer):
    date = serializers.DateField()
    marks = DayMarkIn(many=True, max_length=1000)


class DayRegisterView(_Hr):
    def _members(self, code):
        allowed = self.authz.allowed_campuses(code)
        if allowed != ALL and not allowed:
            raise PermissionDeniedError()
        members = services.employees()
        if campus := self.request.query_params.get("campus_id") or self.request.headers.get("X-Campus-Id"):
            members = (
                members.filter(primary_campus_id=campus) if (allowed == ALL or campus in allowed) else members.none()
            )
        elif allowed != ALL:
            members = members.filter(primary_campus_id__in=allowed)
        return list(members)

    def get(self, request):
        day = serializers.DateField().run_validation(
            request.query_params.get("date") or timezone.localdate().isoformat()
        )
        members = self._members("hr_attendance.record.view")
        return Response(
            {
                "date": day,
                "can_manage": self.authz.has_any_allow("hr_attendance.record.update"),
                "data": services.day_register(members, day),
            }
        )

    def post(self, request):
        s = DayIn(data=request.data)
        s.is_valid(raise_exception=True)
        allowed = {m.id for m in self._members("hr_attendance.record.update")}
        n = services.mark_day(
            s.validated_data["date"], s.validated_data["marks"], by=self.ctx.membership_id, allowed_ids=allowed
        )
        return Response({"marked": n})
