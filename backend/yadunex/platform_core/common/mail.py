"""Outbound mail helpers."""

import logging
import threading

from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger("yadunex.mail")


def send_mail_detached(**kwargs) -> None:
    """Send without holding up the HTTP response.

    For flows that must not reveal whether an account exists (password reset), a synchronous SMTP call would make
    real accounts measurably slower than unknown ones: a timing oracle. The thread is a stop-gap until the outbox
    / Celery delivery worker exists (docs/14). Disabled in unit tests (YX_MAIL_DETACHED=False) for determinism.
    """

    def _send():
        try:
            send_mail(**kwargs)
        except Exception:  # noqa: BLE001 - delivery failure must never surface to the requester
            log.exception("detached mail delivery failed")

    if getattr(settings, "YX_MAIL_DETACHED", True):
        threading.Thread(target=_send, name="yx-mail", daemon=True).start()
    else:
        _send()
