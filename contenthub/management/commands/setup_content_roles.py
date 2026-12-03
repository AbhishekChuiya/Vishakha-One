from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from contenthub import roles


class Command(BaseCommand):
    help = ('Create or top-up the Content Manager groups (safe to run again; it only adds permissions). '
            'Optionally put an existing user into a group.')

    def add_arguments(self, parser):
        parser.add_argument('--username', help='Existing Django username to assign')
        parser.add_argument('--role', help='Group name for --username, for example "Content Approvers"')

    def handle(self, *args, **options):
        username, role = options['username'], options['role']
        if bool(username) != bool(role):
            raise CommandError('Provide --username and --role together, or neither.')
        missing = roles.sync_groups(log=lambda line: self.stdout.write(self.style.SUCCESS(line)))
        if missing:
            self.stdout.write(self.style.WARNING('Some permissions do not exist yet - run "python manage.py migrate" first: ' + ', '.join(missing)))
        if username:
            user = get_user_model().objects.filter(username=username).first()
            if user is None:
                raise CommandError(f'User {username!r} does not exist. Create it first in Django Admin.')
            group = Group.objects.filter(name=role).first()
            if group is None:
                raise CommandError(f'Group {role!r} does not exist. Existing groups: ' + ', '.join(Group.objects.order_by('name').values_list('name', flat=True)))
            user.groups.add(group)
            self.stdout.write(self.style.SUCCESS(f'Assigned {user.username} to {role}.'))
