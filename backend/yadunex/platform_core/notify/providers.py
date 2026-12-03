"""External delivery providers. Real SMS/WhatsApp/push vendors depend on open decision D6 (docs/00); they plug in
here by dotted path in settings.YX_NOTIFY without touching callers."""

import logging

from django.conf import settings
from django.utils.module_loading import import_string

log = logging.getLogger("yadunex.notify")


class LogSmsProvider:
    """Development / staging stand-in: records the message in the log instead of sending it."""

    name = "log"

    def send(self, phone: str, text: str) -> str:
        log.info("sms to %s: %s", phone[-4:].rjust(len(phone), "•"), text[:160])
        return "log"


class LogPushProvider:
    name = "log"

    def send(self, token: str, title: str, body: str, data: dict) -> str:
        log.info("push to %s…: %s", token[:8], title)
        return "log"


def sms():
    return import_string(settings.YX_NOTIFY["SMS_PROVIDER"])()


def push():
    return import_string(settings.YX_NOTIFY["PUSH_PROVIDER"])()
