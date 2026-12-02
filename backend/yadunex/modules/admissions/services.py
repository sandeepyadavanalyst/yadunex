"""Admission cycles and the application workflow:

    submitted → under_review → offered → accepted → enrolled      (rejected / withdrawn from any open state)

Enrolling creates the student (with guardians, shared between siblings), enrolls them in the offered section and
can send guardians a login invitation — admission to enrollment in one transaction.
"""

from __future__ import annotations

from datetime import date

from django.db import transaction
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import (
    GuardianMatchUnconfirmed,
    NotFoundError,
    StateTransitionInvalid,
    ValidationFailed,
)

from .models import AdmissionCycle, Application

FIELD_TYPES = ("text", "number", "date", "boolean", "choice")
S = Application.Status
TRANSITIONS = {
    "review": ({S.SUBMITTED}, S.UNDER_REVIEW),
    "offer": ({S.SUBMITTED, S.UNDER_REVIEW}, S.OFFERED),
    "accept": ({S.OFFERED}, S.ACCEPTED),
    "reject": ({S.SUBMITTED, S.UNDER_REVIEW, S.OFFERED}, S.REJECTED),
    "withdraw": ({S.SUBMITTED, S.UNDER_REVIEW, S.OFFERED, S.ACCEPTED}, S.WITHDRAWN),
}


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def _validate_fields(fields: list) -> list:
    keys = set()
    for f in fields:
        if not isinstance(f, dict) or not f.get("key") or not f.get("label"):
            raise _err("form_fields", "Every question needs a key and a label")
        if f.get("type", "text") not in FIELD_TYPES:
            raise _err("form_fields", f"Question type must be one of {', '.join(FIELD_TYPES)}")
        if f["key"] in keys:
            raise _err("form_fields", f"Duplicate question key '{f['key']}'")
        keys.add(f["key"])
    return fields


@transaction.atomic
def create_cycle(
    *, name, academic_year_id, opens_on, closes_on, program_level_ids, campus_id=None, form_fields=(), public=True
) -> AdmissionCycle:
    from yadunex.modules.academics.models import AcademicYear, ProgramLevel
    from yadunex.platform_core.tenancy.models import Campus

    year = AcademicYear.objects.filter(id=academic_year_id).first()
    if year is None:
        raise _err("academic_year_id", "Not found", "not_found")
    if campus_id and not Campus.objects.filter(id=campus_id).exists():
        raise _err("campus_id", "Not found", "not_found")
    if closes_on < opens_on:
        raise _err("closes_on", "Must be on or after the opening date")
    ids = [str(i) for i in program_level_ids]
    if not ids or ProgramLevel.objects.filter(id__in=ids).count() != len(set(ids)):
        raise _err("program_level_ids", "Choose at least one valid level")
    cycle = AdmissionCycle.objects.create(
        name=name,
        academic_year=year,
        campus_id=campus_id,
        opens_on=opens_on,
        closes_on=closes_on,
        program_level_ids=ids,
        form_fields=_validate_fields(list(form_fields)),
        public=public,
    )
    audit.record(
        "admissions.cycle.create",
        "admissions.cycle",
        cycle.id,
        campus_id=campus_id,
        changes={"name": name, "levels": len(ids)},
    )
    return cycle


@transaction.atomic
def set_cycle_status(cycle: AdmissionCycle, status: str) -> AdmissionCycle:
    if status not in AdmissionCycle.Status.values:
        raise _err("status", "Invalid status")
    old = cycle.status
    cycle.status = status
    cycle.save(update_fields=["status", "updated_at"])
    audit.record("admissions.cycle.status", "admissions.cycle", cycle.id, changes={"status": [old, status]})
    return cycle


def is_accepting(cycle: AdmissionCycle, today: date | None = None) -> bool:
    today = today or timezone.localdate()
    return cycle.status == AdmissionCycle.Status.OPEN and cycle.opens_on <= today <= cycle.closes_on


def _clean_form(cycle: AdmissionCycle, data: dict) -> dict:
    spec = {f["key"]: f for f in cycle.form_fields}
    unknown = set(data) - set(spec)
    if unknown:
        raise _err("form_data", f"Unknown fields: {', '.join(sorted(unknown))}")
    missing = [f["label"] for k, f in spec.items() if f.get("required") and data.get(k) in (None, "")]
    if missing:
        raise _err("form_data", f"Required: {', '.join(missing)}", "required")
    for k, v in data.items():
        t, opts = spec[k].get("type", "text"), spec[k].get("options") or []
        if t == "choice" and opts and v not in opts:
            raise _err(f"form_data.{k}", f"Choose one of: {', '.join(opts)}")
        if t == "number" and not isinstance(v, (int, float)):
            raise _err(f"form_data.{k}", "Must be a number")
        if isinstance(v, str) and len(v) > 2000:
            raise _err(f"form_data.{k}", "Too long")
    return data


@transaction.atomic
def submit(
    cycle: AdmissionCycle,
    *,
    program_level_id,
    campus_id=None,
    first_name,
    last_name="",
    date_of_birth=None,
    gender="",
    email="",
    phone="",
    guardians=(),
    form_data=None,
    source="public",
    ip=None,
) -> Application:
    from yadunex.platform_core.numbering.services import next_number
    from yadunex.platform_core.tenancy.models import Campus

    if source == "public" and not (cycle.public and is_accepting(cycle)):
        raise StateTransitionInvalid("This admission cycle is not accepting applications")
    if str(program_level_id) not in cycle.program_level_ids:
        raise _err("program_level_id", "This level is not offered in this admission cycle")
    campus_id = cycle.campus_id or campus_id
    campus = Campus.objects.filter(id=campus_id).exclude(status="archived").first() if campus_id else None
    if campus is None:
        raise _err("campus_id", "Choose a campus", "required")
    if not guardians and not email:
        raise _err("guardians", "Provide at least one guardian or a contact email", "required")
    app = Application.objects.create(
        cycle=cycle,
        campus=campus,
        program_level_id=program_level_id,
        application_no=next_number("application_no"),
        first_name=first_name,
        last_name=last_name,
        date_of_birth=date_of_birth,
        gender=gender,
        email=email,
        phone=phone,
        guardians=list(guardians),
        form_data=_clean_form(cycle, form_data or {}),
        source=source,
        submitted_ip=ip,
    )
    audit.record(
        "admissions.application.submit",
        "admissions.application",
        app.id,
        campus_id=campus.id,
        actor_type="user" if source == "staff" else "public",
        changes={"application_no": app.application_no, "source": source},
    )
    if source == "public":
        from yadunex.platform_core.notify import services as notify

        from .api import app_target

        app = Application.objects.select_related("program_level__program__org_unit").get(pk=app.pk)
        notify.notify_holders(
            "admissions.application.update",
            app_target(app),
            kind="admissions.application.submitted",
            level="action",
            title=f"New application: {first_name} {last_name}".strip(),
            body=f"{app.application_no} · {app.program_level.name} · {cycle.name}",
            link="/admissions",
            source=("admissions.application", app.id),
        )
    return app


@transaction.atomic
def transition(app: Application, action: str, *, decided_by, note: str = "", section_id=None) -> Application:
    from yadunex.modules.academics.models import Section

    allowed, target = TRANSITIONS[action]
    app = Application.objects.select_for_update().get(pk=app.pk)
    if app.status not in allowed:
        raise StateTransitionInvalid(f"Cannot {action} an application that is {app.status.replace('_', ' ')}")
    if action == "offer":
        section = Section.objects.filter(id=section_id).first()
        if section is None:
            raise _err("section_id", "Choose the section the seat is offered in", "required")
        if (
            section.program_level_id != app.program_level_id
            or section.campus_id != app.campus_id
            or section.academic_year_id != app.cycle.academic_year_id
        ):
            raise _err("section_id", "The section must match the applied level, campus and academic year")
        app.offered_section = section
    if action == "reject" and not note.strip():
        raise _err("note", "Give a reason for the rejection", "required")
    old = app.status
    app.status = target
    app.decision_note = note or app.decision_note
    app.decided_by_id = decided_by
    app.save()
    audit.record(
        f"admissions.application.{action}",
        "admissions.application",
        app.id,
        campus_id=app.campus_id,
        changes={"status": [old, target]},
        context={"note": note} if note else {},
    )
    return app


@transaction.atomic
def enroll(
    app: Application, *, decided_by, invite_guardians: bool = True, confirm_guardian_ids=()
) -> tuple[Application, list]:
    """Create the student from the application and enroll them in the offered section.

    Guardians are matched to existing guardians by email so siblings share one record. The email on
    an application is typed by the applicant, though, and linking grants the existing guardian access
    to the new child, so every such match must be confirmed by staff (`confirm_guardian_ids`).
    """
    from yadunex.modules.students import services as students

    app = Application.objects.select_for_update().get(pk=app.pk)
    if app.status not in (S.OFFERED, S.ACCEPTED):
        raise StateTransitionInvalid("Only offered or accepted applications can be enrolled")
    if app.offered_section_id is None:
        raise StateTransitionInvalid("No section was offered")
    guardians = [
        {
            "first_name": g.get("first_name", ""),
            "last_name": g.get("last_name", ""),
            "email": g.get("email", ""),
            "phone": g.get("phone", ""),
            "relationship": g.get("relationship") or "other",
        }
        for g in app.guardians
        if g.get("first_name")
    ]
    confirmed = {str(x) for x in confirm_guardian_ids or ()}
    unconfirmed = []
    for g in guardians:
        existing = students.find_guardian(g["email"])
        if existing is not None and str(existing.id) not in confirmed:
            unconfirmed.append(
                {
                    "guardian_id": str(existing.id),
                    "email": existing.person_profile.email,
                    "existing_name": existing.person_profile.display_name,
                    "applicant_entered_name": f"{g['first_name']} {g['last_name']}".strip(),
                    "linked_students": existing.links.count(),
                }
            )
    if unconfirmed:
        raise GuardianMatchUnconfirmed(
            "A guardian on this application has the same email as an existing guardian. Linking gives that "
            "guardian access to this student. Confirm the match, or correct the application.",
            meta={"matches": unconfirmed},
        )
    student = students.create_student(
        first_name=app.first_name,
        last_name=app.last_name,
        campus_id=app.campus_id,
        date_of_birth=app.date_of_birth,
        gender=app.gender,
        email=app.email,
        phone=app.phone,
        section_id=app.offered_section_id,
        guardians=guardians,
        source=f"admission:{app.application_no}",
    )
    invitations = []
    if invite_guardians:
        for link in student.guardian_links.select_related("guardian__person_profile"):
            g = link.guardian
            if g.membership_id is None and g.person_profile.email:
                _, raw = students.invite_login(g, kind="guardian", invited_by=decided_by)
                invitations.append((g.person_profile.email, raw))
    old = app.status
    app.status = S.ENROLLED
    app.student = student
    app.decided_by_id = decided_by
    app.save()
    audit.record(
        "admissions.application.enroll",
        "admissions.application",
        app.id,
        campus_id=app.campus_id,
        changes={"status": [old, S.ENROLLED], "student": str(student.id), "admission_no": student.admission_no},
    )
    return app, invitations


def public_institute(slug: str):
    """Resolve a PUBLIC admission page's institute. The tenant context then comes from the server, never the
    request body. Unknown, inactive or read-only institutes are simply not found."""
    from yadunex.platform_core.modules import services as modules
    from yadunex.platform_core.tenancy.models import Institute

    inst = Institute.objects.filter(slug=slug.lower(), status__in=["active", "trialing"]).first()
    if inst is None:
        raise NotFoundError()
    from yadunex.platform_core.common.context import tenant_context

    with tenant_context(inst.id):
        if not modules.is_enabled("admissions"):
            raise NotFoundError()
    return inst
