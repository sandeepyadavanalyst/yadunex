"""Student attendance (docs/04 #11): registers, offline-safe sync, summaries and low-attendance alerts.

Every write — web or mobile, online or replayed from an offline queue — goes through `apply_op`:
  * idempotent: an op id seen before returns its stored outcome (a flaky network never double-applies);
  * conflict-aware: the client sends the register version it started from; students whose mark changed since
    then (by someone else) come back as conflicts instead of being silently overwritten;
  * isolated: each op runs in its own savepoint, so one bad op doesn't sink a batch.
"""

from datetime import date as Date
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from yadunex.modules.academics.models import AcademicYear, Section, SubjectOffering
from yadunex.modules.students.models import Enrollment, GuardianLink, Student
from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.configuration import services as config

from .models import AttendanceAlert, AttendanceMark, AttendanceSession, SyncOp

STATUSES = {s.value for s in AttendanceMark.Status}


class OpRejected(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def roster(section: Section, day: Date):
    """Students enrolled in the section on that day (history-correct: transfers and withdrawals included)."""
    return (
        Enrollment.objects.filter(section=section, start_date__lte=day)
        .filter(Q(end_date__isnull=True) | Q(end_date__gt=day))
        .select_related("student__person_profile")
        .order_by("roll_no", "student__person_profile__first_name")
    )


def find_session(section: Section, day: Date, offering: SubjectOffering | None, period: int):
    return AttendanceSession.objects.filter(section=section, date=day, offering=offering, period=period).first()


def register(section: Section, day: Date, offering=None, period=0) -> dict:
    session = find_session(section, day, offering, period)
    marks = {m.student_id: m for m in session.marks.all()} if session else {}
    return {
        "session_id": str(session.id) if session else None,
        "version": session.version if session else 0,
        "taken": session is not None,
        "students": [
            {
                "student_id": str(e.student_id),
                "name": e.student.person_profile.display_name,
                "roll_no": e.roll_no,
                "status": marks[e.student_id].status if e.student_id in marks else None,
                "note": marks[e.student_id].note if e.student_id in marks else "",
            }
            for e in roster(section, day)
        ],
    }


def within_edit_window(day: Date, campus_id) -> bool:
    days = config.get("attendance.edit_window_days", campus_id=campus_id)
    return day >= timezone.localdate() - timedelta(days=days)


def apply_op(op: dict, *, can_mark, can_correct) -> dict:
    """Apply one op. `can_mark(section, offering)` / `can_correct(section, offering)` are the caller's permission
    checks (the API layer owns authorization). Returns the outcome stored against the op id."""
    ctx = require_current()
    existing = SyncOp.objects.filter(op_id=op["op_id"]).first()
    if existing is not None:
        if str(existing.membership_id) != str(ctx.membership_id):
            return {
                "op_id": str(op["op_id"]),
                "status": "rejected",
                "code": "op_id_reused",
                "message": "Op id already used",
            }
        return {**existing.result, "replayed": True}
    try:
        with transaction.atomic():
            result = _apply(op, can_mark=can_mark, can_correct=can_correct)
            SyncOp.objects.create(op_id=op["op_id"], membership_id=ctx.membership_id, result=result)
    except OpRejected as e:
        result = {"op_id": str(op["op_id"]), "status": "rejected", "code": e.code, "message": e.message}
        # Rejections are stored too: replaying the same bad op gives the same answer without re-checking.
        try:
            with transaction.atomic():
                SyncOp.objects.create(op_id=op["op_id"], membership_id=ctx.membership_id, result=result)
        except IntegrityError:
            pass
    except IntegrityError:
        # Two copies of the same op raced; the other one won. Return its stored outcome.
        stored = SyncOp.objects.filter(op_id=op["op_id"]).first()
        result = {**stored.result, "replayed": True} if stored else {"op_id": str(op["op_id"]), "status": "retry"}
    return result


def _apply(op, *, can_mark, can_correct) -> dict:
    ctx = require_current()
    section = Section.objects.select_related("program_level__program__org_unit").filter(id=op["section_id"]).first()
    if section is None:
        raise OpRejected("not_found", "Section not found")
    offering = None
    if op.get("offering_id"):
        offering = SubjectOffering.objects.filter(id=op["offering_id"], section=section).first()
        if offering is None:
            raise OpRejected("not_found", "Subject not found in this section")
    period = int(op.get("period") or 0)
    day = op["date"]
    if not can_mark(section, offering):
        raise OpRejected("forbidden", "You can't take attendance for this class")
    if day > timezone.localdate():
        raise OpRejected("future_date", "Attendance can't be taken for a future date")
    year = AcademicYear.objects.filter(id=section.academic_year_id).first()
    if year and not (year.start_date <= day <= year.end_date):
        raise OpRejected("outside_year", "The date is outside the section's academic year")
    correcting = not within_edit_window(day, section.campus_id)
    if correcting and not can_correct(section, offering):
        raise OpRejected("edit_window_closed", "This register is closed for changes; ask a coordinator to correct it")
    if correcting and not (op.get("reason") or "").strip():
        raise OpRejected("reason_required", "Give a reason for correcting a closed register")

    enrolled = {e.student_id: e for e in roster(section, day)}
    marks_in = op.get("marks") or []
    for m in marks_in:
        if m.get("status") not in STATUSES:
            raise OpRejected("invalid_status", f"Unknown status {m.get('status')!r}")
        if _uuid(m.get("student_id")) not in enrolled:
            raise OpRejected("not_enrolled", "A student in this register isn't in the section on that date")

    session = (
        AttendanceSession.objects.select_for_update()
        .filter(section=section, date=day, offering=offering, period=period)
        .first()
    )
    created = session is None
    if created:
        session = AttendanceSession.objects.create(
            section=section, offering=offering, date=day, period=period, taken_by_id=ctx.membership_id
        )
    base = op.get("base_version")
    current = {m.student_id: m for m in session.marks.select_for_update()}
    conflicts = []
    if base is not None and not op.get("force"):
        for m in marks_in:
            mine = current.get(_uuid(m["student_id"]))
            # Someone else changed this student's mark after the version this client started from.
            if (
                mine is not None
                and mine.changed_in_version > int(base)
                and str(mine.marked_by_id) != str(ctx.membership_id)
                and (mine.status != m["status"] or mine.note != (m.get("note") or ""))
            ):
                conflicts.append(
                    {"student_id": str(mine.student_id), "server_status": mine.status, "client_status": m["status"]}
                )
    conflicted = {c["student_id"] for c in conflicts}
    new_version = session.version + 1
    changed = 0
    for m in marks_in:
        sid = _uuid(m["student_id"])
        if str(sid) in conflicted:
            continue
        note = (m.get("note") or "")[:200]
        mark = current.get(sid)
        if mark is None:
            AttendanceMark.objects.create(
                session=session,
                student_id=sid,
                status=m["status"],
                note=note,
                marked_by_id=ctx.membership_id,
                changed_in_version=new_version,
            )
            changed += 1
        elif mark.status != m["status"] or mark.note != note:
            mark.status, mark.note = m["status"], note
            mark.marked_by_id, mark.changed_in_version = ctx.membership_id, new_version
            mark.save(update_fields=["status", "note", "marked_by", "changed_in_version", "updated_at"])
            changed += 1
    if changed or created:
        session.version = new_version
        session.save(update_fields=["version", "updated_at"])
    if changed:
        audit.record(
            "attendance.correct" if correcting else "attendance.mark",
            "attendance.session",
            session.id,
            campus_id=section.campus_id,
            changes={"date": day.isoformat(), "marks_changed": changed},
            context={"reason": op.get("reason", ""), "op_id": str(op["op_id"])}
            if correcting
            else {"op_id": str(op["op_id"])},
        )
        affected = [_uuid(m["student_id"]) for m in marks_in if str(_uuid(m["student_id"])) not in conflicted]
        check_thresholds(affected, section)
    return {
        "op_id": str(op["op_id"]),
        "status": "conflict" if conflicts else "applied",
        "session_id": str(session.id),
        "version": session.version,
        "changed": changed,
        "conflicts": conflicts,
    }


def _uuid(v):
    import uuid

    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        return None


# --- summaries ------------------------------------------------------------------------------------------
def _attended_q(late_counts: bool):
    statuses = ["present", "late"] if late_counts else ["present"]
    return Q(status__in=statuses)


def percentage(attended: int, counted: int) -> Decimal | None:
    if counted <= 0:
        return None
    return (Decimal(attended) * 100 / Decimal(counted)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def student_totals(student_ids, *, start: Date, end: Date, late_counts: bool) -> dict:
    """{student_id: {"present", "absent", "late", "excused", "sessions", "percentage"}}. Excused sessions are
    left out of the denominator; 'late' counts as attended when the institute says so."""
    rows = (
        AttendanceMark.objects.filter(student_id__in=student_ids, session__date__gte=start, session__date__lte=end)
        .values("student_id")
        .annotate(
            present=Count("id", filter=Q(status="present")),
            absent=Count("id", filter=Q(status="absent")),
            late=Count("id", filter=Q(status="late")),
            excused=Count("id", filter=Q(status="excused")),
            attended=Count("id", filter=_attended_q(late_counts)),
            total=Count("id"),
        )
    )
    out = {}
    for r in rows:
        counted = r["total"] - r["excused"]
        out[r["student_id"]] = {
            "present": r["present"],
            "absent": r["absent"],
            "late": r["late"],
            "excused": r["excused"],
            "sessions": r["total"],
            "percentage": percentage(r["attended"], counted),
        }
    return out


def year_bounds(section: Section) -> tuple[Date, Date]:
    year = AcademicYear.objects.get(id=section.academic_year_id)
    return year.start_date, min(year.end_date, timezone.localdate())


# --- low-attendance alerts --------------------------------------------------------------------------------
def check_thresholds(student_ids, section: Section) -> int:
    """Alert guardians (in-app + configured channels) and the class teacher when a student drops below the
    threshold. At most one alert per student per month. Never blocks marking: delivery problems are recorded."""
    from yadunex.platform_core.common.errors import QuotaExhausted
    from yadunex.platform_core.notify import services as notify

    campus = section.campus_id
    threshold = config.get("attendance.threshold_percent", campus_id=campus)
    min_sessions = config.get("attendance.alert_min_sessions", campus_id=campus)
    late_counts = config.get("attendance.late_counts_as_present", campus_id=campus)
    channels = config.get("attendance.alert_channels", campus_id=campus)
    start, end = year_bounds(section)
    totals = student_totals(student_ids, start=start, end=end, late_counts=late_counts)
    month = timezone.localdate().strftime("%Y-%m")
    sent = 0
    for sid, t in totals.items():
        pct = t["percentage"]
        if pct is None or t["sessions"] < min_sessions or pct >= threshold:
            continue
        if AttendanceAlert.objects.filter(student_id=sid, period_key=month).exists():
            continue
        student = Student.objects.select_related("person_profile").get(id=sid)
        name = student.person_profile.display_name
        title = f"Low attendance: {name} is at {pct}%"
        body = f"{name}'s attendance this year is {pct}%, below the required {threshold}%."
        link = f"/attendance/students/{sid}"
        guardians = list(
            GuardianLink.objects.filter(student_id=sid, receives_notifications=True).select_related(
                "guardian__person_profile"
            )
        )
        in_app = [g.guardian.membership_id for g in guardians if g.guardian.membership_id]
        if section.class_teacher_id:
            in_app.append(section.class_teacher_id)
        notify.notify(
            in_app,
            kind="attendance.low",
            level="warning",
            title=title,
            body=body,
            link=link,
            source=("students.student", sid),
        )
        delivery: dict = {}
        external = [c for c in channels if c in ("email", "sms", "push")]
        if external and guardians:
            try:
                with transaction.atomic():
                    delivery = notify.deliver(
                        [g.guardian.person_profile for g in guardians],
                        external,
                        kind="attendance.low",
                        subject=title,
                        body=body,
                        link=link,
                        source=("students.student", sid),
                    )
            except QuotaExhausted as e:
                delivery = {"error": "quota_exhausted", "detail": str(e.detail)}
        AttendanceAlert.objects.create(
            student_id=sid, period_key=month, percentage=pct, threshold=threshold, delivery=delivery
        )
        audit.record(
            "attendance.alert",
            "students.student",
            sid,
            campus_id=campus,
            changes={"percentage": str(pct), "threshold": threshold},
        )
        sent += 1
    return sent
