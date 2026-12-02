"""Academic structure services. Every mutation validates tenant-scoped references (another tenant's ids are
simply "not found") and writes the audit trail."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import DependencyConflict, NotFoundError, ValidationFailed

from .models import (
    AcademicYear,
    CalendarEvent,
    Program,
    ProgramLevel,
    Room,
    Section,
    Subject,
    SubjectOffering,
    TeachingAssignment,
    Term,
)


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def _get(model, pk, field):
    if pk is None:
        return None
    obj = model.objects.filter(id=pk).first()
    if obj is None:
        raise _err(field, "Not found", "not_found")
    return obj


# --- academic years -------------------------------------------------------------------------------
@transaction.atomic
def create_year(*, label, start_date, end_date, campus_id=None, terms=()) -> AcademicYear:
    from yadunex.platform_core.tenancy.models import Campus

    if campus_id and not Campus.objects.filter(id=campus_id).exists():
        raise _err("campus_id", "Not found", "not_found")
    if end_date <= start_date:
        raise _err("end_date", "Must be after the start date")
    if AcademicYear.objects.filter(campus_id=campus_id, label=label).exists():
        raise _err("label", "An academic year with this label exists", "unique")
    year = AcademicYear.objects.create(label=label, start_date=start_date, end_date=end_date, campus_id=campus_id)
    for i, t in enumerate(terms, start=1):
        add_term(year, name=t["name"], start_date=t["start_date"], end_date=t["end_date"], sequence=i)
    audit.record(
        "academics.year.create", "academics.academic_year", year.id, campus_id=campus_id, changes={"label": label}
    )
    return year


@transaction.atomic
def add_term(year: AcademicYear, *, name, start_date, end_date, sequence=None) -> Term:
    if not (year.start_date <= start_date < end_date <= year.end_date):
        raise _err("start_date", f"Term dates must fall within {year.start_date} – {year.end_date}")
    # Dates are inclusive everywhere (a term ending on the 30th includes the 30th).
    overlap = year.terms.filter(start_date__lte=end_date, end_date__gte=start_date).first()
    if overlap:
        raise _err("start_date", f"Overlaps {overlap.name}")
    sequence = sequence or (year.terms.count() + 1)
    return Term.objects.create(
        academic_year=year, name=name, sequence=sequence, start_date=start_date, end_date=end_date
    )


@transaction.atomic
def set_current_year(year: AcademicYear) -> AcademicYear:
    """Exactly one current year per campus scope (DB-enforced); the previous one is closed."""
    previous = AcademicYear.objects.filter(campus_id=year.campus_id, status=AcademicYear.Status.CURRENT).exclude(
        id=year.id
    )
    for p in previous:
        p.status = AcademicYear.Status.CLOSED
        p.save(update_fields=["status", "updated_at"])
    year.status = AcademicYear.Status.CURRENT
    year.save(update_fields=["status", "updated_at"])
    audit.record(
        "academics.year.current",
        "academics.academic_year",
        year.id,
        campus_id=year.campus_id,
        changes={"closed": [str(p.id) for p in previous]},
    )
    return year


def current_year(campus_id=None) -> AcademicYear | None:
    return (
        AcademicYear.objects.filter(campus_id=campus_id, status="current").first()
        or AcademicYear.objects.filter(campus__isnull=True, status="current").first()
    )


# --- programs & subjects ---------------------------------------------------------------------------
@transaction.atomic
def create_program(
    *, org_unit_id, code, name, program_type, structure, duration_levels, level_names=None, total_credits=None
) -> Program:
    from yadunex.modules.department.models import OrgUnit

    unit = _get(OrgUnit, org_unit_id, "org_unit_id")
    if Program.objects.filter(code=code).exists():
        raise _err("code", "A program with this code exists", "unique")
    if not 1 <= duration_levels <= 30:
        raise _err("duration_levels", "Between 1 and 30")
    program = Program.objects.create(
        org_unit=unit,
        code=code,
        name=name,
        program_type=program_type,
        structure=structure,
        duration_levels=duration_levels,
        total_credits=total_credits,
    )
    names = list(level_names or [])
    default = {"semester": "Semester", "trimester": "Trimester", "modular": "Module"}.get(structure, "Level")
    for i in range(1, duration_levels + 1):
        ProgramLevel.objects.create(
            program=program, sequence=i, name=names[i - 1] if i <= len(names) else f"{default} {i}"
        )
    audit.record(
        "academics.program.create",
        "academics.program",
        program.id,
        changes={"code": code, "name": name, "levels": duration_levels},
    )
    return program


@transaction.atomic
def create_subject(*, code, name, subject_type="theory", credits=None, org_unit_id=None) -> Subject:
    from yadunex.modules.department.models import OrgUnit

    unit = _get(OrgUnit, org_unit_id, "org_unit_id")
    if Subject.objects.filter(code=code).exists():
        raise _err("code", "A subject with this code exists", "unique")
    subject = Subject.objects.create(code=code, name=name, subject_type=subject_type, credits=credits, org_unit=unit)
    audit.record("academics.subject.create", "academics.subject", subject.id, changes={"code": code, "name": name})
    return subject


# --- rooms ----------------------------------------------------------------------------------------
@transaction.atomic
def create_room(*, campus_id, code, name, capacity=0, room_type="classroom") -> Room:
    from yadunex.platform_core.tenancy.models import Campus

    if not Campus.objects.filter(id=campus_id).exists():
        raise _err("campus_id", "Not found", "not_found")
    if Room.objects.filter(campus_id=campus_id, code=code).exists():
        raise _err("code", "A room with this code exists on this campus", "unique")
    room = Room.objects.create(campus_id=campus_id, code=code, name=name, capacity=capacity, room_type=room_type)
    audit.record("academics.room.create", "academics.room", room.id, campus_id=campus_id, changes={"code": code})
    return room


# --- sections & offerings --------------------------------------------------------------------------
def _teacher(membership_id, field):
    from yadunex.platform_core.tenancy.models import Membership

    m = _get(Membership, membership_id, field)
    if m is not None and (m.status != "active" or m.member_type not in ("faculty", "staff")):
        raise _err(field, "Must be an active faculty or staff member")
    return m


@transaction.atomic
def create_section(
    *, campus_id, academic_year_id, program_level_id, name, capacity=40, class_teacher_id=None, default_room_id=None
) -> Section:
    from yadunex.platform_core.tenancy.models import Campus

    if not Campus.objects.filter(id=campus_id).exists():
        raise _err("campus_id", "Not found", "not_found")
    year = _get(AcademicYear, academic_year_id, "academic_year_id")
    if year.campus_id and year.campus_id != campus_id:
        raise _err("academic_year_id", "This academic year belongs to another campus")
    if year.status == AcademicYear.Status.CLOSED:
        raise _err("academic_year_id", "This academic year is closed")
    level = _get(ProgramLevel, program_level_id, "program_level_id")
    room = _get(Room, default_room_id, "default_room_id")
    if room is not None and room.campus_id != campus_id:
        raise _err("default_room_id", "Room is on another campus")
    teacher = _teacher(class_teacher_id, "class_teacher_id")
    if Section.objects.filter(campus_id=campus_id, academic_year=year, program_level=level, name=name).exists():
        raise _err("name", "This section already exists", "unique")
    section = Section.objects.create(
        campus_id=campus_id,
        academic_year=year,
        program_level=level,
        name=name,
        capacity=capacity,
        class_teacher=teacher,
        default_room=room,
    )
    audit.record(
        "academics.section.create",
        "academics.section",
        section.id,
        campus_id=campus_id,
        changes={"name": name, "level": str(level.id), "year": year.label},
    )
    if teacher:
        sync_derived_assignments(teacher)
    return section


@transaction.atomic
def update_section(section: Section, **fields) -> Section:
    before = {
        "name": section.name,
        "capacity": section.capacity,
        "class_teacher": str(section.class_teacher_id or ""),
        "default_room": str(section.default_room_id or ""),
    }
    old_teacher = section.class_teacher
    if "name" in fields:
        section.name = fields["name"]
    if "capacity" in fields:
        section.capacity = fields["capacity"]
    if "class_teacher_id" in fields:
        section.class_teacher = _teacher(fields["class_teacher_id"], "class_teacher_id")
    if "default_room_id" in fields:
        room = _get(Room, fields["default_room_id"], "default_room_id")
        if room is not None and room.campus_id != section.campus_id:
            raise _err("default_room_id", "Room is on another campus")
        section.default_room = room
    section.save()
    audit.record(
        "academics.section.update",
        "academics.section",
        section.id,
        campus_id=section.campus_id,
        changes=audit.diff(
            before,
            {
                "name": section.name,
                "capacity": section.capacity,
                "class_teacher": str(section.class_teacher_id or ""),
                "default_room": str(section.default_room_id or ""),
            },
        ),
    )
    for m in {old_teacher, section.class_teacher} - {None}:
        sync_derived_assignments(m)
    return section


@transaction.atomic
def add_offering(section: Section, *, subject_id, term_id=None, weekly_periods=0) -> SubjectOffering:
    subject = _get(Subject, subject_id, "subject_id")
    term = _get(Term, term_id, "term_id")
    if term is not None and term.academic_year_id != section.academic_year_id:
        raise _err("term_id", "Term belongs to another academic year")
    if SubjectOffering.objects.filter(section=section, subject=subject, term=term).exists():
        raise _err("subject_id", "This subject is already offered to the section", "unique")
    offering = SubjectOffering.objects.create(
        campus_id=section.campus_id, section=section, subject=subject, term=term, weekly_periods=weekly_periods
    )
    audit.record(
        "academics.offering.create",
        "academics.subject_offering",
        offering.id,
        campus_id=section.campus_id,
        changes={"section": str(section.id), "subject": subject.code},
    )
    return offering


@transaction.atomic
def remove_offering(offering: SubjectOffering) -> None:
    if offering.teaching.filter(valid_to__isnull=True).exists():
        raise DependencyConflict("Unassign the teachers first")
    if offering.teaching.exists():
        raise DependencyConflict("This subject has teaching history and cannot be removed")
    from django.apps import apps

    if apps.is_installed("yadunex.modules.timetable"):
        Slot = apps.get_model("timetable", "TimetableSlot")
        if Slot.objects.filter(offering=offering).exists():
            raise DependencyConflict("This subject is scheduled in a timetable")
    audit.record("academics.offering.delete", "academics.subject_offering", offering.id, campus_id=offering.campus_id)
    offering.delete()


@transaction.atomic
def assign_teacher(offering: SubjectOffering, *, membership_id, role="primary") -> TeachingAssignment:
    teacher = _teacher(membership_id, "membership_id")
    if TeachingAssignment.objects.filter(offering=offering, membership=teacher, valid_to__isnull=True).exists():
        raise _err("membership_id", "Already teaching this subject", "unique")
    ta = TeachingAssignment.objects.create(offering=offering, membership=teacher, role=role)
    audit.record(
        "academics.teaching.assign",
        "academics.teaching_assignment",
        ta.id,
        campus_id=offering.campus_id,
        changes={"offering": str(offering.id), "membership": str(teacher.id), "role": role},
    )
    sync_derived_assignments(teacher)
    return ta


@transaction.atomic
def end_teaching(ta: TeachingAssignment) -> TeachingAssignment:
    if ta.valid_to is None:
        ta.valid_to = timezone.now()
        ta.save(update_fields=["valid_to", "updated_at"])
        audit.record("academics.teaching.end", "academics.teaching_assignment", ta.id, campus_id=ta.offering.campus_id)
        sync_derived_assignments(ta.membership)
    return ta


def sync_derived_assignments(membership) -> None:
    """Teachers automatically get the configured teacher role at exactly the scopes they teach
    (docs/05 §3 "Auto-derived assignments"): subject offerings they teach and sections they class-teach."""
    from yadunex.platform_core.configuration import services as config
    from yadunex.platform_core.rbac import services as rbac
    from yadunex.platform_core.rbac.models import Role, RoleAssignment

    role = Role.objects.filter(code=config.get("academics.teacher_role_code"), status="active").first()
    if role is None:
        return
    desired = {
        ("subject_offering", str(oid))
        for oid in TeachingAssignment.objects.filter(membership=membership, valid_to__isnull=True).values_list(
            "offering_id", flat=True
        )
    }
    desired |= {
        ("section", str(sid)) for sid in Section.objects.filter(class_teacher=membership).values_list("id", flat=True)
    }
    current = {
        (a.scope_type, str(a.scope_id)): a
        for a in RoleAssignment.objects.filter(
            membership=membership, source="derived", valid_to__isnull=True
        ).select_related("role")
    }
    for key, a in current.items():
        if key not in desired or a.role_id != role.id:
            rbac.end_assignment(a, actor=None)
    for scope_type, scope_id in desired - {k for k, a in current.items() if a.role_id == role.id}:
        rbac.assign_role(
            membership=membership, role=role, scope_type=scope_type, scope_id=scope_id, actor=None, source="derived"
        )


# --- calendar --------------------------------------------------------------------------------------
@transaction.atomic
def create_event(*, academic_year_id, title, event_type, start_date, end_date, campus_id=None, description=""):
    year = _get(AcademicYear, academic_year_id, "academic_year_id")
    if not (year.start_date <= start_date <= end_date <= year.end_date):
        raise _err("start_date", f"Dates must fall within {year.label}")
    if year.campus_id and campus_id and year.campus_id != campus_id:
        raise _err("campus_id", "Year belongs to another campus")
    ev = CalendarEvent.objects.create(
        academic_year=year,
        title=title,
        event_type=event_type,
        start_date=start_date,
        end_date=end_date,
        campus_id=campus_id or year.campus_id,
        description=description,
    )
    audit.record(
        "academics.calendar.create",
        "academics.calendar_event",
        ev.id,
        campus_id=ev.campus_id,
        changes={"title": title, "type": event_type},
    )
    return ev


def is_holiday(day, campus_id) -> bool:
    from django.db.models import Q

    return CalendarEvent.objects.filter(
        Q(campus_id=campus_id) | Q(campus__isnull=True),
        event_type__in=["holiday", "term_break"],
        start_date__lte=day,
        end_date__gte=day,
    ).exists()


def get(model, pk):
    obj = model.objects.filter(id=pk).first()
    if obj is None:
        raise NotFoundError()
    return obj
