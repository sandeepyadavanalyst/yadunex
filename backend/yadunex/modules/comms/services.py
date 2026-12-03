"""Announcements: audience resolution, quota-checked multi-channel sending, inbox and read tracking."""

from django.apps import apps
from django.db import transaction
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import require_current
from yadunex.platform_core.common.errors import ValidationFailed
from yadunex.platform_core.modules import services as modules
from yadunex.platform_core.tenancy.models import Membership, PersonProfile

from .models import Announcement, AnnouncementRecipient

GROUPS = ("students", "guardians", "staff")
EXTERNAL = ("email", "sms", "push")
MAX_RECIPIENTS = 20000


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def _students_in(scope_type, scope_id):
    """Active students in the scope (needs the students module)."""
    if not apps.is_installed("yadunex.modules.students") or not modules.is_enabled("students"):
        return None
    Student = apps.get_model("students", "Student")
    qs = Student.objects.exclude(status__in=Student.INACTIVE)
    if scope_type == "campus":
        qs = qs.filter(home_campus_id=scope_id)
    elif scope_type == "section":
        qs = qs.filter(current_enrollment__section_id=scope_id, current_enrollment__status="active")
    return qs


def audience(scope_type, scope_id, groups) -> list[PersonProfile]:
    """The people an announcement reaches, de-duplicated (a parent of two children is one recipient)."""
    people: dict = {}
    students = _students_in(scope_type, scope_id)
    if "students" in groups and students is not None:
        for p in PersonProfile.objects.filter(id__in=students.values("person_profile_id")):
            people[p.id] = p
    if "guardians" in groups and students is not None:
        GuardianLink = apps.get_model("students", "GuardianLink")
        ids = GuardianLink.objects.filter(student__in=students, receives_notifications=True).values(
            "guardian__person_profile_id"
        )
        for p in PersonProfile.objects.filter(id__in=ids):
            people[p.id] = p
    if "staff" in groups:
        members = Membership.objects.filter(status=Membership.Status.ACTIVE, member_type__in=("staff", "faculty"))
        if scope_type == "campus":
            members = members.filter(primary_campus_id=scope_id)
        elif scope_type == "section":
            members = _section_staff(scope_id)
        for p in PersonProfile.objects.filter(membership__in=members):
            people[p.id] = p
    return list(people.values())


def _section_staff(section_id):
    """A section's staff: its class teacher and the teachers of its subjects."""
    if not apps.is_installed("yadunex.modules.academics"):
        return Membership.objects.none()
    Section = apps.get_model("academics", "Section")
    TeachingAssignment = apps.get_model("academics", "TeachingAssignment")
    ids = set(
        Section.objects.filter(id=section_id).exclude(class_teacher=None).values_list("class_teacher_id", flat=True)
    )
    ids |= set(
        TeachingAssignment.objects.filter(offering__section_id=section_id, valid_to__isnull=True).values_list(
            "membership_id", flat=True
        )
    )
    return Membership.objects.filter(id__in=ids, status=Membership.Status.ACTIVE)


def validate(*, title, body, scope_type, scope_id, groups, channels):
    if not title.strip() or not body.strip():
        raise _err("title", "Give the announcement a title and a message", "required")
    if scope_type not in Announcement.Scope.values:
        raise _err("scope_type", "Unknown audience scope")
    if scope_type != "institute" and not scope_id:
        raise _err("scope_id", "Choose the campus or section", "required")
    if not groups or any(g not in GROUPS for g in groups):
        raise _err("groups", "Choose who should receive it", "required")
    if any(c not in EXTERNAL for c in channels):
        raise _err("channels", "Unknown channel")


def preview(*, scope_type, groups, channels, scope_id=None) -> dict:
    from yadunex.platform_core.notify import services as notify

    people = audience(scope_type, scope_id, groups)
    with_login = sum(1 for p in people if p.membership_id)
    return {
        "recipients": len(people),
        "in_app": with_login,
        "channels": notify.estimate(people, channels) if channels else {},
    }


@transaction.atomic
def send(*, title, body, scope_type, groups, channels, scope_id=None, attachment_id=None) -> Announcement:
    """In-app to everyone with a login, plus the chosen external channels. A metered channel that the month's
    allowance can't cover makes the whole send fail before anything goes out (QuotaExhausted)."""
    from yadunex.platform_core.files import services as files
    from yadunex.platform_core.notify import services as notify

    ctx = require_current()
    validate(title=title, body=body, scope_type=scope_type, scope_id=scope_id, groups=groups, channels=channels)
    people = audience(scope_type, scope_id, groups)
    if not people:
        raise _err("groups", "Nobody is in this audience yet", "empty")
    if len(people) > MAX_RECIPIENTS:
        raise _err("groups", f"Audiences are limited to {MAX_RECIPIENTS} people; narrow it down", "too_large")
    a = Announcement.objects.create(
        title=title.strip()[:200],
        body=body.strip()[:5000],
        scope_type=scope_type,
        scope_id=scope_id or None,
        groups=list(groups),
        channels=list(channels),
        sent_by_id=ctx.membership_id,
        sent_at=timezone.now(),
        recipient_count=len(people),
    )
    if attachment_id:
        a.attachment = files.claim(attachment_id, owner_type="comms.announcement", owner_id=a.id, purpose="document")
    members = [p.membership_id for p in people if p.membership_id]
    AnnouncementRecipient.objects.bulk_create(
        [AnnouncementRecipient(announcement=a, membership_id=m, tenant_id=ctx.tenant_id) for m in members]
    )
    link = f"/comms/{a.id}"
    notify.notify(
        members,
        limit=MAX_RECIPIENTS,
        kind="comms.announcement",
        title=a.title,
        body=a.body[:300],
        link=link,
        source=("comms.announcement", a.id),
    )
    report = {"in_app": len(members)}
    if channels:
        report.update(
            notify.deliver(
                people,
                channels,
                kind="comms.announcement",
                subject=a.title,
                body=a.body,
                link=link,
                source=("comms.announcement", a.id),
            )
        )
    a.delivery = report
    a.save(update_fields=["delivery", "attachment", "updated_at"])
    audit.record(
        "comms.announcement.send",
        "comms.announcement",
        a.id,
        campus_id=scope_id if scope_type == "campus" else None,
        changes={
            "title": a.title,
            "scope": scope_type,
            "groups": groups,
            "channels": channels,
            "recipients": len(people),
        },
    )
    return a


def mark_read(announcement_id, membership_id) -> None:
    AnnouncementRecipient.objects.filter(
        announcement_id=announcement_id, membership_id=membership_id, read_at=None
    ).update(read_at=timezone.now())
