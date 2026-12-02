import hashlib
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from yadunex.platform_core.audit import services as audit
from yadunex.platform_core.common.context import TenantContext, set_db_context, tenant_context
from yadunex.platform_core.common.errors import (
    InvalidCredentials,
    NotFoundError,
    PermissionDeniedError,
    StateTransitionInvalid,
    TenantInactive,
    ValidationFailed,
)

from .models import Campus, Institute, InstituteDomain, Membership, PersonProfile

RESERVED_SLUGS = {"app", "admin", "api", "www", "platform", "static", "mail", "status", "docs", "help"}


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# --- host resolution -------------------------------------------------------------------------
def resolve_host(host: str | None) -> Institute | None:
    """Host → candidate institute (branding/selection ONLY; never an authorization decision)."""
    if not host:
        return None
    host = host.split(":")[0].strip().lower().rstrip(".")
    base = settings.YX_PLATFORM_BASE_DOMAIN.lower()
    if host.endswith("." + base):
        slug = host[: -len(base) - 1]
        if "." in slug or slug in RESERVED_SLUGS:
            return None
        return Institute.objects.filter(slug=slug).first()
    domain = (
        InstituteDomain.objects.select_related("institute").filter(hostname=host, verified_at__isnull=False).first()
    )
    return domain.institute if domain else None


def resolve_tenant_context(user, tenant_id, host: str | None) -> TenantContext:
    institute = Institute.objects.filter(id=tenant_id).first()
    if institute is None or not institute.allows_login:
        raise TenantInactive()
    host_institute = resolve_host(host)
    if host_institute is not None and host_institute.id != institute.id:
        raise PermissionDeniedError("This session belongs to a different institute than this address")
    set_db_context(None, user.id)  # membership policy: a user may read their own memberships
    membership_id = (
        Membership.unscoped.filter(tenant_id=tenant_id, user_id=user.id, status=Membership.Status.ACTIVE)
        .values_list("id", flat=True)
        .first()
    )
    if membership_id is None:
        raise PermissionDeniedError("You no longer have access to this institute")
    return TenantContext(
        tenant_id=institute.id, user_id=user.id, membership_id=membership_id, read_only=institute.read_only
    )


def memberships_for_user(user) -> list[dict]:
    from yadunex.platform_core.common.context import user_db_context

    with user_db_context(user.id):
        rows = list(
            Membership.unscoped.filter(user_id=user.id, status=Membership.Status.ACTIVE).values_list(
                "tenant_id", "id", "member_type"
            )
        )
    institutes = {i.id: i for i in Institute.objects.filter(id__in=[r[0] for r in rows])}
    out = []
    for tenant_id, membership_id, member_type in rows:
        inst = institutes.get(tenant_id)
        if inst is None or not inst.allows_login:
            continue
        out.append(
            {
                "institute_id": str(inst.id),
                "slug": inst.slug,
                "name": inst.display_name,
                "logo_url": inst.branding.get("logo_url"),
                "member_type": member_type,
                "membership_id": str(membership_id),
            }
        )
    return sorted(out, key=lambda r: r["name"])


# --- onboarding (platform realm) ---------------------------------------------------------------
@transaction.atomic
def onboard_institute(*, data: dict, actor_user_id) -> tuple[Institute, Membership]:
    from yadunex.platform_core.rbac import services as rbac

    slug = data["slug"].lower()
    if slug in RESERVED_SLUGS:
        raise ValidationFailed(errors=[{"field": "slug", "code": "reserved", "message": "This name is reserved"}])
    if Institute.objects.filter(slug=slug).exists():
        raise ValidationFailed(errors=[{"field": "slug", "code": "unique", "message": "Already taken"}])
    institute = Institute.objects.create(
        slug=slug,
        legal_name=data["legal_name"],
        display_name=data["display_name"],
        institute_type=data["institute_type"],
        status=Institute.Status.PENDING,
        default_locale=data.get("default_locale", "en"),
        default_timezone=data.get("default_timezone", "UTC"),
        default_currency=data.get("default_currency", "USD"),
        onboarding_template=data.get("onboarding_template", ""),
        approved_by_id=actor_user_id,
        approved_at=timezone.now(),
    )
    from yadunex.platform_core.billing import services as billing

    # Subscription first: it decides the institute's status and the limits the campuses must fit in.
    billing.start_subscription(
        institute.id,
        plan_code=data.get("plan_code", "trial"),
        billing_period=data.get("billing_period", "monthly"),
        currency=data.get("billing_currency", "USD"),
        actor_user_id=actor_user_id,
    )
    institute.refresh_from_db()
    with tenant_context(institute.id, user_id=actor_user_id):
        for i, c in enumerate(data["campuses"]):
            create_campus(code=c["code"], name=c["name"], address=c.get("address", {}), is_head_campus=(i == 0))
        roles = rbac.provision_tenant_roles()
        admin = data["admin"]
        membership, raw_token = create_invitation(
            email=admin["email"],
            first_name=admin["first_name"],
            last_name=admin.get("last_name", ""),
            member_type=Membership.MemberType.STAFF,
            invited_by=actor_user_id,
        )
        rbac.assign_role(membership=membership, role=roles[rbac.ADMIN_ROLE], scope_type="institute", actor=None)
        audit.record(
            "institute.onboard",
            "tenancy.institute",
            institute.id,
            actor_type="platform",
            changes={"slug": slug, "campuses": [c["code"] for c in data["campuses"]]},
        )
    audit.platform_record(
        "institute.onboard",
        "tenancy.institute",
        institute.id,
        actor_user_id=actor_user_id,
        target_tenant_id=institute.id,
        changes={"slug": slug},
    )
    _send_invite_on_commit(institute, admin["email"], raw_token)
    return institute, membership


@transaction.atomic
def change_institute_status(institute: Institute, new_status: str, *, reason: str, actor_user_id) -> Institute:
    allowed = {
        Institute.Status.ACTIVE: {Institute.Status.SUSPENDED, Institute.Status.DEACTIVATED},
        Institute.Status.TRIALING: {Institute.Status.SUSPENDED, Institute.Status.DEACTIVATED},
        Institute.Status.SUSPENDED: {Institute.Status.ACTIVE, Institute.Status.DEACTIVATED},
        Institute.Status.DEACTIVATED: {Institute.Status.ACTIVE},
        Institute.Status.PENDING: {Institute.Status.ACTIVE, Institute.Status.DEACTIVATED},
    }
    if new_status not in allowed.get(institute.status, set()):
        raise StateTransitionInvalid(f"Cannot change status from {institute.status} to {new_status}")
    if (
        new_status == Institute.Status.ACTIVE
        and institute.status != Institute.Status.PENDING
        and not institute.status_hold
    ):
        raise StateTransitionInvalid(
            "This status comes from the subscription. Record the payment or reactivate the subscription instead."
        )
    if not (reason or "").strip():
        raise ValidationFailed(errors=[{"field": "reason", "code": "required", "message": "A reason is required"}])
    old = institute.status
    institute.status = new_status
    institute.status_reason = reason
    # A manual suspend/deactivate is a hold that subscription changes must not undo (docs/06 §5).
    institute.status_hold = "" if new_status == Institute.Status.ACTIVE else new_status
    institute.save(update_fields=["status", "status_reason", "status_hold", "updated_at"])
    if new_status == Institute.Status.ACTIVE:
        # Releasing the hold hands control back to the subscription.
        from yadunex.platform_core.billing import services as billing
        from yadunex.platform_core.billing.entitlements import live_subscription

        sub = live_subscription(institute.id)
        if sub is not None:
            billing.sync_institute_status(sub)
            institute.refresh_from_db()
    if new_status == Institute.Status.DEACTIVATED:
        from yadunex.platform_core.identity.models import AuthSession

        AuthSession.objects.filter(tenant_id=institute.id, revoked_at__isnull=True).update(
            revoked_at=timezone.now(), revoke_reason="institute_deactivated"
        )
    audit.platform_record(
        "institute.status",
        "tenancy.institute",
        institute.id,
        actor_user_id=actor_user_id,
        target_tenant_id=institute.id,
        changes={"status": [old, new_status]},
        context={"reason": reason},
    )
    return institute


# --- membership & invitations --------------------------------------------------------------------
def create_invitation(
    *,
    email: str,
    first_name: str,
    last_name: str,
    member_type: str,
    invited_by,
    primary_campus_id=None,
    profile=None,
) -> tuple[Membership, str]:
    """Create an invited membership in the CURRENT tenant. Returns (membership, raw token)."""
    from yadunex.platform_core.common.context import require_current

    email = email.strip().lower()
    if Membership.objects.filter(invite_email=email).exclude(status=Membership.Status.ENDED).exists():
        raise ValidationFailed(
            errors=[{"field": "email", "code": "unique", "message": "This person is already a member or invited"}]
        )
    from yadunex.platform_core.billing import entitlements

    entitlements.enforce_limit("limit:max_users")
    if member_type == Membership.MemberType.STUDENT:
        entitlements.enforce_limit("limit:max_students")
    if member_type == Membership.MemberType.FACULTY:
        entitlements.enforce_limit("limit:max_faculty")
    entitlements.consume("metered:email_messages")  # the invitation email
    ctx = require_current()
    raw = f"{ctx.tenant_id.hex}.{secrets.token_urlsafe(32)}"
    membership = Membership.objects.create(
        member_type=member_type,
        status=Membership.Status.INVITED,
        invite_email=email,
        invite_token_hash=_hash(raw),
        invite_expires_at=timezone.now() + timedelta(days=settings.YX_AUTH["INVITE_TTL_DAYS"]),
        invited_by_id=invited_by,
        primary_campus_id=primary_campus_id,
    )
    if profile is not None:  # e.g. a student or guardian who already has a profile in this institute
        profile.membership = membership
        profile.save(update_fields=["membership", "updated_at"])
    else:
        PersonProfile.objects.create(membership=membership, first_name=first_name, last_name=last_name, email=email)
    audit.record(
        "member.invite",
        "tenancy.membership",
        membership.id,
        changes={"member_type": member_type},
        campus_id=primary_campus_id,
    )
    return membership, raw


def _send_invite_on_commit(institute: Institute, email: str, raw_token: str) -> None:
    link = f"{settings.YX_PUBLIC_APP_URL}/accept-invite?token={raw_token}"

    def _send():
        send_mail(
            subject=f"You're invited to {institute.display_name} on YADUNEX",
            message=f"You have been invited to {institute.display_name}.\n\nAccept the invitation: {link}\n\n"
            f"This link expires in {settings.YX_AUTH['INVITE_TTL_DAYS']} days.",
            from_email=None,
            recipient_list=[email],
        )

    transaction.on_commit(_send)


def send_invite(institute_id, email: str, raw_token: str) -> None:
    _send_invite_on_commit(Institute.objects.get(id=institute_id), email, raw_token)


@transaction.atomic
def accept_invitation(*, token: str, password: str):
    from yadunex.platform_core.configuration import services as config
    from yadunex.platform_core.identity.models import User

    try:
        tenant_id = uuid.UUID(hex=token.split(".", 1)[0])
    except (ValueError, IndexError):
        raise NotFoundError("Invitation not found or expired") from None
    institute = Institute.objects.filter(id=tenant_id).first()
    if institute is None or not institute.allows_login:
        raise NotFoundError("Invitation not found or expired")
    with tenant_context(tenant_id):
        membership = (
            Membership.objects.select_for_update()
            .filter(invite_token_hash=_hash(token), status=Membership.Status.INVITED)
            .first()
        )
        if membership is None or membership.invite_expires_at < timezone.now():
            raise NotFoundError("Invitation not found or expired")
        user = User.objects.filter(email=membership.invite_email).first()
        if user is not None:
            # Existing identity: prove ownership with the current password (no account takeover via invite).
            if not user.check_password(password) or not user.is_active:
                raise InvalidCredentials()
        else:
            min_len = config.get("iam.password_min_length")
            errors = []
            if len(password) < min_len:
                errors.append(f"Password must be at least {min_len} characters.")
            try:
                validate_password(password)
            except DjangoValidationError as exc:
                errors.extend(exc.messages)
            if errors:
                raise ValidationFailed(errors=[{"field": "password", "code": "weak", "message": m} for m in errors])
            user = User.objects.create_user(
                email=membership.invite_email,
                password=password,
                email_verified_at=timezone.now(),
                password_changed_at=timezone.now(),
            )
        if Membership.objects.filter(user=user).exclude(id=membership.id).exists():
            raise ValidationFailed("You are already a member of this institute")
        membership.user = user
        membership.status = Membership.Status.ACTIVE
        membership.joined_at = timezone.now()
        membership.invite_token_hash = None
        membership.save()
        audit.record("member.join", "tenancy.membership", membership.id)
    return user, membership


@transaction.atomic
def set_membership_status(membership: Membership, status: str, *, reason: str) -> Membership:
    from yadunex.platform_core.rbac.models import RoleAssignment

    transitions = {
        Membership.Status.ACTIVE: {Membership.Status.SUSPENDED, Membership.Status.ENDED},
        Membership.Status.SUSPENDED: {Membership.Status.ACTIVE, Membership.Status.ENDED},
        Membership.Status.INVITED: {Membership.Status.ENDED},
    }
    if status not in transitions.get(membership.status, set()):
        raise StateTransitionInvalid()
    if (
        status != Membership.Status.ACTIVE
        and RoleAssignment.objects.filter(
            membership=membership, role__code="institute_admin", valid_to__isnull=True
        ).exists()
    ):
        other_admins = (
            RoleAssignment.objects.filter(
                role__code="institute_admin", valid_to__isnull=True, membership__status=Membership.Status.ACTIVE
            )
            .exclude(membership=membership)
            .exists()
        )
        if not other_admins:
            from yadunex.platform_core.common.errors import DependencyConflict

            raise DependencyConflict("Cannot suspend or remove the last Institute Admin")
    old = membership.status
    membership.status = status
    if status == Membership.Status.ENDED:
        membership.ended_at = timezone.now()
        membership.invite_token_hash = None
    membership.save()
    if status != Membership.Status.ACTIVE and membership.user_id:
        from yadunex.platform_core.identity.models import AuthSession

        AuthSession.objects.filter(
            user_id=membership.user_id, tenant_id=membership.tenant_id, revoked_at__isnull=True
        ).update(revoked_at=timezone.now(), revoke_reason="membership_" + status)
    audit.record(
        "member.status",
        "tenancy.membership",
        membership.id,
        changes={"status": [old, status]},
        context={"reason": reason},
    )
    from yadunex.platform_core.rbac.services import bump_rbac_version

    bump_rbac_version()
    return membership


# --- campuses ------------------------------------------------------------------------------------
@transaction.atomic
def create_campus(**fields) -> Campus:
    from yadunex.platform_core.billing import entitlements

    entitlements.enforce_limit("limit:max_campuses")
    if Campus.objects.filter(code=fields["code"]).exists():
        raise ValidationFailed(errors=[{"field": "code", "code": "unique", "message": "Campus code already exists"}])
    campus = Campus.objects.create(**fields)
    audit.record(
        "campus.create",
        "tenancy.campus",
        campus.id,
        campus_id=campus.id,
        changes={"code": campus.code, "name": campus.name},
    )
    return campus


EDITABLE_CAMPUS_FIELDS = ("name", "address", "timezone", "contact_email", "contact_phone")


@transaction.atomic
def update_campus(campus: Campus, *, version: int | None, **fields) -> Campus:
    from yadunex.platform_core.common.errors import VersionConflict

    if version is not None and version != campus.version:
        raise VersionConflict()
    before = {f: getattr(campus, f) for f in EDITABLE_CAMPUS_FIELDS}
    for f, v in fields.items():
        if f in EDITABLE_CAMPUS_FIELDS:
            setattr(campus, f, v)
    campus.version += 1
    campus.save()
    audit.record(
        "campus.update",
        "tenancy.campus",
        campus.id,
        campus_id=campus.id,
        changes=audit.diff(before, {f: getattr(campus, f) for f in EDITABLE_CAMPUS_FIELDS}),
    )
    return campus


@transaction.atomic
def archive_campus(campus: Campus, *, reason: str) -> Campus:
    if campus.is_head_campus:
        raise StateTransitionInvalid("The head campus cannot be archived")
    if campus.status == Campus.Status.ARCHIVED:
        return campus
    old = campus.status
    campus.status = Campus.Status.ARCHIVED
    campus.version += 1
    campus.save()
    audit.record(
        "campus.archive",
        "tenancy.campus",
        campus.id,
        campus_id=campus.id,
        changes={"status": [old, campus.status]},
        context={"reason": reason},
    )
    return campus
