"""Timetable v1: bell schedules, versioned timetables, clash detection and publication."""

from __future__ import annotations

from datetime import time

from django.db import IntegrityError, transaction
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import StateTransitionInvalid, ValidationFailed, VersionConflict

from .models import PeriodDefinition, PeriodTemplate, TimetableSlot, TimetableVersion

DAYS = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat", 7: "Sun"}


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


@transaction.atomic
def create_period_template(*, campus_id, name, periods: list[dict], working_days=(1, 2, 3, 4, 5)) -> PeriodTemplate:
    from yadunex.platform_core.tenancy.models import Campus

    if not Campus.objects.filter(id=campus_id).exists():
        raise _err("campus_id", "Not found", "not_found")
    if PeriodTemplate.objects.filter(campus_id=campus_id, name=name).exists():
        raise _err("name", "A bell schedule with this name exists on this campus", "unique")
    if not periods:
        raise _err("periods", "At least one period is required")
    days = sorted(set(working_days))
    if not days or any(d not in DAYS for d in days):
        raise _err("working_days", "Use ISO weekdays 1-7")
    ordered = sorted(periods, key=lambda p: p["start_time"])
    for a, b in zip(ordered, ordered[1:], strict=False):
        if b["start_time"] < a["end_time"]:
            raise _err("periods", f"{a['name']} and {b['name']} overlap")
    tpl = PeriodTemplate.objects.create(campus_id=campus_id, name=name, working_days=days)
    for i, p in enumerate(ordered, start=1):
        if p["end_time"] <= p["start_time"]:
            raise _err("periods", f"{p['name']} ends before it starts")
        PeriodDefinition.objects.create(
            template=tpl,
            sequence=i,
            name=p["name"],
            start_time=p["start_time"],
            end_time=p["end_time"],
            is_break=p.get("is_break", False),
        )
    audit.record(
        "timetable.template.create",
        "timetable.period_template",
        tpl.id,
        campus_id=campus_id,
        changes={"name": name, "periods": len(periods)},
    )
    return tpl


@transaction.atomic
def create_version(*, campus_id, academic_year_id, period_template_id, name, term_id=None) -> TimetableVersion:
    from yadunex.modules.academics.models import AcademicYear, Term

    year = AcademicYear.objects.filter(id=academic_year_id).first()
    if year is None:
        raise _err("academic_year_id", "Not found", "not_found")
    if year.campus_id and str(year.campus_id) != str(campus_id):
        raise _err("academic_year_id", "This academic year belongs to another campus")
    tpl = PeriodTemplate.objects.filter(id=period_template_id, campus_id=campus_id).first()
    if tpl is None:
        raise _err("period_template_id", "No such bell schedule on this campus", "not_found")
    term = None
    if term_id:
        term = Term.objects.filter(id=term_id, academic_year=year).first()
        if term is None:
            raise _err("term_id", "Not found in this academic year", "not_found")
    v = TimetableVersion.objects.create(
        campus_id=campus_id, academic_year=year, term=term, period_template=tpl, name=name
    )
    audit.record("timetable.version.create", "timetable.version", v.id, campus_id=campus_id, changes={"name": name})
    return v


@transaction.atomic
def copy_version(source: TimetableVersion, *, name: str) -> TimetableVersion:
    v = TimetableVersion.objects.create(
        campus_id=source.campus_id,
        academic_year=source.academic_year,
        term=source.term,
        period_template=source.period_template,
        name=name,
    )
    TimetableSlot.objects.bulk_create(
        [
            TimetableSlot(
                version=v,
                tenant_id=v.tenant_id,
                day_of_week=s.day_of_week,
                period_id=s.period_id,
                section_id=s.section_id,
                offering_id=s.offering_id,
                teacher_id=s.teacher_id,
                room_id=s.room_id,
            )
            for s in source.slots.all()
        ]
    )
    audit.record(
        "timetable.version.copy", "timetable.version", v.id, campus_id=v.campus_id, changes={"from": str(source.id)}
    )
    return v


def _overlaps(a_start: time, a_end: time, b_start: time, b_end: time) -> bool:
    return a_start < b_end and b_start < a_end


def active_range(version: TimetableVersion):
    """When a timetable runs: its term's dates if it is term-specific, otherwise its academic year's."""
    span = version.term or version.academic_year
    return span.start_date, span.end_date


def _external_teacher_clash(version: TimetableVersion, teacher_id, day: int, period: PeriodDefinition) -> str | None:
    """A teacher may work at several campuses (or in several concurrently published timetables): compare real
    clock times on the same weekday against every OTHER published timetable whose dates overlap this one's.
    Timetables this version would supersede on publish (same campus, year and term) are not competitors."""
    start, end = active_range(version)
    others = (
        TimetableSlot.objects.filter(
            teacher_id=teacher_id, day_of_week=day, version__status=TimetableVersion.Status.PUBLISHED
        )
        .exclude(version=version)
        .exclude(
            version__campus_id=version.campus_id,
            version__academic_year_id=version.academic_year_id,
            version__term_id=version.term_id,
        )
        .select_related("period", "version__term", "version__academic_year")
    )
    for s in others:
        o_start, o_end = active_range(s.version)
        if not (o_start <= end and start <= o_end):
            continue  # e.g. Term 1 vs Term 2: never run at the same time
        if _overlaps(period.start_time, period.end_time, s.period.start_time, s.period.end_time):
            where = "another campus" if s.version.campus_id != version.campus_id else "another published timetable"
            return f"also teaching at {where} ({s.version.name}, {s.period.start_time:%H:%M})"
    return None


@transaction.atomic
def save_slots(version: TimetableVersion, slots: list[dict], *, replace_section_ids: list | None = None) -> dict:
    """Upsert lessons in a DRAFT version. Validates every lesson, reports ALL conflicts at once and writes
    nothing if any exist. `replace_section_ids` clears those sections' grids first (grid editor save)."""
    from yadunex.modules.academics.models import Room, Section, SubjectOffering, TeachingAssignment

    if version.status != TimetableVersion.Status.DRAFT:
        raise StateTransitionInvalid("Only draft timetables can be edited; copy the published one into a new draft")
    periods = {p.id: p for p in version.period_template.periods.all()}
    days = set(version.period_template.working_days)
    if replace_section_ids:
        TimetableSlot.objects.filter(version=version, section_id__in=replace_section_ids).delete()
    conflicts: list[dict] = []
    staged: list[TimetableSlot] = []
    seen: dict[tuple, int] = {}
    for i, s in enumerate(slots):

        def bad(msg, i=i, s=s):
            conflicts.append(
                {"index": i, "day_of_week": s.get("day_of_week"), "period_id": str(s.get("period_id")), "message": msg}
            )

        day = s.get("day_of_week")
        period = periods.get(_uuid(s.get("period_id")))
        if day not in days:
            bad(f"{DAYS.get(day, day)} is not a working day")
            continue
        if period is None or period.is_break:
            bad("Unknown period or a break")
            continue
        section = Section.objects.filter(
            id=s.get("section_id"), campus_id=version.campus_id, academic_year_id=version.academic_year_id
        ).first()
        offering = SubjectOffering.objects.select_related("subject").filter(id=s.get("offering_id")).first()
        if section is None:
            bad("Section not found in this campus and academic year")
            continue
        if offering is None or offering.section_id != section.id:
            bad("This subject is not offered to the section")
            continue
        teacher_id = s.get("teacher_id")
        if teacher_id is None:
            ta = (
                TeachingAssignment.objects.filter(offering=offering, valid_to__isnull=True, role="primary").first()
                or TeachingAssignment.objects.filter(offering=offering, valid_to__isnull=True).first()
            )
            teacher_id = ta.membership_id if ta else None
        elif not TeachingAssignment.objects.filter(
            offering=offering, membership_id=teacher_id, valid_to__isnull=True
        ).exists():
            bad("This teacher is not assigned to the subject")
            continue
        room_id = s.get("room_id") or section.default_room_id
        if room_id and not Room.objects.filter(id=room_id, campus_id=version.campus_id).exists():
            bad("Room not found on this campus")
            continue
        for kind, key in (("section", section.id), ("teacher", teacher_id), ("room", room_id)):
            if key is None:
                continue
            k = (kind, day, period.id, str(key))
            if k in seen:
                bad(f"{kind.capitalize()} double-booked with lesson #{seen[k] + 1} in this request")
            seen[k] = i
            existing = (
                TimetableSlot.objects.filter(version=version, day_of_week=day, period=period, **{f"{kind}_id": key})
                .exclude(section_id=section.id)
                .select_related("section")
                .first()
            )
            if existing is not None:
                bad(f"{kind.capitalize()} already booked in {DAYS[day]} {period.name} ({existing.section.name})")
        if teacher_id and (msg := _external_teacher_clash(version, teacher_id, day, period)):
            bad(f"Teacher {msg}")
        staged.append(
            TimetableSlot(
                version=version,
                tenant_id=version.tenant_id,
                day_of_week=day,
                period=period,
                section=section,
                offering=offering,
                teacher_id=teacher_id,
                room_id=room_id,
            )
        )
    if conflicts:
        raise VersionConflict("The timetable has clashes; nothing was saved.", meta={"conflicts": conflicts})
    for slot in staged:
        TimetableSlot.objects.filter(
            version=version, day_of_week=slot.day_of_week, period=slot.period, section=slot.section
        ).delete()
    try:
        with transaction.atomic():
            TimetableSlot.objects.bulk_create(staged)
    except IntegrityError:  # concurrent editor won the race: the database constraints still hold
        raise VersionConflict("Someone else changed this timetable; reload and try again.") from None
    audit.record(
        "timetable.slots.save",
        "timetable.version",
        version.id,
        campus_id=version.campus_id,
        changes={"lessons": len(staged)},
    )
    return {"saved": len(staged)}


def _uuid(v):
    import uuid

    try:
        return uuid.UUID(str(v))
    except (TypeError, ValueError):
        return None


@transaction.atomic
def publish(version: TimetableVersion) -> TimetableVersion:
    version = TimetableVersion.objects.select_for_update().get(pk=version.pk)
    if version.status != TimetableVersion.Status.DRAFT:
        raise StateTransitionInvalid("Only drafts can be published")
    if not version.slots.exists():
        raise ValidationFailed("An empty timetable cannot be published")
    # Re-check cross-campus teacher clashes at publication time (other timetables may have changed).
    clashes = []
    for s in version.slots.select_related("period").exclude(teacher__isnull=True):
        if msg := _external_teacher_clash(version, s.teacher_id, s.day_of_week, s.period):
            clashes.append({"day_of_week": s.day_of_week, "period_id": str(s.period_id), "message": f"Teacher {msg}"})
    if clashes:
        raise VersionConflict("Teacher clashes with another campus", meta={"conflicts": clashes})
    old = TimetableVersion.objects.filter(
        campus_id=version.campus_id,
        academic_year_id=version.academic_year_id,
        term_id=version.term_id,
        status=TimetableVersion.Status.PUBLISHED,
    )
    superseded = [str(o.id) for o in old]
    old.update(status=TimetableVersion.Status.SUPERSEDED)
    version.status = TimetableVersion.Status.PUBLISHED
    version.published_at = timezone.now()
    version.save()
    audit.record(
        "timetable.version.publish",
        "timetable.version",
        version.id,
        campus_id=version.campus_id,
        changes={"superseded": superseded},
    )
    return version


def grid(version: TimetableVersion, *, section_id=None, teacher_id=None, room_id=None) -> list[dict]:
    qs = version.slots.select_related("period", "offering__subject", "section", "room")
    if section_id:
        qs = qs.filter(section_id=section_id)
    if teacher_id:
        qs = qs.filter(teacher_id=teacher_id)
    if room_id:
        qs = qs.filter(room_id=room_id)
    return [
        {
            "id": str(s.id),
            "day_of_week": s.day_of_week,
            "period_id": str(s.period_id),
            "period": s.period.name,
            "start_time": s.period.start_time.strftime("%H:%M"),
            "end_time": s.period.end_time.strftime("%H:%M"),
            "section_id": str(s.section_id),
            "section": s.section.name,
            "offering_id": str(s.offering_id),
            "subject": s.offering.subject.name,
            "subject_code": s.offering.subject.code,
            "teacher_id": str(s.teacher_id) if s.teacher_id else None,
            "room_id": str(s.room_id) if s.room_id else None,
            "room": s.room.code if s.room else None,
        }
        for s in qs.order_by("day_of_week", "period__sequence")
    ]
