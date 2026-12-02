from django.db import transaction

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.errors import ValidationFailed

from .models import FacultyCampusAllocation, FacultyProfile, StaffProfile


def _err(field, message, code="invalid"):
    return ValidationFailed(errors=[{"field": field, "code": code, "message": message}])


def _membership(*, membership_id, email, first_name, last_name, member_type, invited_by, campus_id):
    """Use an existing member, or invite a new one. Returns (membership, raw invite token or None)."""
    from yadunex.platform_core.tenancy.models import Membership
    from yadunex.platform_core.tenancy.services import create_invitation

    if membership_id:
        m = Membership.objects.filter(id=membership_id).exclude(status="ended").first()
        if m is None:
            raise _err("membership_id", "Member not found", "not_found")
        return m, None
    if not (email and first_name):
        raise _err("email", "Give an existing member or an email and first name to invite", "required")
    return create_invitation(
        email=email,
        first_name=first_name,
        last_name=last_name,
        member_type=member_type,
        invited_by=invited_by,
        primary_campus_id=campus_id,
    )


def _org_unit(org_unit_id):
    from yadunex.modules.department.models import OrgUnit

    if org_unit_id is None:
        return None
    unit = OrgUnit.objects.filter(id=org_unit_id, status="active").first()
    if unit is None:
        raise _err("org_unit_id", "Department not found", "not_found")
    return unit


@transaction.atomic
def create_faculty(
    *,
    campus_ids,
    invited_by,
    membership_id=None,
    email="",
    first_name="",
    last_name="",
    org_unit_id=None,
    designation="",
    joined_on=None,
    qualifications=(),
):
    from yadunex.platform_core.numbering.services import next_number
    from yadunex.platform_core.tenancy.models import Campus

    campuses = list(Campus.objects.filter(id__in=campus_ids).exclude(status="archived"))
    if not campuses or len(campuses) != len(set(map(str, campus_ids))):
        raise _err("campus_ids", "Choose at least one valid campus")
    membership, raw = _membership(
        membership_id=membership_id,
        email=email,
        first_name=first_name,
        last_name=last_name,
        member_type="faculty",
        invited_by=invited_by,
        campus_id=campuses[0].id,
    )
    if FacultyProfile.objects.filter(membership=membership).exists():
        raise _err("membership_id", "This member already has a faculty record", "unique")
    profile = FacultyProfile.objects.create(
        membership=membership,
        employee_no=next_number("employee_no"),
        primary_org_unit=_org_unit(org_unit_id),
        designation=designation,
        joined_on=joined_on,
        qualifications=list(qualifications),
    )
    share = round(1 / len(campuses), 2)
    for c in campuses:
        FacultyCampusAllocation.objects.create(faculty=profile, campus=c, fte_share=share)
    audit.record(
        "faculty.create",
        "faculty.profile",
        profile.id,
        campus_id=campuses[0].id,
        changes={"employee_no": profile.employee_no, "campuses": [c.code for c in campuses]},
    )
    return profile, raw


@transaction.atomic
def set_allocations(profile: FacultyProfile, campus_ids) -> FacultyProfile:
    from yadunex.platform_core.tenancy.models import Campus

    campuses = list(Campus.objects.filter(id__in=campus_ids).exclude(status="archived"))
    if not campuses or len(campuses) != len(set(map(str, campus_ids))):
        raise _err("campus_ids", "Choose at least one valid campus")
    before = sorted(str(a.campus_id) for a in profile.allocations.all())
    profile.allocations.all().delete()
    share = round(1 / len(campuses), 2)
    for c in campuses:
        FacultyCampusAllocation.objects.create(faculty=profile, campus=c, fte_share=share)
    audit.record(
        "faculty.allocations",
        "faculty.profile",
        profile.id,
        changes={"campuses": [before, sorted(str(c.id) for c in campuses)]},
    )
    return profile


@transaction.atomic
def create_staff(
    *,
    invited_by,
    campus_id=None,
    membership_id=None,
    email="",
    first_name="",
    last_name="",
    org_unit_id=None,
    designation="",
    reports_to_id=None,
    joined_on=None,
):
    from yadunex.platform_core.numbering.services import next_number
    from yadunex.platform_core.tenancy.models import Campus

    if campus_id and not Campus.objects.filter(id=campus_id).exists():
        raise _err("campus_id", "Campus not found", "not_found")
    manager = StaffProfile.objects.filter(id=reports_to_id).first() if reports_to_id else None
    if reports_to_id and manager is None:
        raise _err("reports_to_id", "Manager not found", "not_found")
    membership, raw = _membership(
        membership_id=membership_id,
        email=email,
        first_name=first_name,
        last_name=last_name,
        member_type="staff",
        invited_by=invited_by,
        campus_id=campus_id,
    )
    if StaffProfile.objects.filter(membership=membership).exists():
        raise _err("membership_id", "This member already has a staff record", "unique")
    profile = StaffProfile.objects.create(
        membership=membership,
        employee_no=next_number("employee_no"),
        org_unit=_org_unit(org_unit_id),
        campus_id=campus_id,
        designation=designation,
        reports_to=manager,
        joined_on=joined_on,
    )
    audit.record(
        "staff.create", "staff.profile", profile.id, campus_id=campus_id, changes={"employee_no": profile.employee_no}
    )
    return profile, raw
