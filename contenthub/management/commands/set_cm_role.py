from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from contenthub import roles

CHOICES = {'requester': roles.REQUESTER, 'approver': roles.APPROVER_ROLE, 'admin': roles.ADMIN_ROLE, 'none': None}


class Command(BaseCommand):
    help = ('Give a person ONE Content Manager role: requester, approver or admin (or "none" to remove it). '
            'Department groups (HR, Reception ...) are left alone. A super admin is made with "python manage.py createsuperuser".')

    def add_arguments(self, parser):
        parser.add_argument('username', help='Their login (the employee ID)')
        parser.add_argument('role', choices=sorted(CHOICES))

    def handle(self, *args, **opts):
        user = get_user_model().objects.filter(username=opts['username']).first()
        if user is None:
            raise CommandError(f"User {opts['username']!r} does not exist. They must sign in once (or be created in Django admin) first.")
        roles.sync_groups()
        user.groups.remove(*Group.objects.filter(name__in=roles.ROLE_GROUPS))
        wanted = CHOICES[opts['role']]
        if wanted:
            user.groups.add(Group.objects.get(name=wanted))
            self.stdout.write(self.style.SUCCESS(f'{user.username} is now: {wanted}.'))
        else:
            self.stdout.write(self.style.SUCCESS(f'{user.username} no longer has a Content Manager role.'))
        if user.is_superuser:
            self.stdout.write(self.style.WARNING('This person is also a super admin, which overrides every role.'))
