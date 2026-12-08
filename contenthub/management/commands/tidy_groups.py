from django.core.management.base import BaseCommand

from contenthub import roles


class Command(BaseCommand):
    help = ('Retire the old Content Manager groups (Requester, Content Admin, Canteen Managers, Site Settings Managers, '
            '<Department> Approvers). Members are moved onto Administration / HR / Reception + Approver. '
            'Without --apply it only shows what would happen.')

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Actually move the people and delete the old groups')

    def handle(self, *args, **opts):
        apply = opts['apply']
        report = roles.tidy_groups(apply=apply)
        for user, old, targets in report['moved']:
            self.stdout.write(f"  {user}: {old}  ->  {', '.join(targets) or '(no automatic group)'}")
        self.stdout.write(f"Old groups {'deleted' if apply else 'that would be deleted'}: {', '.join(report['deleted']) or 'none'}")
        if report['needs_department']:
            self.stdout.write(self.style.WARNING('These people need a department (Administration / HR / Reception). Set it on Content Manager -> Team access:'))
            for user, old in report['needs_department']:
                self.stdout.write(f'  {user} (was in {old})')
        self.stdout.write(self.style.SUCCESS('Done.') if apply else 'Nothing was changed. Run again with --apply to do it.')
