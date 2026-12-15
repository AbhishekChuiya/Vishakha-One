"""Update 49: two-step sign-in for /admin/, longest sign-in time, signing people out of every device."""
import time

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from portal import mfa, sessions, totp
from portal.models import AdminMFA, SecuritySettings
from portal.test_batchb import person

User = get_user_model()


def current_code(secret):
    return totp.code_for_step(secret, totp.current_step())


class TotpTests(TestCase):
    SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"      # ASCII "12345678901234567890", the RFC 6238 test key

    def test_rfc6238_vectors(self):
        # RFC 6238 appendix B (SHA-1), last 6 digits of the 8-digit codes
        for t, expected in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037")):
            self.assertEqual(totp.code_for_step(self.SECRET, t // 30), expected)

    def test_code_cannot_be_used_twice_and_window_is_one_step(self):
        now = 1_700_000_000
        step = totp.current_step(now)
        code = totp.code_for_step(self.SECRET, step)
        self.assertEqual(totp.verify(self.SECRET, code, 0, now=now), step)
        self.assertIsNone(totp.verify(self.SECRET, code, step, now=now))                      # replay
        self.assertEqual(totp.verify(self.SECRET, totp.code_for_step(self.SECRET, step - 1), 0, now=now), step - 1)
        self.assertIsNone(totp.verify(self.SECRET, totp.code_for_step(self.SECRET, step - 3), 0, now=now))   # too old
        self.assertIsNone(totp.verify(self.SECRET, "12345", 0, now=now))
        self.assertIsNone(totp.verify(self.SECRET, "abcdef", 0, now=now))

    def test_secret_and_uri(self):
        s = totp.new_secret()
        self.assertEqual(len(s), 32)
        self.assertIn("secret=" + s, totp.uri(s, "a@vishakha.com"))
        self.assertNotEqual(totp.new_secret(), s)


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = person("97000001", superuser=True)
        self.c = Client()
        self.c.force_login(self.admin)


class AdminGateTests(Base):
    def test_staff_without_device_is_sent_to_setup(self):
        r = self.c.get("/admin/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/mfa/setup/", r["Location"])

    def test_setup_flow_then_admin_opens(self):
        page = self.c.get(reverse("accounts_mfa_setup"))
        self.assertContains(page, "otpauth")  # the add-to-app link / key is shown
        device = AdminMFA.objects.get(user=self.admin)
        self.assertFalse(device.is_active)
        bad = self.c.post(reverse("accounts_mfa_setup"), {"code": "000000"})
        self.assertContains(bad, "not right")
        self.assertFalse(AdminMFA.objects.get(user=self.admin).is_active)
        ok = self.c.post(reverse("accounts_mfa_setup"), {"code": current_code(device.secret)})
        self.assertEqual(ok.status_code, 200)
        device.refresh_from_db()
        self.assertTrue(device.is_active)
        self.assertEqual(len(device.recovery_hashes), mfa.CODES)
        self.assertEqual(self.c.get("/admin/").status_code, 200)

    def enroll(self):
        device = AdminMFA.objects.create(user=self.admin, secret=totp.new_secret())
        from django.utils import timezone
        device.confirmed_at = timezone.now()
        device.save()
        return device

    def test_next_sign_in_needs_a_code(self):
        device = self.enroll()
        r = self.c.get("/admin/")
        self.assertIn("/admin/mfa/verify/", r["Location"])
        wrong = self.c.post(reverse("accounts_mfa_verify"), {"code": "123456"})
        self.assertContains(wrong, "not right")
        self.assertIn("/admin/mfa/verify/", self.c.get("/admin/")["Location"])
        good = self.c.post(reverse("accounts_mfa_verify"), {"code": current_code(device.secret), "next": "/admin/auth/user/"})
        self.assertEqual(good.status_code, 302)
        self.assertEqual(good["Location"], "/admin/auth/user/")
        self.assertEqual(self.c.get("/admin/").status_code, 200)

    def test_a_used_code_cannot_be_used_in_a_second_browser(self):
        device = self.enroll()
        code = current_code(device.secret)
        self.c.post(reverse("accounts_mfa_verify"), {"code": code})
        other = Client()
        other.force_login(self.admin)
        r = other.post(reverse("accounts_mfa_verify"), {"code": code})
        self.assertContains(r, "not right")

    def test_recovery_code_works_once(self):
        device = self.enroll()
        plain, hashed = mfa._new_recovery_codes()
        device.recovery_hashes = hashed
        device.save()
        r = self.c.post(reverse("accounts_mfa_verify"), {"code": plain[0]})
        self.assertEqual(r.status_code, 302)
        device.refresh_from_db()
        self.assertEqual(len(device.recovery_hashes), mfa.CODES - 1)
        again = Client()
        again.force_login(self.admin)
        self.assertContains(again.post(reverse("accounts_mfa_verify"), {"code": plain[0]}), "not right")
        # lower-case and without the dash is accepted too
        third = Client()
        third.force_login(self.admin)
        self.assertEqual(third.post(reverse("accounts_mfa_verify"), {"code": plain[1].replace("-", "").lower()}).status_code, 302)

    def test_wrong_codes_are_limited(self):
        self.enroll()
        for _ in range(8):
            self.c.post(reverse("accounts_mfa_verify"), {"code": "111111"})
        r = self.c.post(reverse("accounts_mfa_verify"), {"code": "111111"})
        self.assertEqual(r.status_code, 429)

    def test_open_redirect_is_refused(self):
        device = self.enroll()
        r = self.c.post(reverse("accounts_mfa_verify"), {"code": current_code(device.secret), "next": "https://evil.example/"})
        self.assertEqual(r["Location"], "/admin/")

    def test_people_who_are_not_staff_and_other_areas_are_not_affected(self):
        e = Client()
        e.force_login(person("97000002"))
        self.assertEqual(e.get("/").status_code, 200)
        self.assertEqual(self.c.get("/content-manager/").status_code, 200)          # superadmin, no code needed here
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_anonymous_is_not_sent_to_mfa(self):
        r = Client().get("/admin/")
        self.assertNotIn("/mfa/", r.get("Location", ""))

    @override_settings(ADMIN_MFA_REQUIRED=False)
    def test_emergency_switch_off(self):
        self.assertEqual(self.c.get("/admin/").status_code, 200)

    def test_verify_page_without_device_goes_to_setup(self):
        self.assertIn("/admin/mfa/setup/", self.c.get(reverse("accounts_mfa_verify"))["Location"])

    def test_pages_need_sign_in(self):
        self.assertEqual(Client().get(reverse("accounts_mfa_setup")).status_code, 302)
        self.assertEqual(Client().get(reverse("accounts_mfa_verify")).status_code, 302)

    def test_pages_are_not_cached(self):
        self.assertIn("no-store", self.c.get(reverse("accounts_mfa_setup"))["Cache-Control"])


class LifetimeTests(Base):
    def stamp(self, seconds_ago):
        s = self.c.session
        s[sessions.LOGIN_AT] = int(time.time()) - seconds_ago
        s.save()

    def test_default_is_12_hours(self):
        self.assertEqual(SecuritySettings.current().max_session_hours, 12)

    def test_sign_in_stamps_the_start_time(self):
        c = Client()
        r = c.post("/accounts/login/", {"identifier": "97000001", "password": "x"})  # wrong password: no stamp, just no crash
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(sessions.LOGIN_AT, c.session)
        from portal.test_batchb import PW
        person("97000003")
        c2 = Client()
        c2.post("/accounts/login/", {"identifier": "97000003", "password": PW})
        self.assertIn(sessions.LOGIN_AT, c2.session)

    def test_old_sign_in_is_ended(self):
        self.stamp(13 * 3600)
        r = self.c.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])
        self.assertEqual(self.c.get("/").status_code, 302)       # really signed out now

    def test_recent_sign_in_is_kept(self):
        self.stamp(3 * 3600)
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_zero_switches_it_off(self):
        cfg = SecuritySettings.current()
        cfg.max_session_hours = 0
        cfg.save()
        self.stamp(500 * 3600)
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_a_sign_in_without_a_start_time_is_counted_from_now(self):
        s = self.c.session
        s.pop(sessions.LOGIN_AT, None)
        s.save()
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertIn(sessions.LOGIN_AT, self.c.session)

    def test_background_requests_get_401_not_a_redirect(self):
        self.stamp(13 * 3600)
        r = self.c.get("/notifications/feed/")
        self.assertEqual(r.status_code, 401)

    def test_setting_is_validated_and_saved(self):
        r = self.c.post(reverse("content_manager:security"), {"max_attempts": 5, "lockout_minutes": 15, "idle_timeout_minutes": 60, "max_session_hours": 500})
        self.assertContains(r, "168")
        self.c.post(reverse("content_manager:security"), {"max_attempts": 5, "lockout_minutes": 15, "idle_timeout_minutes": 60, "max_session_hours": 8})
        self.assertEqual(SecuritySettings.current().max_session_hours, 8)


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
        for name, data in (("security_signout_all", {"confirm": "yes"}), ("signout_person", {"user_id": self.emp.pk}), ("mfa_reset", {"user_id": self.admin.pk})):
            self.assertEqual(hr.post(reverse("content_manager:" + name), data).status_code, 403, name)
        self.assertTrue(all(self.alive(c) for c in self.others))

    def test_get_is_not_allowed(self):
        self.assertEqual(self.c.get(reverse("content_manager:security_signout_all")).status_code, 405)

    def test_expired_sessions_are_not_counted(self):
        Session.objects.all().update(expire_date="2000-01-01T00:00:00Z")
        self.assertEqual(sessions.count_sessions(), (0, 0))


class ResetTests(Base):
    def test_reset_removes_the_device_and_they_set_up_again(self):
        other = person("97000020", superuser=True)
        from django.utils import timezone
        AdminMFA.objects.create(user=other, secret=totp.new_secret(), confirmed_at=timezone.now())
        r = self.c.post(reverse("content_manager:mfa_reset"), {"user_id": other.pk}, follow=True)
        self.assertContains(r, "was reset")
        self.assertFalse(AdminMFA.objects.filter(user=other).exists())
        c = Client()
        c.force_login(other)
        self.assertIn("/admin/mfa/setup/", c.get("/admin/")["Location"])

    def test_security_page_lists_staff_and_state(self):
        r = self.c.get(reverse("content_manager:security"))
        self.assertContains(r, "Not set up")
        self.assertContains(r, "Longest a sign-in may last")
        self.assertContains(r, "signed in on")
