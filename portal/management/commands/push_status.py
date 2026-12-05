from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from contenthub.models import EventReminderDelivery
from portal import push
from portal.models import PushSubscription


class Command(BaseCommand):
    help = "Show whether browser notifications are switched on and working. Prints no secrets."

    def handle(self, *args, **opts):
        ok = push.enabled()
        self.stdout.write(f"VAPID keys configured : {'YES' if ok else 'NO  -> run: python manage.py generate_vapid_keys, add the 3 lines to the env file, restart'}")
        self.stdout.write(f"Contact (subject)     : {settings.VONE_VAPID_SUBJECT}")
        self.stdout.write(f"Registered devices    : {PushSubscription.objects.count()} ({PushSubscription.objects.values('user').distinct().count()} people)")
        recent = EventReminderDelivery.objects.filter(sent_at__gte=timezone.now() - timedelta(days=2)).count()
        self.stdout.write(f"Event reminders sent in last 2 days: {recent}")
        self.stdout.write("Cron needed          : send_event_reminders and send_due_notice_pushes every 5 minutes (see deployment/SCHEDULED_JOBS.md)")
        if not ok:
            self.stdout.write(self.style.WARNING("Notifications are OFF: employees will never be asked for permission until keys are added."))
