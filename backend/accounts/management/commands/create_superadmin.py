from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create or promote a Super Admin. This account cannot send mail."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--password", required=True)

    def handle(self, *args, **options):
        User = get_user_model()
        email = options["email"].strip().lower()
        password = options["password"]
        user = User.objects.filter(email__iexact=email).first()
        if user:
            user.role = "super_admin"
            user.organization = None
            user.is_staff = True
            user.is_superuser = True
            user.is_active = True
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Promoted {email} to Super Admin."))
            return

        username = email.split("@")[0]
        base = username
        suffix = 1
        while User.objects.filter(username=username).exists():
            suffix += 1
            username = f"{base}{suffix}"
        User.objects.create_superuser(
            email=email,
            username=username,
            password=password,
            role="super_admin",
            organization=None,
        )
        self.stdout.write(self.style.SUCCESS(f"Created Super Admin {email}."))
