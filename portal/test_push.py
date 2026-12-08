"""Browser push: subscribe safely, send on approval events and new company notices, never break the workflow."""
import json
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from contenthub.models import Announcement, ContentNotification
from employees.models import EmployeeProfile
from portal.models import PushSubscription
from portal import push

User = get_user_model()
PW = "Push-Test-Pass-6612-x"
GOOD = "https://fcm.googleapis.com/fcm/send/abc123"


def keys():
    from io import StringIO
    out = StringIO(); call_command("generate_vapid_keys", stdout=out)
    lines = dict(l.split("=", 1) for l in out.getvalue().splitlines() if l.startswith("VONE_VAPID_"))
    return lines["VONE_VAPID_PUBLIC_KEY"], lines["VONE_VAPID_PRIVATE_KEY"]


PUB, PRIV = keys()
ON = dict(VONE_VAPID_PUBLIC_KEY=PUB, VONE_VAPID_PRIVATE_KEY=PRIV, VONE_VAPID_SUBJECT="mailto:it@vishakha.com", VONE_PUSH_SYNC=True)


def emp(username):
    u = User.objects.create_user(username, password=PW, email=f"{username}@vishakha.com")
    EmployeeProfile.objects.create(user=u, employee_id=username, company_email=f"{username}@vishakha.com")
    return u


def sub_body(endpoint=GOOD):
    return json.dumps({"subscription": {"endpoint": endpoint, "keys": {"p256dh": "BPk" + "x" * 40, "auth": "a" * 16}}})


@override_settings(**ON)
class PushTests(TestCase):
    def setUp(self):
        patcher = mock.patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn())    # TestCase never commits: run the after-commit push right away
        patcher.start(); self.addCleanup(patcher.stop)
        self.u = emp("90004001"); self.v = emp("90004002")
        self.c = Client(); self.c.force_login(self.u)

    def test_generated_keys_are_valid_for_the_push_library(self):
        from py_vapid import Vapid
        Vapid.from_string(PRIV)          # raises if the key is not usable

    def test_key_endpoint_reports_state(self):
        data = self.c.get(reverse("portal:push_key")).json()
        self.assertTrue(data["enabled"]); self.assertEqual(data["publicKey"], PUB)
        with override_settings(VONE_VAPID_PRIVATE_KEY=""):
            self.assertFalse(self.c.get(reverse("portal:push_key")).json()["enabled"])

    def test_subscribe_saves_and_moves_to_the_signed_in_user(self):
        r = self.c.post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(PushSubscription.objects.get().user, self.u)
        other = Client(); other.force_login(self.v)               # same browser, another person signs in
        other.post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        self.assertEqual(PushSubscription.objects.count(), 1)
        self.assertEqual(PushSubscription.objects.get().user, self.v)

    def test_unknown_push_host_is_refused(self):
        for bad in ("https://169.254.169.254/x", "http://fcm.googleapis.com/x", "https://evil.example.com/x", "javascript:alert(1)"):
            r = self.c.post(reverse("portal:push_subscribe"), sub_body(bad), content_type="application/json")
            self.assertEqual(r.status_code, 400, bad)
        self.assertEqual(PushSubscription.objects.count(), 0)

    def test_unsubscribe_only_removes_own_subscription(self):
        self.c.post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        other = Client(); other.force_login(self.v)
        other.post(reverse("portal:push_unsubscribe"), json.dumps({"endpoint": GOOD}), content_type="application/json")
        self.assertEqual(PushSubscription.objects.count(), 1)
        self.c.post(reverse("portal:push_unsubscribe"), json.dumps({"endpoint": GOOD}), content_type="application/json")
        self.assertEqual(PushSubscription.objects.count(), 0)

    def test_anonymous_cannot_subscribe(self):
        r = Client().post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        self.assertIn(r.status_code, (302, 401))

    def test_service_worker_handles_push_and_clicks(self):
        code = Client().get("/service-worker.js").content.decode()
        self.assertIn("addEventListener('push'", code)
        self.assertIn("notificationclick", code)

    def _subscribe(self, user, endpoint):
        PushSubscription.objects.create(user=user, endpoint=endpoint, p256dh="p" * 20, auth="a" * 16)

    @mock.patch("pywebpush.webpush")
    def test_approval_request_approval_and_changes_are_pushed(self, wp):
        from contenthub.manager_views import notify
        self._subscribe(self.v, GOOD + "/v")
        rec = Announcement.objects.create(title="Diwali party", category="news")
        for kind, expect in (("pending", "Approval requested"), ("approved", "Content approved"), ("changes", "Changes requested")):
            wp.reset_mock()
            notify(self.v, self.u, "announcements", rec, kind, "msg")
            self.assertEqual(wp.call_count, 1, kind)
            payload = json.loads(wp.call_args.kwargs["data"])
            self.assertIn(expect, payload["title"]); self.assertIn("Diwali party", payload["title"])
        self.assertEqual(ContentNotification.objects.filter(recipient=self.v).count(), 3)

    @mock.patch("pywebpush.webpush")
    def test_company_notice_is_pushed_once_to_everyone(self, wp):
        self._subscribe(self.u, GOOD + "/u"); self._subscribe(self.v, GOOD + "/v")
        a = Announcement.objects.create(title="Plant shutdown", category="announcement", priority="urgent", is_published=True,
                                        approval_status="approved", published_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(wp.call_count, 2)
        self.assertIn("Urgent notice", json.loads(wp.call_args.kwargs["data"])["title"])
        a.summary = "edited"; a.save()                       # editing does not push again
        self.assertEqual(wp.call_count, 2)

    @mock.patch("pywebpush.webpush")
    def test_drafts_unapproved_albums_and_recognition_do_not_push(self, wp):
        self._subscribe(self.u, GOOD + "/u")
        Announcement.objects.create(title="Draft", category="announcement", is_published=False, approval_status="approved")
        Announcement.objects.create(title="Pending", category="announcement", is_published=True, approval_status="pending")
        Announcement.objects.create(title="Photos", category="gallery", is_published=True, approval_status="approved")
        Announcement.objects.create(title="Award", category="recognition", is_published=True, approval_status="approved")
        self.assertEqual(wp.call_count, 0)                  # drafts, unapproved items, albums and recognition stay quiet
        Announcement.objects.create(title="Normal notice", category="announcement", priority="normal", is_published=True, approval_status="approved")
        self.assertEqual(wp.call_count, 1)                  # every announcement type notifies

    @mock.patch("pywebpush.webpush")
    def test_news_leadership_circular_and_important_announcements_push(self, wp):
        self._subscribe(self.u, GOOD + "/u")
        now = timezone.now() - timedelta(minutes=1)
        for cat, prio, expect in (("news", "normal", "Company news"), ("leadership", "normal", "Leadership message"),
                                  ("circular", "normal", "Circular"), ("announcement", "important", "Important notice")):
            wp.reset_mock()
            Announcement.objects.create(title=f"T {cat}", category=cat, priority=prio, is_published=True, approval_status="approved", published_at=now)
            self.assertEqual(wp.call_count, 1, cat)
            self.assertIn(expect, json.loads(wp.call_args.kwargs["data"])["title"])

    @mock.patch("pywebpush.webpush")
    def test_archived_content_does_not_push(self, wp):
        self._subscribe(self.u, GOOD + "/u")
        Announcement.objects.create(title="Old", category="news", is_published=True, approval_status="approved", is_archived=True)
        self.assertEqual(wp.call_count, 0)

    @mock.patch("pywebpush.webpush")
    def test_scheduled_notice_is_sent_by_the_cron_command(self, wp):
        self._subscribe(self.u, GOOD + "/u")
        a = Announcement.objects.create(title="Scheduled", category="announcement", priority="important", is_published=True, approval_status="approved",
                                        published_at=timezone.now() + timedelta(hours=1))
        self.assertEqual(wp.call_count, 0)
        Announcement.objects.filter(pk=a.pk).update(published_at=timezone.now() - timedelta(minutes=1))
        call_command("send_due_notice_pushes")
        self.assertEqual(wp.call_count, 1)
        call_command("send_due_notice_pushes")
        self.assertEqual(wp.call_count, 1)

    @mock.patch("pywebpush.webpush", side_effect=Exception("push service down"))
    def test_a_failing_push_never_breaks_saving_or_approving(self, wp):
        from contenthub.manager_views import notify
        self._subscribe(self.v, GOOD + "/v")
        rec = Announcement.objects.create(title="Safe", category="news")
        notify(self.v, self.u, "announcements", rec, "approved", "msg")      # must not raise
        self.assertEqual(ContentNotification.objects.count(), 1)

    def test_gone_subscription_is_removed(self):
        from pywebpush import WebPushException
        self._subscribe(self.v, GOOD + "/gone")
        resp = mock.Mock(status_code=410)
        with mock.patch("pywebpush.webpush", side_effect=WebPushException("gone", response=resp)):
            push.send_to_users([self.v], "t", "b")
        self.assertEqual(PushSubscription.objects.count(), 0)

    @override_settings(VONE_VAPID_PUBLIC_KEY="", VONE_VAPID_PRIVATE_KEY="")
    def test_everything_is_a_quiet_no_op_without_keys(self):
        self._subscribe(self.v, GOOD + "/v")
        with mock.patch("pywebpush.webpush") as wp:
            Announcement.objects.create(title="Quiet", category="announcement", is_published=True, approval_status="approved",
                                        published_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(wp.call_count, 0)

    def test_pages_load_the_push_script_for_signed_in_users(self):
        self.assertContains(self.c.get("/"), "pwa/push.js")
        self.assertContains(self.c.get("/profile/"), "data-push-toggle")


@override_settings(**ON)
class PushTestButtonTests(TestCase):
    def setUp(self):
        self.u = emp("90004101")
        self.c = Client(); self.c.force_login(self.u)

    def test_test_notification_needs_a_registered_device(self):
        r = self.c.post(reverse("portal:push_test"))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "no_device")

    def test_test_notification_is_sent_to_own_devices_only(self):
        self.c.post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        with mock.patch("portal.push.send_test", return_value={"ok": True, "sent": 1}) as sent:
            r = self.c.post(reverse("portal:push_test"))
        self.assertEqual(r.status_code, 200); self.assertEqual(r.json()["devices"], 1)
        self.assertEqual(sent.call_args[0][0].pk, self.u.pk)

    def test_test_notification_reports_the_real_reason_when_it_fails(self):
        self.c.post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        with mock.patch("portal.push.send_test", return_value={"ok": False, "sent": 0, "error": "network", "detail": "ConnectionError"}):
            r = self.c.post(reverse("portal:push_test"))
        self.assertEqual(r.status_code, 502); self.assertEqual(r.json()["error"], "network")
        with mock.patch("portal.push.send_test", side_effect=RuntimeError("boom")):
            r = self.c.post(reverse("portal:push_test"))
        self.assertEqual(r.status_code, 500); self.assertEqual(r.json()["error"], "server"); self.assertIn("boom", r.json()["detail"])

    def test_send_test_classifies_a_push_service_refusal_and_a_missing_library(self):
        from portal import push
        self.c.post(reverse("portal:push_subscribe"), sub_body(), content_type="application/json")
        import builtins
        real = builtins.__import__
        with mock.patch("pywebpush.webpush", side_effect=ConnectionError("Max retries exceeded")):
            out = push.send_test(self.u)
        self.assertEqual((out["ok"], out["error"]), (False, "network"))
        def no_lib(name, *a, **k):
            if name == "pywebpush":
                raise ImportError("x")
            return real(name, *a, **k)
        with mock.patch("builtins.__import__", side_effect=no_lib):
            self.assertEqual(push.send_test(self.u)["error"], "library")

    def test_test_notification_disabled_without_keys_and_needs_sign_in(self):
        with override_settings(VONE_VAPID_PRIVATE_KEY=""):
            self.assertEqual(self.c.post(reverse("portal:push_test")).status_code, 503)
        self.assertIn(Client().post(reverse("portal:push_test")).status_code, (302, 401))
        self.assertEqual(self.c.get(reverse("portal:push_test")).status_code, 405)

    def test_profile_page_has_the_test_button(self):
        self.assertContains(self.c.get("/profile/"), "data-push-test")

    def test_push_status_command_reports_without_secrets(self):
        from io import StringIO
        out = StringIO(); call_command("push_status", stdout=out)
        self.assertIn("YES", out.getvalue()); self.assertNotIn(PRIV, out.getvalue())
        with override_settings(VONE_VAPID_PRIVATE_KEY=""):
            out = StringIO(); call_command("push_status", stdout=out)
            self.assertIn("NO", out.getvalue())


@override_settings(**ON)
class PushKeyAndPublishTests(TestCase):
    """Update 36: a registration made with an old push key is dropped (the browser registers again), and publishing from the Content Manager pushes."""
    def setUp(self):
        patcher = mock.patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn())    # TestCase never commits: run the after-commit push right away
        patcher.start(); self.addCleanup(patcher.stop)
        self.u = emp("90004101")
        PushSubscription.objects.create(user=self.u, endpoint=GOOD + "/old", p256dh="BPk" + "x" * 40, auth="a" * 16)

    def test_key_mismatch_removes_the_old_registration(self):
        from pywebpush import WebPushException
        resp = mock.Mock(status_code=403, text="the VAPID credentials in the authorization header do not correspond to the credentials used to create the subscriptions.")
        with mock.patch("pywebpush.webpush", side_effect=WebPushException("403", response=resp)):
            push.send_to_users([self.u], "t", "b")
        self.assertEqual(PushSubscription.objects.count(), 0)

    def test_other_refusals_keep_the_registration(self):
        from pywebpush import WebPushException
        resp = mock.Mock(status_code=500, text="server error")
        with mock.patch("pywebpush.webpush", side_effect=WebPushException("500", response=resp)):
            push.send_to_users([self.u], "t", "b")
        self.assertEqual(PushSubscription.objects.count(), 1)

    @mock.patch("pywebpush.webpush")
    def test_publishing_from_the_content_manager_pushes_once(self, wp):
        from portal.test_batchb import person
        adm = person("90004102", superuser=True)
        c = Client(); c.force_login(adm)
        a = Announcement.objects.create(title="Draft notice", category="circular", approval_status="draft")
        c.post(reverse("content_manager:publish", args=["announcements", a.pk]))
        self.assertEqual(wp.call_count, 1)
        self.assertIn("Circular", json.loads(wp.call_args.kwargs["data"])["title"])
        b = Announcement.objects.create(title="Another", category="news", approval_status="draft")
        c.post(reverse("content_manager:bulk", args=["announcements"]), {"action": "publish", "ids": [b.pk]})
        self.assertEqual(wp.call_count, 2)

    def test_push_script_replaces_a_registration_made_with_another_key(self):
        js = open("static/pwa/push.js", encoding="utf8").read()
        self.assertIn("sameKey(existing, want)", js); self.assertIn("existing.unsubscribe()", js)


@override_settings(**ON)
class PushReliabilityTests(TestCase):
    """Update 39: a message is not lost to a short network or push-service hiccup."""
    def setUp(self):
        patcher = mock.patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn())
        patcher.start(); self.addCleanup(patcher.stop)
        sleeper = mock.patch("time.sleep"); sleeper.start(); self.addCleanup(sleeper.stop)
        from django.core.cache import cache
        cache.clear()
        self.u = emp("90004201")
        self.sub = PushSubscription.objects.create(user=self.u, endpoint=GOOD + "/r", p256dh="BPk" + "x" * 40, auth="a" * 16)

    def _err(self, status):
        from pywebpush import WebPushException
        return WebPushException(str(status), response=mock.Mock(status_code=status, text="busy", headers={}))

    def test_a_temporary_failure_is_retried_and_then_delivered(self):
        with mock.patch("pywebpush.webpush", side_effect=[self._err(503), ConnectionError("blip"), "ok"]) as wp:
            sent, attempted = push._deliver([self.sub.pk], {"title": "t", "body": "b"})
        self.assertEqual((sent, attempted), (1, 1)); self.assertEqual(wp.call_count, 3)
        self.assertTrue(PushSubscription.objects.filter(pk=self.sub.pk).exists())

    def test_a_refusal_that_retrying_cannot_fix_is_not_retried(self):
        with mock.patch("pywebpush.webpush", side_effect=self._err(400)) as wp:
            sent, _ = push._deliver([self.sub.pk], {"title": "t"})
        self.assertEqual(sent, 0); self.assertEqual(wp.call_count, 1)
        self.assertTrue(PushSubscription.objects.filter(pk=self.sub.pk).exists())        # kept: it may work next time

    def test_gives_up_after_three_tries(self):
        with mock.patch("pywebpush.webpush", side_effect=self._err(500)) as wp:
            sent, _ = push._deliver([self.sub.pk], {"title": "t"})
        self.assertEqual((sent, wp.call_count), (0, 3))

    def test_messages_ask_the_push_service_to_deliver_now(self):
        with mock.patch("pywebpush.webpush") as wp:
            push._deliver([self.sub.pk], {"title": "t"})
        self.assertEqual(wp.call_args.kwargs["headers"], {"Urgency": "high"})

    def test_one_dead_device_does_not_stop_the_others(self):
        other = PushSubscription.objects.create(user=self.u, endpoint=GOOD + "/r2", p256dh="BPk" + "y" * 40, auth="b" * 16)
        gone = self._err(410)
        def fake(subscription_info, **kw):
            if subscription_info["endpoint"].endswith("/r"):
                raise gone
            return "ok"
        with mock.patch("pywebpush.webpush", side_effect=fake):
            sent, attempted = push._deliver([self.sub.pk, other.pk], {"title": "t"})
        self.assertEqual((sent, attempted), (1, 2))
        self.assertFalse(PushSubscription.objects.filter(pk=self.sub.pk).exists()); self.assertTrue(PushSubscription.objects.filter(pk=other.pk).exists())

    def test_a_notice_that_reached_nobody_is_queued_again_a_few_times_only(self):
        a = Announcement.objects.create(title="Retry me", category="announcement", is_published=True, approval_status="approved",
                                        published_at=timezone.now() - timedelta(minutes=1))
        with mock.patch("pywebpush.webpush", side_effect=self._err(500)):
            a.refresh_from_db()
            self.assertIsNone(a.push_sent_at)                                              # first try failed everywhere: back in the queue
            for _ in range(3):
                push.send_due_notices(); a.refresh_from_db()
        self.assertIsNotNone(a.push_sent_at)                                               # after 3 re-tries it stops, so it can never loop forever

    def test_a_notice_that_was_delivered_is_not_queued_again(self):
        with mock.patch("pywebpush.webpush"):
            a = Announcement.objects.create(title="Fine", category="announcement", is_published=True, approval_status="approved",
                                            published_at=timezone.now() - timedelta(minutes=1))
        a.refresh_from_db(); self.assertIsNotNone(a.push_sent_at)

    def test_the_service_worker_recovers_a_replaced_subscription_and_always_alerts(self):
        c = Client(); js = c.get("/service-worker.js").content.decode()
        self.assertIn("pushsubscriptionchange", js); self.assertIn("renotify", js)
