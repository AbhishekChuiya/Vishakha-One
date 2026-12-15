from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from contenthub.models import Event, EventReminderDelivery, EventRSVP
from portal import push
from portal.models import PushSubscription


class Command(BaseCommand):
    help = ("Send reminders shortly before events, meetings and weekly activities start (browser notifications). "
            "Run every 5 minutes from cron. Each occurrence is reminded only once.")

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Show what would be sent; send nothing.')

    def handle(self, *args, **opts):
        now = timezone.now()
        sent = 0
        for ev in Event.objects.visible().exclude(remind_before_minutes=0):
            horizon = now + timedelta(minutes=ev.remind_before_minutes)
            for start in ev.occurrences(start=now, end=horizon, limit=3):
                if EventReminderDelivery.objects.filter(event=ev, occurrence_start=start).exists():
                    continue
                day = start.date()
                declined = set(EventRSVP.objects.filter(event=ev, occurrence=day, status='declined').values_list('user_id', flat=True))
                if ev.remind_audience == 'everyone' or not ev.requires_rsvp:
                    ids = set(PushSubscription.objects.values_list('user_id', flat=True)) - declined
                else:
                    ids = set(EventRSVP.objects.filter(event=ev, occurrence=day, status='going').values_list('user_id', flat=True))
                users = list(get_user_model().objects.filter(pk__in=ids, is_active=True))
                mins = max(1, int((start - now).total_seconds() // 60))
                when = f"in {mins} minutes" if mins < 90 else f"at {timezone.localtime(start):%I:%M %p}"
                title = f"Reminder: {ev.title} starts {when}"
                body = f"{timezone.localtime(start):%a %d %b, %I:%M %p}" + (f" - {ev.location}" if ev.location else '')
                self.stdout.write(f"{ev.title} ({day}): {len(users)} people" + (' [dry run]' if opts['dry_run'] else ''))
                if opts['dry_run']:
                    continue
                EventReminderDelivery.objects.create(event=ev, occurrence_start=start)
                push.send_to_users(users, title, body, url='/events/', tag=f'event-{ev.pk}-{day}')
                sent += 1
        self.stdout.write(self.style.SUCCESS(f"Reminders sent for {sent} occurrence(s)."))
