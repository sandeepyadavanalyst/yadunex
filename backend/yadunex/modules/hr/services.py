"""Leave management and faculty/staff attendance."""

from datetime import date as Date
from datetime import timedelta
from decimal import Decimal

from django.apps import apps
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import NotFoundError, StateTransitionInvalid, ValidationFailed
from yadunex.platform_core.configuration import services as config
from yadunex.platform_core.rbac.scopes import ScopeTarget
from yadunex.platform_core.tenancy.models import Membership

from .models import LeaveRequest, LeaveType, StaffAttendance

S = LeaveRequest.Status
EMPLOYEE_TYPES = ("staff", "faculty")


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def member_target(membership: Membership) -> ScopeTarget:
    """Leave and staff attendance are decided at the member's campus (or institute-wide if they have none)."""
    return ScopeTarget(campus_id=str(membership.primary_campus_id) if membership.primary_campus_id else None)


# --- leave types -------------------------------------------------------------------------------------------
DEFAULT_TYPES = (
    ("casual", "Casual leave", Decimal("12"), True, False),
    ("sick", "Sick leave", Decimal("10"), True, False),
    ("earned", "Earned leave", Decimal("15"), True, False),
    ("unpaid", "Leave without pay", None, False, False),
)


def ensure_default_types() -> None:
    if not LeaveType.objects.exists():
        for code, name, quota, paid, attach in DEFAULT_TYPES:
            LeaveType.objects.create(code=code, name=name, annual_quota=quota, paid=paid, requires_attachment=attach)


@transaction.atomic
def save_type(*, code, name, annual_quota=None, paid=True, requires_attachment=False, active=True) -> LeaveType:
    lt, created = LeaveType.objects.update_or_create(
        code=code,
        defaults={
            "name": name,
            "annual_quota": annual_quota,
            "paid": paid,
            "requires_attachment": requires_attachment,
            "active": active,
        },
    )
    audit.record("leave.type.save", "hr.leave_type", lt.id, changes={"code": code, "annual_quota": str(annual_quota)})
    return lt


# --- working days -----------------------------------------------------------------------------------------
def holidays(campus_id, start: Date, end: Date) -> set[Date]:
    """Holidays from the academic calendar when the academics module is installed and enabled (soft dependency)."""
    from yadunex.platform_core.modules import services as modules

    if not apps.is_installed("yadunex.modules.academics") or not modules.is_enabled("academics"):
        return set()
    CalendarEvent = apps.get_model("academics", "CalendarEvent")
    out: set[Date] = set()
    for ev in CalendarEvent.objects.filter(event_type="holiday", start_date__lte=end, end_date__gte=start).filter(
        Q(campus_id__isnull=True) | Q(campus_id=campus_id)
    ):
        d = max(ev.start_date, start)
        while d <= min(ev.end_date, end):
            out.add(d)
            d += timedelta(days=1)
    return out


def working_days(campus_id, start: Date, end: Date) -> list[Date]:
    off = set(config.get("leave.weekly_off", campus_id=campus_id))
    hol = holidays(campus_id, start, end)
    days, d = [], start
    while d <= end:
        if d.weekday() not in off and d not in hol:
            days.append(d)
        d += timedelta(days=1)
    return days


def leave_year(day: Date) -> tuple[Date, Date]:
    m = config.get("leave.year_start_month")
    start = Date(day.year if day.month >= m else day.year - 1, m, 1)
    end = Date(start.year + 1, m, 1) - timedelta(days=1)
    return start, end


def balances(membership: Membership, day: Date | None = None) -> list[dict]:
    """Per active type: quota, used (approved), pending, and what's left in the leave year containing `day`."""
    start, end = leave_year(day or timezone.localdate())
    rows = []
    for lt in LeaveType.objects.filter(active=True).order_by("name"):
        reqs = LeaveRequest.objects.filter(
            membership=membership, leave_type=lt, start_date__gte=start, start_date__lte=end
        )
        used = reqs.filter(status=S.APPROVED).aggregate(d=Sum("days"))["d"] or Decimal("0")
        pending = reqs.filter(status=S.PENDING).aggregate(d=Sum("days"))["d"] or Decimal("0")
        rows.append(
            {
                "leave_type_id": str(lt.id),
                "code": lt.code,
                "name": lt.name,
                "quota": lt.annual_quota,
                "used": used,
                "pending": pending,
                "available": None if lt.annual_quota is None else lt.annual_quota - used - pending,
                "requires_attachment": lt.requires_attachment,
            }
        )
    return rows


# --- requests ---------------------------------------------------------------------------------------------
@transaction.atomic
def apply(membership: Membership, *, leave_type_id, start_date, end_date, reason, half_day=False, attachment_id=None):
    from yadunex.platform_core.files import services as files
    from yadunex.platform_core.notify import services as notify

    lt = LeaveType.objects.filter(id=leave_type_id, active=True).first()
    if lt is None:
        raise _err("leave_type_id", "Choose a leave type", "required")
    if end_date < start_date:
        raise _err("end_date", "The leave ends before it starts")
    if half_day and start_date != end_date:
        raise _err("half_day", "Half days are for a single date")
    if not reason.strip():
        raise _err("reason", "Give a reason", "required")
    if start_date < timezone.localdate() - timedelta(days=30):
        raise _err("start_date", "Leave can be applied for at most 30 days after the fact")
    days_list = working_days(membership.primary_campus_id, start_date, end_date)
    if not days_list:
        raise _err("start_date", "These dates are all weekly offs or holidays")
    days = Decimal("0.5") if half_day else Decimal(len(days_list))
    # Lock this member's requests so two quick submissions can't both pass the balance/overlap checks.
    mine = LeaveRequest.objects.select_for_update().filter(membership=membership, status__in=[S.PENDING, S.APPROVED])
    if mine.filter(start_date__lte=end_date, end_date__gte=start_date).exists():
        raise _err("start_date", "You already have leave on some of these dates", "overlap")
    if lt.annual_quota is not None:
        if leave_year(start_date) != leave_year(end_date):
            raise _err("end_date", "Split leave that crosses into the next leave year")
        bal = next(b for b in balances(membership, start_date) if b["leave_type_id"] == str(lt.id))
        if days > bal["available"]:
            raise _err("leave_type_id", f"Only {bal['available']} day(s) of {lt.name} left", "insufficient_balance")
    if lt.requires_attachment and not attachment_id:
        raise _err("attachment_id", f"{lt.name} needs a supporting document", "required")
    req = LeaveRequest.objects.create(
        membership=membership,
        leave_type=lt,
        start_date=start_date,
        end_date=end_date,
        half_day=half_day,
        days=days,
        reason=reason.strip()[:500],
    )
    if attachment_id:
        req.attachment = files.claim(
            attachment_id, owner_type="hr.leave_request", owner_id=req.id, purpose="attachment"
        )
        req.save(update_fields=["attachment", "updated_at"])
    audit.record(
        "leave.apply",
        "hr.leave_request",
        req.id,
        campus_id=membership.primary_campus_id,
        changes={"type": lt.code, "from": start_date.isoformat(), "to": end_date.isoformat(), "days": str(days)},
    )
    name = getattr(getattr(membership, "profile", None), "display_name", "") or "A colleague"
    notify.notify_holders(
        "leave.request.approve",
        member_target(membership),
        exclude=[membership.id],
        kind="leave.requested",
        level="action",
        title=f"Leave request: {name}",
        body=f"{lt.name}, {days} day(s) from {start_date:%d %b}",
        link="/leave?tab=approvals",
        source=("hr.leave_request", req.id),
    )
    return req


@transaction.atomic
def decide(req: LeaveRequest, *, approve: bool, decided_by, note: str = "") -> LeaveRequest:
    from yadunex.platform_core.notify import services as notify

    req = LeaveRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != S.PENDING:
        raise StateTransitionInvalid(f"This request is already {req.status}")
    if str(req.membership_id) == str(decided_by):
        raise StateTransitionInvalid("You can't decide your own leave")
    if not approve and not note.strip():
        raise _err("note", "Give a reason for rejecting", "required")
    if approve and req.leave_type.annual_quota is not None:
        # This request's days already count as pending; if the quota was lowered since, don't overdraw it.
        bal = next(b for b in balances(req.membership, req.start_date) if b["leave_type_id"] == str(req.leave_type_id))
        if bal["available"] < 0:
            raise _err("leave_type_id", "Not enough balance left to approve this", "insufficient_balance")
    req.status = S.APPROVED if approve else S.REJECTED
    req.decided_by_id, req.decided_at, req.decision_note = decided_by, timezone.now(), note.strip()[:500]
    req.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "updated_at"])
    audit.record(
        f"leave.{'approve' if approve else 'reject'}",
        "hr.leave_request",
        req.id,
        campus_id=req.membership.primary_campus_id,
        context={"note": note},
    )
    notify.notify(
        [req.membership_id],
        kind=f"leave.{req.status}",
        level="info" if approve else "warning",
        title=f"Leave {req.status}: {req.leave_type.name}, {req.start_date:%d %b}–{req.end_date:%d %b}",
        body=note,
        link="/leave",
        source=("hr.leave_request", req.id),
    )
    return req


@transaction.atomic
def cancel(req: LeaveRequest, *, by) -> LeaveRequest:
    req = LeaveRequest.objects.select_for_update().get(pk=req.pk)
    if str(req.membership_id) != str(by):
        raise NotFoundError()
    if req.status not in (S.PENDING, S.APPROVED):
        raise StateTransitionInvalid(f"This request is already {req.status}")
    if req.status == S.APPROVED and req.start_date <= timezone.localdate():
        raise StateTransitionInvalid("Leave that has started can't be cancelled; ask an approver")
    req.status = S.CANCELLED
    req.save(update_fields=["status", "updated_at"])
    audit.record("leave.cancel", "hr.leave_request", req.id, campus_id=req.membership.primary_campus_id)
    return req


def on_leave(membership_ids, day: Date) -> set:
    return set(
        LeaveRequest.objects.filter(
            membership_id__in=membership_ids, status=S.APPROVED, start_date__lte=day, end_date__gte=day
        ).values_list("membership_id", flat=True)
    )


# --- staff attendance -------------------------------------------------------------------------------------
@transaction.atomic
def check(membership: Membership, *, direction: str) -> StaffAttendance:
    now = timezone.now()
    today = timezone.localdate()
    if membership.member_type not in EMPLOYEE_TYPES:
        raise StateTransitionInvalid("Only staff and faculty record attendance")
    rec = StaffAttendance.objects.select_for_update().filter(membership=membership, date=today).first()
    if direction == "in":
        if rec and rec.check_in:
            raise StateTransitionInvalid("You've already checked in today")
        if rec is None:
            rec = StaffAttendance(membership=membership, date=today, source="self")
        rec.status, rec.check_in, rec.marked_by_id = StaffAttendance.Status.PRESENT, now, membership.id
    else:
        if rec is None or rec.check_in is None:
            raise StateTransitionInvalid("Check in first")
        if rec.check_out:
            raise StateTransitionInvalid("You've already checked out today")
        rec.check_out = now
    rec.save()
    return rec


def employees(campus_id=None):
    qs = Membership.objects.filter(status=Membership.Status.ACTIVE, member_type__in=EMPLOYEE_TYPES).select_related(
        "profile"
    )
    if campus_id:
        qs = qs.filter(primary_campus_id=campus_id)
    return qs.order_by("profile__first_name")


def day_register(members, day: Date) -> list[dict]:
    ids = [m.id for m in members]
    recs = {r.membership_id: r for r in StaffAttendance.objects.filter(membership_id__in=ids, date=day)}
    leave = on_leave(ids, day)
    out = []
    for m in members:
        r = recs.get(m.id)
        status = r.status if r else (StaffAttendance.Status.ON_LEAVE if m.id in leave else None)
        out.append(
            {
                "membership_id": str(m.id),
                "name": getattr(getattr(m, "profile", None), "display_name", "") or m.invite_email or "",
                "member_type": m.member_type,
                "status": status,
                "check_in": r.check_in if r else None,
                "check_out": r.check_out if r else None,
                "source": r.source if r else ("leave" if m.id in leave else None),
                "on_leave": m.id in leave,
            }
        )
    return out


@transaction.atomic
def mark_day(day: Date, marks: list[dict], *, by, allowed_ids: set) -> int:
    if day > timezone.localdate():
        raise _err("date", "Attendance can't be marked for a future date")
    changed = 0
    for m in marks:
        mid = m["membership_id"]
        if mid not in allowed_ids:
            raise _err("marks", "A person in this register isn't in your scope", "out_of_scope")
        rec, _ = StaffAttendance.objects.select_for_update().get_or_create(
            membership_id=mid, date=day, defaults={"status": m["status"], "source": "admin", "marked_by_id": by}
        )
        if rec.status != m["status"] or rec.note != m.get("note", ""):
            rec.status, rec.note, rec.source, rec.marked_by_id = m["status"], m.get("note", "")[:200], "admin", by
            rec.save(update_fields=["status", "note", "source", "marked_by", "updated_at"])
        changed += 1
    audit.record("hr_attendance.mark", "hr.staff_attendance", "", changes={"date": day.isoformat(), "count": changed})
    return changed
