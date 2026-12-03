from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError

from contenthub import roles
from contenthub.models import Resource


class Command(BaseCommand):
    help = 'Create the Policy Editors group (policies only) and top-up all other Content Manager groups.'

    def handle(self, *args, **kwargs):
        ct = ContentType.objects.get_for_model(Resource)
        perms = list(Permission.objects.filter(content_type=ct, codename__in=['view_resource', 'add_resource', 'change_resource']))
        if len(perms) != 3:
            raise CommandError('Missing resource permissions; run migrate first.')
        group, _ = Group.objects.get_or_create(name='Policy Editors')
        group.permissions.add(*perms)           # add only, so repeated runs never revoke custom permissions
        self.stdout.write(self.style.SUCCESS('Policy Editors: ready'))
        roles.sync_groups(log=lambda line: self.stdout.write(self.style.SUCCESS(line)))
        self.stdout.write('Assign employees to these groups via Django Admin > Users. Do not grant superuser.')
