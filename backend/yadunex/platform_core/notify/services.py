"""In-app notifications. Producers call `notify()` or `notify_holders()` inside their transaction; rows commit
(or roll back) with the business change. Delivery to email/SMS/push is a later concern of the comms module."""

import re

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from yadunex.platform_core.common.context import require_current

from .models import Notification

_SAFE_LINK = re.compile(r"^/[A-Za-z0-9/_\-?=&.%]*$")
MAX_RECIPIENTS = 200


def notify(
    recipient_ids, *, kind, title, body="", link="", level=Notification.Level.INFO, source=None, limit=MAX_RECIPIENTS
) -> int:
    """Create one notification per recipient (membership ids). `link` must be an app-relative path. `limit` guards
    against accidental fan-out; callers that address large audiences on purpose (announcements) raise it."""
    if link and (not _SAFE_LINK.match(link) or link.startswith("//")):
        raise ValueError("Notification links must be app-relative paths")
    ctx = require_current()
    source_type, source_id = source or ("", None)
    rows = [
        Notification(
            tenant_id=ctx.tenant_id,
            recipient_id=rid,
            kind=kind,
            level=level,
            title=title[:200],
            body=body[:1000],
            link=link,
            source_type=source_type,
            source_id=source_id,
        )
        for rid in list(dict.fromkeys(str(r) for r in recipient_ids if r))[:limit]
    ]
    Notification.objects.bulk_create(rows, batch_size=1000)
    return len(rows)


def holders(permission: str, target, *, exclude=()) -> list[str]:
    """Active members who hold `permission` at a scope covering `target` (role or user grants)."""
    from yadunex.platform_core.rbac.authorizer import Authorizer, load_grants, pattern_matches
    from yadunex.platform_core.rbac.models import RoleAssignment, RolePermission, UserPermissionOverride
    from yadunex.platform_core.tenancy.models import Membership

    ctx = require_current()
    now = timezone.now()
    role_ids = {
        role_id
        for role_id, code in RolePermission.objects.filter(effect="allow", role__status="active").values_list(
            "role_id", "permission_code"
        )
        if pattern_matches(code, permission)
    }
    candidates = set(
        RoleAssignment.objects.filter(role_id__in=role_ids)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gt=now))
        .values_list("membership_id", flat=True)
    )
    candidates |= {
        m
        for m, code in UserPermissionOverride.objects.filter(effect="allow", revoked_at__isnull=True)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .values_list("membership_id", "permission_code")
        if pattern_matches(code, permission)
    }
    active = set(
        Membership.objects.filter(id__in=candidates, status=Membership.Status.ACTIVE).values_list("id", flat=True)
    )
    skip = {str(x) for x in exclude if x}
    out = []
    for membership_id in sorted(active, key=str):
        if str(membership_id) in skip:
            continue
        if Authorizer(ctx.tenant_id, membership_id, load_grants(membership_id)).allows(permission, target=target):
            out.append(str(membership_id))
        if len(out) >= MAX_RECIPIENTS:
            break
    return out


def notify_holders(permission: str, target, *, exclude=(), **kwargs) -> int:
    return notify(holders(permission, target, exclude=exclude), **kwargs)


def inbox(membership_id):
    return Notification.objects.filter(recipient_id=membership_id)


def mark_read(membership_id, ids=None) -> int:
    qs = inbox(membership_id).filter(read_at__isnull=True)
    if ids is not None:
        qs = qs.filter(id__in=ids)
    return qs.update(read_at=timezone.now())


# --- external delivery (email / SMS / push) --------------------------------------------------------------
# Callers pass the people to reach and the channels; quota is consumed for the whole batch BEFORE anything is
# sent, so an over-quota send is refused outright (no partial blasts), and every attempt is logged in Delivery.

_PHONE = re.compile(r"^\+?[0-9][0-9 \-]{6,18}$")
SMS_MAX = 480  # three concatenated SMS segments


def _addresses(people, channel):
    """[(profile, address-or-None)] for one channel."""
    from .models import DeviceToken

    if channel == "email":
        return [(p, p.email.strip().lower() or None) for p in people]
    if channel == "sms":
        return [
            (p, p.phone.replace(" ", "").replace("-", "") if p.phone and _PHONE.match(p.phone) else None)
            for p in people
        ]
    tokens: dict[str, list[str]] = {}
    for mid, tok in DeviceToken.objects.filter(
        recipient_id__in=[p.membership_id for p in people if p.membership_id]
    ).values_list("recipient_id", "token"):
        tokens.setdefault(str(mid), []).append(tok)
    return [(p, tokens.get(str(p.membership_id)) or None) for p in people]


def estimate(people, channels) -> dict:
    """How many of these people each channel can reach, and what it would cost against the monthly quota."""
    from yadunex.platform_core.billing import entitlements

    ctx = require_current()
    out = {}
    for ch in channels:
        reachable = sum(1 for _, a in _addresses(people, ch) if a)
        meter = METERS.get(ch)
        allowance = entitlements.value(meter, ctx.tenant_id) if meter else None
        used = entitlements.metered_usage(ctx.tenant_id).get(meter, 0) if meter else 0
        out[ch] = {
            "reachable": reachable,
            "unreachable": len(people) - reachable,
            "allowance": allowance,
            "used": used,
            "fits": allowance is None or used + reachable <= allowance,
        }
    return out


METERS = {"email": "metered:email_messages", "sms": "metered:sms_messages"}


def deliver(people, channels, *, kind, subject, body, link="", source=None) -> dict:
    """Send to `people` (PersonProfile rows) on each channel. Raises QuotaExhausted before sending anything if a
    metered channel's monthly allowance can't cover the batch. Returns {channel: {"sent": n, "no_address": n}}."""
    from django.conf import settings

    from yadunex.platform_core.billing import entitlements

    from . import providers
    from .models import Delivery

    require_current()
    if link and (not _SAFE_LINK.match(link) or link.startswith("//")):
        raise ValueError("Delivery links must be app-relative paths")
    source_type, source_id = source or ("", None)
    plan = {ch: _addresses(people, ch) for ch in channels}
    # 1. Quota for every metered channel first: all or nothing.
    for ch, rows in plan.items():
        if ch in METERS:
            n = sum(1 for _, a in rows if a)
            if n:
                entitlements.consume(METERS[ch], n)
    # 2. Log every attempt (one bulk insert), then hand the whole batch to ONE background worker after commit:
    #    an announcement to 20,000 people must not mean 20,000 threads or minutes of provider calls in a request.
    ctx = require_current()
    report: dict[str, dict[str, int]] = {}
    rows_out: list = []
    jobs: list[tuple[str, object, str]] = []  # (channel, delivery id, address)
    for ch, rows in plan.items():
        sent = missing = 0
        provider = "email" if ch == "email" else (providers.sms().name if ch == "sms" else providers.push().name)
        for person, address in rows:
            if not address:
                rows_out.append(
                    Delivery(
                        tenant_id=ctx.tenant_id,
                        recipient=person,
                        channel=ch,
                        status=Delivery.Status.NO_ADDRESS,
                        kind=kind,
                        source_type=source_type,
                        source_id=source_id,
                    )
                )
                missing += 1
                continue
            for addr in address if isinstance(address, list) else [address]:
                d = Delivery(
                    tenant_id=ctx.tenant_id,
                    recipient=person,
                    channel=ch,
                    address=addr[:254],
                    status=Delivery.Status.SENT,
                    kind=kind,
                    source_type=source_type,
                    source_id=source_id,
                    provider=provider,
                )
                rows_out.append(d)
                jobs.append((ch, d.id, addr))
            sent += 1
        report[ch] = {"sent": sent, "no_address": missing}
    Delivery.objects.bulk_create(rows_out, batch_size=1000)
    if jobs:
        full_link = f"{settings.YX_PUBLIC_APP_URL}{link}" if link else ""
        tenant_id = ctx.tenant_id
        transaction.on_commit(lambda: _start(lambda: _send_batch(tenant_id, jobs, subject, body, full_link)))
    return report


def _start(work) -> None:
    """Run delivery off the request thread (same switch as account mail; synchronous in unit tests)."""
    import threading

    from django.conf import settings

    if getattr(settings, "YX_MAIL_DETACHED", True):
        threading.Thread(target=work, name="yx-deliver", daemon=True).start()
    else:
        work()


def _send_batch(tenant_id, jobs, subject, body, full_link) -> None:
    """Deliver one batch. Runs in its own thread with its own DB connection, inside the tenant's context so the
    delivery log updates respect RLS. A failing recipient never stops the rest."""
    import logging
    import threading

    from django.core.mail import EmailMessage, get_connection
    from django.db import connection

    from yadunex.platform_core.common.context import tenant_context

    from . import providers
    from .models import Delivery

    log = logging.getLogger("yadunex.notify")
    text = f"{body}\n\n{full_link}".strip() if full_link else body
    try:
        with tenant_context(tenant_id):
            emails = [(d_id, addr) for ch, d_id, addr in jobs if ch == "email"]
            if emails:
                try:
                    with get_connection() as conn:  # one SMTP session for the whole batch
                        conn.send_messages([EmailMessage(subject=subject, body=text, to=[addr]) for _, addr in emails])
                except Exception as e:  # noqa: BLE001
                    Delivery.objects.filter(id__in=[d for d, _ in emails]).update(
                        status=Delivery.Status.FAILED, error=str(e)[:300]
                    )
            sms = providers.sms() if any(ch == "sms" for ch, _, _ in jobs) else None
            push = providers.push() if any(ch == "push" for ch, _, _ in jobs) else None
            for ch, d_id, addr in jobs:
                if ch == "email":
                    continue
                try:
                    ref = (
                        sms.send(addr, f"{subject}: {text}"[:SMS_MAX])
                        if ch == "sms"
                        else push.send(addr, subject, body[:200], {"link": full_link})
                    )
                    Delivery.objects.filter(id=d_id).update(provider_ref=str(ref)[:128])
                except Exception as e:  # noqa: BLE001 - one failed recipient must not stop the batch
                    Delivery.objects.filter(id=d_id).update(status=Delivery.Status.FAILED, error=str(e)[:300])
    except Exception:  # noqa: BLE001
        log.exception("delivery batch failed")
    finally:
        if threading.current_thread() is not threading.main_thread():
            connection.close()  # a worker thread's connection is its own; don't leak it


def mask(address: str) -> str:
    """For reports: enough to recognise, not enough to harvest."""
    if "@" in address:
        name, _, domain = address.partition("@")
        return f"{name[:1]}•••@{domain}"
    return f"•••{address[-4:]}" if len(address) > 4 else "•••"
