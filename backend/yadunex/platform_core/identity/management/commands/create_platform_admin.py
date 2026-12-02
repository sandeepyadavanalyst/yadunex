import getpass

from django.core.management.base import BaseCommand, CommandError

from yadunex.platform_core.identity.models import PlatformStaff, User


class Command(BaseCommand):
    help = "Create (or promote) a platform Super Admin. Platform users must enrol MFA before using the console."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--role", default="super_admin", choices=[r for r, _ in PlatformStaff.Role.choices])

    def handle(self, email, role, **options):
        user = User.objects.filter(email=email.lower()).first()
        if user is None:
            password = getpass.getpass("Password: ")
            if len(password) < 12:
                raise CommandError("Platform admin passwords must be at least 12 characters")
            user = User.objects.create_user(email=email, password=password)
        PlatformStaff.objects.update_or_create(user=user, defaults={"role": role, "status": "active"})
        self.stdout.write(self.style.SUCCESS(f"{email} is now platform {role}"))
