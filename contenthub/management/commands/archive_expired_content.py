from django.core.management.base import BaseCommand

from contenthub.archiving import DEFAULT_DAYS, archive_due


class Command(BaseCommand):
    help = ("File finished content into the Archive: expired announcements and documents, jobs past their deadline, "
            "events that have happened, and closed polls/quizzes/surveys. Run daily from cron.")

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="Archive items finished at least this many days ago (default %d)." % DEFAULT_DAYS)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        result = archive_due(days=opts["days"], dry_run=opts["dry_run"])
        for label, n in result.items():
            self.stdout.write(f"{label}: {n}")
        self.stdout.write(self.style.SUCCESS(("Would archive " if opts["dry_run"] else "Archived ") + f"{sum(result.values())} item(s)."))
