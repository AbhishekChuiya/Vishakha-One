from django.core.management.base import BaseCommand
from django.db import transaction

from portal.company_apps import apply
from portal.models import CompanyApplication


class Command(BaseCommand):
    help = "Set the official application links, categories, order and logos (no duplicates are created)."

    @transaction.atomic
    def handle(self, *args, **options):
        created, updated = apply(CompanyApplication, say=lambda m: self.stdout.write(self.style.SUCCESS(m)))
        self.stdout.write(self.style.SUCCESS(f"Done: {created} added, {updated} updated."))
