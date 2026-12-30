"""Recurring events (Weekly Connect), register / decline / update, reminders, participant lists."""
import io
from datetime import datetime, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub.models import Event, EventRSVP, EventReminderDelivery
from employees.models import EmployeeProfile
from portal import events as ev
from portal.models import PushSubscription

User = get_user_model()
PW = "Events-Test-Pass-3318-x"


def pub(**kw):
    kw.setdefault("is_published", True); kw.setdefault("approval_status", "approved"); kw.setdefault("requires_rsvp", True)
    kw.setdefault("published_at", timezone.now() - timedelta(days=30))
    return Event.objects.create(**kw)


def emp(name):
    u = User.objects.create_user(name, password=PW, email=f"{name}@vishakha.com", first_name=name.title())
    EmployeeProfile.objects.create(user=u, employee_id=name, company_email=f"{name}@vishakha.com")
    return u


class RecurrenceTests(TestCase):
    def test_weekly_biweekly_monthly_daily_and_until(self):
        start = timezone.now().replace(hour=15, minute=0, second=0, microsecond=0) + timedelta(days=1)
        weekly = pub(title="Weekly Connect", starts_at=start, recurrence="weekly")
        got = weekly.occurrences(start=timezone.now(), end=timezone.now() + timedelta(days=30))
        self.assertEqual([o.date() for o in got], [timezone.localtime(start).date() + timedelta(days=7 * i) for i in range(len(got))])
        self.assertGreaterEqual(len(got), 4)
        self.assertTrue(all(o.hour == timezone.localtime(start).hour for o in got))
        bi = pub(title="Bi", starts_at=start, recurrence="biweekly")
        self.assertEqual((bi.occurrences(end=timezone.now() + timedelta(days=30))[1] - bi.occurrences(end=timezone.now() + timedelta(days=30))[0]).days, 14)
        until = timezone.localtime(start).date() + timedelta(days=15)
        capped = pub(title="Capped", starts_at=start, recurrence="weekly", recurrence_until=until)
        self.assertEqual(len(capped.occurrences(end=timezone.now() + timedelta(days=90))), 3)
        monthly = pub(title="Monthly", starts_at=start, recurrence="monthly")
        m = monthly.occurrences(end=timezone.now() + timedelta(days=120))
        self.assertGreaterEqual(len(m), 3); self.assertEqual((m[1].month - m[0].month) % 12, 1)
        daily = pub(title="Daily", starts_at=start, recurrence="daily")
        self.assertTrue(all(o.weekday() != 6 for o in daily.occurrences(end=timezone.now() + timedelta(days=21))))     # never Sundays

    def test_single_event_and_past_event(self):
        future = pub(title="Once", starts_at=timezone.now() + timedelta(days=2))
        past = pub(title="Old", starts_at=timezone.now() - timedelta(days=2))
        self.assertEqual(len(future.occurrences()), 1)
        self.assertEqual(past.occurrences(), [])

    def test_month_end_is_clamped(self):
        e = pub(title="End", starts_at=timezone.make_aware(datetime(2026, 1, 31, 10, 0)), recurrence="monthly")
        occ = e.occurrences(start=timezone.make_aware(datetime(2026, 1, 1)), end=timezone.make_aware(datetime(2026, 5, 1)))
        self.assertEqual([(o.month, o.day) for o in occ], [(1, 31), (2, 28), (3, 31), (4, 30)])


class RsvpTests(TestCase):
    def setUp(self):
        self.u = emp("90008001"); self.v = emp("90008002")
        self.start = timezone.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=2)
        self.event = pub(title="Weekly Connect", starts_at=self.start, recurrence="weekly", location="Cafeteria")
        self.day = timezone.localtime(self.start).date()
        self.c = Client(); self.c.force_login(self.u)

    def rsvp(self, status, day=None, client=None):
        return (client or self.c).post(reverse("portal:event_rsvp", args=[self.event.pk]),
                                       {"occurrence": (day or self.day).isoformat(), "status": status, "next": "/events/"})

    def test_register_decline_update_and_clear(self):
        self.assertEqual(self.rsvp("going").status_code, 302)
        self.assertEqual(EventRSVP.objects.get().status, "going")
        self.rsvp("declined")
        self.assertEqual(EventRSVP.objects.get().status, "declined")          # updated, not duplicated
        self.rsvp("going")
        self.assertEqual(EventRSVP.objects.count(), 1)
        self.rsvp("clear")
        self.assertEqual(EventRSVP.objects.count(), 0)

    def test_each_occurrence_is_answered_separately(self):
        self.rsvp("going"); self.rsvp("declined", day=self.day + timedelta(days=7))
        self.assertEqual(sorted(EventRSVP.objects.values_list("status", flat=True)), ["declined", "going"])

    def test_invalid_dates_and_statuses_are_refused(self):
        self.rsvp("going", day=self.day + timedelta(days=3))              # not a Weekly Connect day
        self.rsvp("going", day=timezone.localdate() - timedelta(days=7))   # in the past
        self.assertEqual(EventRSVP.objects.count(), 0)
        self.assertEqual(self.rsvp("maybe").status_code, 400)
        self.assertEqual(self.c.get(reverse("portal:event_rsvp", args=[self.event.pk])).status_code, 405)

    def test_unpublished_event_cannot_be_answered(self):
        Event.objects.filter(pk=self.event.pk).update(is_archived=True)
        self.assertEqual(self.rsvp("going").status_code, 404)

    def test_events_page_home_and_counts(self):
        self.rsvp("going")
        other = Client(); other.force_login(self.v); self.rsvp("going", client=other)
        page = self.c.get("/events/").content.decode()
        self.assertIn("Weekly Connect", page); self.assertIn("2 going", page); self.assertIn("You are going", page); self.assertIn("Attend", page); self.assertIn("Decline", page); self.assertIn("Clear", page)
        self.assertIn("Every week", page)
        self.assertIn("Weekly Connect", self.c.get("/").content.decode())
        self.assertNotIn("Weekly Connect", self.c.get("/news/").content.decode())      # events are not part of News
        # the same weekly event shows several upcoming dates
        self.assertGreaterEqual(page.count("Weekly Connect"), 4)

    def test_anonymous_cannot_answer(self):
        r = Client().post(reverse("portal:event_rsvp", args=[self.event.pk]), {"occurrence": self.day.isoformat(), "status": "going"})
        self.assertIn(r.status_code, (302, 403))
        self.assertEqual(EventRSVP.objects.count(), 0)


class ReminderTests(TestCase):
    def setUp(self):
        self.u = emp("90008101"); self.v = emp("90008102"); self.w = emp("90008103")
        for x in (self.u, self.v, self.w):
            PushSubscription.objects.create(user=x, endpoint=f"https://fcm.googleapis.com/fcm/send/{x.pk}", p256dh="p" * 20, auth="a" * 16)

    def run_cmd(self):
        out = io.StringIO()
        with mock.patch("portal.push.send_to_users") as send:
            call_command("send_event_reminders", stdout=out)
        return send

    def test_reminder_goes_to_registered_people_once(self):
        start = timezone.now() + timedelta(minutes=40)
        e = pub(title="All-hands", starts_at=start, remind_before_minutes=60)
        day = timezone.localtime(start).date()
        EventRSVP.objects.create(user=self.u, event=e, occurrence=day, status="going")
        EventRSVP.objects.create(user=self.v, event=e, occurrence=day, status="declined")
        send = self.run_cmd()
        self.assertEqual(send.call_count, 1)
        self.assertEqual([x.pk for x in send.call_args.args[0]], [self.u.pk])
        self.assertIn("All-hands", send.call_args.args[1])
        self.assertEqual(EventReminderDelivery.objects.count(), 1)
        self.assertEqual(self.run_cmd().call_count, 0)                        # never twice

    def test_everyone_audience_skips_people_who_declined(self):
        start = timezone.now() + timedelta(minutes=20)
        e = pub(title="Town hall", starts_at=start, remind_before_minutes=30, remind_audience="everyone")
        EventRSVP.objects.create(user=self.v, event=e, occurrence=timezone.localtime(start).date(), status="declined")
        send = self.run_cmd()
        self.assertEqual(sorted(x.pk for x in send.call_args.args[0]), sorted([self.u.pk, self.w.pk]))

    def test_too_early_and_switched_off_get_nothing(self):
        pub(title="Next week", starts_at=timezone.now() + timedelta(days=3), remind_before_minutes=60)
        pub(title="No reminder", starts_at=timezone.now() + timedelta(minutes=10), remind_before_minutes=0)
        self.assertEqual(self.run_cmd().call_count, 0)

    def test_each_weekly_occurrence_is_reminded_separately(self):
        start = timezone.now() + timedelta(minutes=30)
        e = pub(title="Weekly Connect", starts_at=start - timedelta(days=14), recurrence="weekly", remind_before_minutes=60,
                remind_audience="everyone")
        # an occurrence is due today (14 days after the first one)
        self.assertEqual(self.run_cmd().call_count, 1)
        EventReminderDelivery.objects.all().delete()
        self.assertEqual(self.run_cmd().call_count, 1)


class ParticipantsTests(TestCase):
    def test_content_manager_sees_names_and_csv(self):
        admin = User.objects.create_superuser("evadmin", "a@vishakha.com", PW)
        u = emp("90008201")
        start = timezone.now() + timedelta(days=1)
        e = pub(title="Weekly Connect", starts_at=start, recurrence="weekly")
        EventRSVP.objects.create(user=u, event=e, occurrence=timezone.localtime(start).date(), status="going")
        c = Client(); c.force_login(admin)
        page = c.get(reverse("content_manager:event_participants", args=[e.pk])).content.decode()
        self.assertIn("90008201", page); self.assertIn("1 going", page)
        csv = c.get(reverse("content_manager:event_participants", args=[e.pk]) + "?format=csv")
        self.assertIn("90008201", csv.content.decode()); self.assertIn("text/csv", csv["Content-Type"])
        plain = emp("90008202"); c2 = Client(); c2.force_login(plain)
        self.assertEqual(c2.get(reverse("content_manager:event_participants", args=[e.pk])).status_code, 403)
