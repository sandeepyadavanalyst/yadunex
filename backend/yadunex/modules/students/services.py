"""Student lifecycle: creation (with guardians), enrollment, logins, transfers, promotion, withdrawal, import."""

from __future__ import annotations

from datetime import date

from django.db import transaction
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import DependencyConflict, StateTransitionInvalid, ValidationFailed

from . import scoping
from .models import Enrollment, Guardian, GuardianLink, Student, StudentTransfer


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def _bump():
    from yadunex.platform_core.rbac.services import bump_rbac_version

    bump_rbac_version()  # relationship scopes (self / linked) changed


def _validate_custom_fields(values: dict) -> dict:
    from yadunex.platform_core.configuration import services as config

    spec = {f["key"]: f for f in config.get("students.custom_fields")}
    unknown = set(values) - set(spec)
    if unknown:
        raise _err("custom_fields", f"Unknown fields: {', '.join(sorted(unknown))}")
    missing = [k for k, f in spec.items() if f.get("required") and not values.get(k)]
    if missing:
        raise _err("custom_fields", f"Required: {', '.join(missing)}", "required")
    return values


# --- creation --------------------------------------------------------------------------------------
@transaction.atomic
def create_student(
    *,
    first_name,
    last_name="",
    campus_id,
    admission_date=None,
    date_of_birth=None,
    gender="",
    email="",
    phone="",
    section_id=None,
    custom_fields=None,
    guardians=(),
    admission_no=None,
    source="manual",
) -> Student:
    from yadunex.platform_core.billing import entitlements
    from yadunex.platform_core.numbering.services import next_number
    from yadunex.platform_core.tenancy.models import Campus, PersonProfile

    campus = Campus.objects.filter(id=campus_id).exclude(status="archived").first()
    if campus is None:
        raise _err("campus_id", "Campus not found", "not_found")
    entitlements.enforce_limit("limit:max_students")
    custom = _validate_custom_fields(custom_fields or {})
    if admission_no and Student.objects.filter(admission_no=admission_no).exists():
        raise _err("admission_no", "Admission number already in use", "unique")
    profile = PersonProfile.objects.create(
        first_name=first_name,
        last_name=last_name,
        email=email or "",
        phone=phone or "",
        date_of_birth=date_of_birth,
        custom_fields={"gender": gender} if gender else {},
    )
    student = Student.objects.create(
        person_profile=profile,
        home_campus=campus,
        admission_date=admission_date or timezone.localdate(),
        admission_no=admission_no or next_number("admission_no", campus=campus),
        custom_fields=custom,
    )
    audit.record(
        "students.create",
        "students.student",
        student.id,
        campus_id=campus.id,
        changes={"admission_no": student.admission_no, "source": source},
    )
    for g in guardians:
        add_guardian(student, **g)
    if section_id:
        enroll(student, section_id=section_id)
    return student


def find_guardian(email: str) -> Guardian | None:
    if not email:
        return None
    return Guardian.objects.filter(person_profile__email__iexact=email.strip()).first()


@transaction.atomic
def add_guardian(
    student: Student,
    *,
    first_name,
    last_name="",
    email="",
    phone="",
    relationship="other",
    is_primary=False,
    occupation="",
    can_pay_fees=True,
    can_view_results=True,
    can_pickup=True,
    receives_notifications=True,
) -> GuardianLink:
    """Link a guardian; an existing guardian with the same email is REUSED, so siblings share one guardian."""
    from yadunex.platform_core.tenancy.models import PersonProfile

    guardian = find_guardian(email)
    if guardian is None:
        profile = PersonProfile.objects.create(
            first_name=first_name, last_name=last_name, email=(email or "").strip().lower(), phone=phone or ""
        )
        guardian = Guardian.objects.create(person_profile=profile, occupation=occupation)
    if GuardianLink.objects.filter(student=student, guardian=guardian).exists():
        raise _err("email", "This guardian is already linked to the student", "unique")
    if is_primary:
        GuardianLink.objects.filter(student=student, is_primary=True).update(is_primary=False)
    elif not student.guardian_links.exists():
        is_primary = True  # the first guardian is the primary contact
    link = GuardianLink.objects.create(
        student=student,
        guardian=guardian,
        relationship=relationship,
        is_primary=is_primary,
        can_pay_fees=can_pay_fees,
        can_view_results=can_view_results,
        can_pickup=can_pickup,
        receives_notifications=receives_notifications,
    )
    audit.record(
        "students.guardian.link",
        "students.guardian_link",
        link.id,
        campus_id=student.home_campus_id,
        changes={"student": str(student.id), "guardian": str(guardian.id), "relationship": relationship},
    )
    _bump()
    return link


@transaction.atomic
def update_link(link: GuardianLink, **fields) -> GuardianLink:
    allowed = ("relationship", "is_primary", "can_pay_fees", "can_view_results", "can_pickup", "receives_notifications")
    before = {f: getattr(link, f) for f in allowed}
    if fields.get("is_primary"):
        GuardianLink.objects.filter(student_id=link.student_id, is_primary=True).exclude(id=link.id).update(
            is_primary=False
        )
    for f in allowed:
        if f in fields:
            setattr(link, f, fields[f])
    link.save()
    audit.record(
        "students.guardian.update",
        "students.guardian_link",
        link.id,
        changes=audit.diff(before, {f: getattr(link, f) for f in allowed}),
    )
    return link


@transaction.atomic
def remove_link(link: GuardianLink) -> None:
    audit.record(
        "students.guardian.unlink",
        "students.guardian_link",
        link.id,
        changes={"student": str(link.student_id), "guardian": str(link.guardian_id)},
    )
    link.delete()
    _bump()


# --- enrollment ------------------------------------------------------------------------------------
def _next_roll(section) -> str:
    taken = {e.roll_no for e in Enrollment.objects.filter(section=section) if e.roll_no.isdigit()}
    n = 1
    while str(n) in taken:
        n += 1
    return str(n)


@transaction.atomic
def enroll(
    student: Student, *, section_id, roll_no=None, previous: Enrollment | None = None, start_date: date | None = None
) -> Enrollment:
    from yadunex.modules.academics.models import Section

    # Row lock: concurrent enrollments into the same section serialise, so capacity can't be overrun.
    section = (
        Section.objects.select_for_update(of=("self",)).select_related("academic_year").filter(id=section_id).first()
    )
    if section is None:
        raise _err("section_id", "Section not found", "not_found")
    if section.academic_year.status == "closed":
        raise _err("section_id", "This section's academic year is closed")
    if student.status != Student.Status.ACTIVE:
        raise StateTransitionInvalid(f"Student is {student.status}")
    if Enrollment.objects.filter(student=student, academic_year=section.academic_year, status="active").exists():
        raise _err("section_id", "The student is already enrolled for this academic year", "unique")
    active = Enrollment.objects.filter(section=section, status="active").count()
    if section.capacity and active >= section.capacity:
        raise _err("section_id", f"{section.name} is full ({section.capacity})", "capacity")
    if roll_no and Enrollment.objects.filter(section=section, roll_no=roll_no, status="active").exists():
        raise _err("roll_no", "Roll number already used in this section", "unique")
    e = Enrollment.objects.create(
        student=student,
        campus_id=section.campus_id,
        academic_year=section.academic_year,
        section=section,
        roll_no=roll_no or _next_roll(section),
        previous=previous,
        start_date=start_date or max(timezone.localdate(), section.academic_year.start_date),
    )
    student.current_enrollment = e
    student.home_campus_id = section.campus_id
    student.save(update_fields=["current_enrollment", "home_campus", "updated_at"])
    audit.record(
        "students.enroll",
        "students.enrollment",
        e.id,
        campus_id=section.campus_id,
        changes={"student": str(student.id), "section": section.name, "roll_no": e.roll_no},
    )
    return e


def _end(enrollment: Enrollment, status: str) -> None:
    enrollment.status = status
    enrollment.end_date = timezone.localdate()
    enrollment.save(update_fields=["status", "end_date", "updated_at"])


# --- logins ----------------------------------------------------------------------------------------
@transaction.atomic
def invite_login(person, *, kind: str, invited_by, email: str | None = None):
    """Give a student (`self` scope) or guardian (`linked` scope) a login. Returns (membership, raw token)."""
    from yadunex.platform_core.rbac import services as rbac
    from yadunex.platform_core.rbac.models import Role
    from yadunex.platform_core.tenancy.services import create_invitation

    if person.membership_id:
        raise StateTransitionInvalid("This person already has a login")
    profile = person.person_profile
    email = (email or profile.email or "").strip().lower()
    if not email:
        raise _err("email", "An email address is required to send the invitation", "required")
    membership, raw = create_invitation(
        email=email,
        first_name=profile.first_name,
        last_name=profile.last_name,
        member_type=kind,
        invited_by=invited_by,
        primary_campus_id=getattr(person, "home_campus_id", None),
        profile=profile,
    )
    if profile.email != email:
        profile.email = email
        profile.save(update_fields=["email", "updated_at"])
    role = Role.objects.filter(code=kind, status="active").first()
    if role is not None:
        rbac.assign_role(
            membership=membership, role=role, scope_type="self" if kind == "student" else "linked", actor=None
        )
    person.membership = membership
    person.save(update_fields=["membership", "updated_at"])
    _bump()
    return membership, raw


# --- transfers -------------------------------------------------------------------------------------
@transaction.atomic
def request_transfer(student: Student, *, to_section_id, reason: str, requested_by) -> StudentTransfer:
    from yadunex.modules.academics.models import Section

    current = student.current_enrollment
    if current is None or current.status != "active":
        raise StateTransitionInvalid("The student has no active enrollment to transfer from")
    to_section = Section.objects.filter(id=to_section_id).first()
    if to_section is None:
        raise _err("to_section_id", "Section not found", "not_found")
    if to_section.id == current.section_id:
        raise _err("to_section_id", "Already in this section")
    if to_section.academic_year_id != current.academic_year_id:
        raise _err("to_section_id", "Transfers stay within the academic year; use promotion between years")
    if not reason.strip():
        raise _err("reason", "A reason is required", "required")
    if StudentTransfer.objects.filter(student=student, status="requested").exists():
        raise DependencyConflict("A transfer is already pending for this student")
    t = StudentTransfer.objects.create(
        student=student, from_enrollment=current, to_section=to_section, reason=reason, requested_by_id=requested_by
    )
    audit.record(
        "students.transfer.request",
        "students.transfer",
        t.id,
        campus_id=student.home_campus_id,
        changes={"to_section": to_section.name},
        context={"reason": reason},
    )
    from yadunex.platform_core.notify import services as notify

    name = student.person_profile.display_name
    notify.notify_holders(
        "students.transfer.approve",
        scoping.student_target(student),
        exclude=[_membership_of(requested_by)],  # separation of duties: the requester can't approve anyway
        kind="students.transfer.requested",
        level="action",
        title=f"Transfer awaiting approval: {name}",
        body=f"{current.section.name} → {to_section.name}. Reason: {reason}"[:1000],
        link="/students?tab=transfers",
        source=("students.transfer", t.id),
    )
    return t


def _membership_of(user_id):
    from yadunex.platform_core.tenancy.models import Membership

    if user_id is None:
        return None
    return Membership.objects.filter(user_id=user_id).values_list("id", flat=True).first()


@transaction.atomic
def decide_transfer(t: StudentTransfer, *, approve: bool, decided_by, note: str = "") -> StudentTransfer:
    t = StudentTransfer.objects.select_for_update().get(pk=t.pk)
    if t.status != StudentTransfer.Status.REQUESTED:
        raise StateTransitionInvalid(f"Transfer is already {t.status}")
    if approve:
        student = t.student
        if student.current_enrollment_id != t.from_enrollment_id:
            raise StateTransitionInvalid("The student's enrollment changed since the request")
        _end(t.from_enrollment, Enrollment.Status.TRANSFERRED)
        t.to_enrollment = enroll(student, section_id=t.to_section_id, previous=t.from_enrollment)
        t.status = StudentTransfer.Status.COMPLETED
    else:
        t.status = StudentTransfer.Status.REJECTED
    t.decided_by_id = decided_by
    t.decided_at = timezone.now()
    t.decision_note = note
    t.save()
    audit.record(
        f"students.transfer.{'approve' if approve else 'reject'}",
        "students.transfer",
        t.id,
        campus_id=t.student.home_campus_id,
        context={"note": note},
    )
    from yadunex.platform_core.notify import services as notify

    outcome = "approved" if approve else "rejected"
    notify.notify(
        [_membership_of(t.requested_by_id)],
        kind=f"students.transfer.{outcome}",
        level="info" if approve else "warning",
        title=f"Transfer {outcome}: {t.student.person_profile.display_name}",
        body=note[:1000],
        link=f"/students/{t.student_id}",
        source=("students.transfer", t.id),
    )
    return t


# --- promotion -------------------------------------------------------------------------------------
@transaction.atomic
def promote(*, from_section_id, to_section_id, detain_student_ids=(), graduate: bool = False) -> dict:
    """Move every active student of a section to a section of a LATER academic year (or graduate them).
    Detained students keep their current enrollment (status `detained`) and are not moved."""
    from yadunex.modules.academics.models import Section

    src = Section.objects.select_related("academic_year").filter(id=from_section_id).first()
    if src is None:
        raise _err("from_section_id", "Section not found", "not_found")
    dst = None
    if not graduate:
        dst = Section.objects.select_related("academic_year").filter(id=to_section_id).first()
        if dst is None:
            raise _err("to_section_id", "Section not found", "not_found")
        if dst.academic_year.start_date <= src.academic_year.start_date:
            raise _err("to_section_id", "The target section must be in a later academic year")
    detain = {str(i) for i in detain_student_ids}
    moved, detained, graduated = 0, 0, 0
    for e in Enrollment.objects.select_for_update().filter(section=src, status="active").select_related("student"):
        if str(e.student_id) in detain:
            _end(e, Enrollment.Status.DETAINED)
            detained += 1
            continue
        if graduate:
            _end(e, Enrollment.Status.COMPLETED)
            e.student.status = Student.Status.GRADUATED
            e.student.current_enrollment = None
            e.student.save(update_fields=["status", "current_enrollment", "updated_at"])
            graduated += 1
        else:
            _end(e, Enrollment.Status.PROMOTED)
            enroll(e.student, section_id=dst.id, previous=e, start_date=dst.academic_year.start_date)
            moved += 1
    summary = {"promoted": moved, "detained": detained, "graduated": graduated}
    audit.record(
        "students.promotion",
        "academics.section",
        src.id,
        campus_id=src.campus_id,
        changes={**summary, "to_section": dst.name if dst else None},
    )
    return summary


# --- withdrawal ------------------------------------------------------------------------------------
@transaction.atomic
def withdraw(student: Student, *, reason: str) -> Student:
    if student.status in Student.INACTIVE:
        raise StateTransitionInvalid(f"Student is already {student.status}")
    if not reason.strip():
        raise _err("reason", "A reason is required", "required")
    if student.current_enrollment and student.current_enrollment.status == "active":
        _end(student.current_enrollment, Enrollment.Status.WITHDRAWN)
    student.status = Student.Status.WITHDRAWN
    student.status_reason = reason
    student.current_enrollment = None
    student.save()
    audit.record(
        "students.withdraw",
        "students.student",
        student.id,
        campus_id=student.home_campus_id,
        context={"reason": reason},
    )
    return student


# --- bulk import -----------------------------------------------------------------------------------
IMPORT_COLUMNS = [
    "first_name",
    "last_name",
    "date_of_birth",
    "gender",
    "email",
    "phone",
    "campus_code",
    "section",
    "admission_no",
    "guardian_first_name",
    "guardian_last_name",
    "guardian_email",
    "guardian_phone",
    "guardian_relationship",
]


def import_students(rows: list[dict], *, commit: bool) -> dict:
    """Validate every row first; commit only when ALL rows are valid (all-or-nothing)."""
    from yadunex.modules.academics.models import AcademicYear, Section
    from yadunex.platform_core.tenancy.models import Campus

    if len(rows) > 1000:
        raise _err("rows", "At most 1000 rows per import")
    campuses = {c.code.lower(): c for c in Campus.objects.exclude(status="archived")}
    errors, plan, seen_adm = [], [], set()
    for i, raw in enumerate(rows, start=2):  # row 1 is the header in the user's file
        row = {k: (str(raw.get(k) or "").strip()) for k in IMPORT_COLUMNS}

        def bad(field, msg, i=i):
            errors.append({"row": i, "field": field, "message": msg})

        if not row["first_name"]:
            bad("first_name", "Required")
        campus = campuses.get(row["campus_code"].lower())
        if campus is None:
            bad("campus_code", f"Unknown campus '{row['campus_code']}'")
        dob = None
        if row["date_of_birth"]:
            try:
                dob = date.fromisoformat(row["date_of_birth"])
            except ValueError:
                bad("date_of_birth", "Use YYYY-MM-DD")
        section = None
        if row["section"] and campus is not None:
            year = (
                AcademicYear.objects.filter(status="current").filter(campus__in=[campus]).first()
                or AcademicYear.objects.filter(status="current", campus__isnull=True).first()
            )
            section = (
                Section.objects.filter(campus=campus, academic_year=year, name=row["section"]).first() if year else None
            )
            if section is None:
                bad("section", f"No section '{row['section']}' in the current year at {campus.code}")
        if row["admission_no"]:
            if row["admission_no"] in seen_adm or Student.objects.filter(admission_no=row["admission_no"]).exists():
                bad("admission_no", "Duplicate admission number")
            seen_adm.add(row["admission_no"])
        if row["guardian_email"] and not row["guardian_first_name"]:
            bad("guardian_first_name", "Required when a guardian email is given")
        if row["guardian_relationship"] and row["guardian_relationship"] not in GuardianLink.Relationship.values:
            bad("guardian_relationship", f"One of: {', '.join(GuardianLink.Relationship.values)}")
        plan.append((row, campus, section, dob))
    result = {"rows": len(rows), "valid": not errors, "errors": errors, "created": 0}
    if commit:
        if errors:
            raise ValidationFailed(
                "The file has errors; nothing was imported.",
                errors=[
                    {"field": f"row {e['row']}.{e['field']}", "code": "invalid", "message": e["message"]}
                    for e in errors[:200]
                ],
            )
        with transaction.atomic():
            for row, campus, section, dob in plan:
                guardians = []
                if row["guardian_first_name"]:
                    guardians.append(
                        {
                            "first_name": row["guardian_first_name"],
                            "last_name": row["guardian_last_name"],
                            "email": row["guardian_email"],
                            "phone": row["guardian_phone"],
                            "relationship": row["guardian_relationship"] or "other",
                        }
                    )
                create_student(
                    first_name=row["first_name"],
                    last_name=row["last_name"],
                    campus_id=campus.id,
                    date_of_birth=dob,
                    gender=row["gender"],
                    email=row["email"],
                    phone=row["phone"],
                    section_id=section.id if section else None,
                    admission_no=row["admission_no"] or None,
                    guardians=guardians,
                    source="import",
                )
            result["created"] = len(plan)
    return result
