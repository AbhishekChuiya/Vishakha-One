"""Update 49: sign people out of every device (everyone at once, or one person)."""
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from portal import sessions
from portal.test_batchb import person


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = person("97000001", superuser=True)
        self.c = Client()
        self.c.force_login(self.admin)


class SignOutTests(Base):
    def setUp(self):
        super().setUp()
        self.emp = person("97000010")
        self.others = []
        for _ in range(2):
            c = Client()
            c.force_login(self.emp)
            self.others.append(c)

    def alive(self, c):
        return c.get("/").status_code == 200

    def test_counts(self):
        self.c.get("/")
        self.assertEqual(sessions.count_sessions(), (3, 2))

    def test_sign_out_everyone_keeps_the_administrator(self):
        r = self.c.post(reverse("content_manager:security_signout_all"), {"confirm": "yes"}, follow=True)
        self.assertContains(r, "signed out")
        self.assertTrue(self.alive(self.c))
        self.assertFalse(any(self.alive(c) for c in self.others))

    def test_needs_confirmation(self):
        self.c.post(reverse("content_manager:security_signout_all"), {})
        self.assertTrue(all(self.alive(c) for c in self.others))

    def test_sign_out_one_person_on_all_devices(self):
        r = self.c.post(reverse("content_manager:signout_person"), {"user_id": self.emp.pk}, follow=True)
        self.assertContains(r, "signed out on 2 devices")
        self.assertFalse(any(self.alive(c) for c in self.others))
        self.assertTrue(self.alive(self.c))

    def test_signing_yourself_out_keeps_this_browser(self):
        other = Client()
        other.force_login(self.admin)
        self.c.post(reverse("content_manager:signout_person"), {"user_id": self.admin.pk})
        self.assertTrue(self.alive(self.c))
        self.assertFalse(self.alive(other))

    def test_only_a_super_admin_can_do_this(self):
        hr = Client()
        hr.force_login(person("97000011", "HR"))
        for name, data in (("security_signout_all", {"confirm": "yes"}), ("signout_person", {"user_id": self.emp.pk})):
            self.assertEqual(hr.post(reverse("content_manager:" + name), data).status_code, 403, name)
        self.assertTrue(all(self.alive(c) for c in self.others))

    def test_get_is_not_allowed(self):
        self.assertEqual(self.c.get(reverse("content_manager:security_signout_all")).status_code, 405)

    def test_expired_sessions_are_not_counted(self):
        Session.objects.all().update(expire_date="2000-01-01T00:00:00Z")
        self.assertEqual(sessions.count_sessions(), (0, 0))
