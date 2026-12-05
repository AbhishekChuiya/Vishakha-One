from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from contenthub import roles

FULL_SET = [roles.REQUESTER, roles.APPROVER_ROLE, roles.ADMIN_ROLE, 'Canteen Managers', 'Site Settings Managers']


class Command(BaseCommand):
    help = ('Give a person full Content Manager access through GROUPS (authoring, approving, canteen, applications and links) '
            'without making them a superuser. Safe to run again after an update.')

    def add_arguments(self, parser):
        parser.add_argument('username')

    def handle(self, *args, **opts):
        user = get_user_model().objects.filter(username=opts['username']).first()
        if user is None:
            raise CommandError(f"User {opts['username']!r} does not exist.")
        roles.sync_groups()
        for name in FULL_SET:
            user.groups.add(Group.objects.get(name=name))
        self.stdout.write(self.style.SUCCESS(f'{user.username} is now in: ' + ', '.join(FULL_SET)))
