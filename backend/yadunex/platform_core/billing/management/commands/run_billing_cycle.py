from django.core.management.base import BaseCommand

from yadunex.platform_core.billing.services import run_cycle


class Command(BaseCommand):
    help = "Daily billing pass: trial expiry, renewals, scheduled plan changes and dunning (idempotent)."

    def handle(self, *args, **options):
        for line in run_cycle():
            self.stdout.write(line)
        self.stdout.write(self.style.SUCCESS("Billing cycle complete"))
