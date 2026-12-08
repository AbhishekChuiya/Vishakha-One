from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from contenthub import roles


class Command(BaseCommand):
    help = ('Set what a person can manage in Content Manager: --department (administration, hr, reception; repeat for several, '
            'or "none") and optionally --approver. Easier: Content Manager -> Team access. A super admin is made with createsuperuser.')

    def add_arguments(self, parser):
        parser.add_argument('username', help='Their login (the employee ID)')
        parser.add_argument('--department', action='append', default=[], help='administration, hr, reception, or none')
        parser.add_argument('--approver', action='store_true', help='Also let them approve and publish')

    def handle(self, *args, **opts):
        user = get_user_model().objects.filter(username=opts['username']).first()
        if user is None:
            raise CommandError(f"User {opts['username']!r} does not exist. They must sign in once (or be created in Django admin) first.")
        by_key = {d.lower(): d for d in roles.DEPARTMENTS}
        chosen = []
        for key in opts['department']:
            key = key.lower()
            if key == 'none':
                continue
            if key not in by_key:
                raise CommandError(f'Unknown department {key!r}. Use administration, hr, reception or none.')
            chosen.append(by_key[key])
        roles.sync_groups()
        user.groups.remove(*Group.objects.filter(name__in=roles.ROLE_GROUPS))
        wanted = chosen + ([roles.APPROVER_ROLE] if opts['approver'] and chosen else [])
        user.groups.add(*Group.objects.filter(name__in=wanted))
        if opts['approver'] and not chosen:
            self.stdout.write(self.style.WARNING('Approver needs a department too, so it was not added.'))
        self.stdout.write(self.style.SUCCESS(f"{user.username}: {', '.join(wanted) or 'no Content Manager access'}."))
        if user.is_superuser:
            self.stdout.write(self.style.WARNING('This person is also a super admin, which overrides every role.'))
