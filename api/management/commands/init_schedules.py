from django.core.management.base import BaseCommand, CommandError
from django_q.models import Schedule

class Command(BaseCommand):
    help = "Initializes or updates the GitHub polling schedule."

    def handle(self, *args, **options):
        schedule_name = "Github activity poller"
        from api.github import github_poll # Import inside handle() to avoid circular imports

        schedule, created = Schedule.objects.update_or_create(
            name=schedule_name,
            defaults={
                "func": "api.github.github_poll",
                "schedule_type": Schedule.MINUTES,
                "minutes": 10,  # adjust interval here
                "repeats": -1,  # run forever
            },
        )

        if created:
            self.stdout.write(self.style.SUCCESS(f"✅ Created schedule '{schedule_name}'"))
        else:
            self.stdout.write(self.style.WARNING(f"⚙️  Updated existing schedule '{schedule_name}'"))
