from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from portal.models import LoginAttempt, PageView


class Command(BaseCommand):
    help = "Delete old usage records (page views) and old sign-in attempts so the database stays small."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=400, help="Keep page views this many days (default 400).")

    def handle(self, *args, **options):
        views = PageView.objects.filter(at__lt=timezone.now() - timedelta(days=options["days"])).delete()[0]
        tries = LoginAttempt.objects.filter(at__lt=timezone.now() - timedelta(days=30)).delete()[0]
        self.stdout.write(f"Removed {views} page view(s) and {tries} sign-in attempt(s).")
