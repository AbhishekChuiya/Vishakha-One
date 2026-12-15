from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model

from employees.models import EmployeeProfile, EmailDelivery
from portal import ratelimit
from portal.models import RateHit

User = get_user_model()
PUBLIC = {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_FORWARDED_FOR": "8.8.4.4"}


class RealIpTests(TestCase):
    def req(self, **meta):
        from django.test import RequestFactory
        return RequestFactory().get("/", **meta)

    def test_private_firewall_address_is_ignored(self):
        self.assertIsNone(ratelimit.real_ip(self.req(REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="192.168.21.5")))
        self.assertIsNone(ratelimit.real_ip(self.req(REMOTE_ADDR="192.168.21.5")))

    def test_public_address_is_used_and_forged_first_entry_is_not(self):
        self.assertEqual(ratelimit.real_ip(self.req(REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="1.1.1.1, 8.8.4.4")), "8.8.4.4")
        self.assertEqual(ratelimit.real_ip(self.req(REMOTE_ADDR="9.9.9.9")), "9.9.9.9")


class ResetLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        u = User.objects.create_user("rl1", password="Old-Password-7391-abc")
        EmployeeProfile.objects.create(user=u, employee_id="RL001", company_email="rl.one@vishakha.com")

    def ask(self, ident, **meta):
        return self.client.post(reverse("accounts:password_reset"), {"identifier": ident}, **meta)

    def test_per_identifier_limit_keeps_the_same_page_but_stops_mail(self):
        for _ in range(8):
            r = self.ask("RL001")
            self.assertRedirects(r, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 5)

    def test_per_public_address_limit_returns_429(self):
        codes = [self.ask("nobody@vishakha.com", **PUBLIC).status_code for _ in range(17)]
        self.assertEqual(codes[:15], [302] * 15)
        self.assertEqual(codes[15], 429)
        self.assertEqual(self.ask("nobody@vishakha.com").status_code, 302)       # a different (hidden) address is not blocked

    def test_hidden_firewall_address_never_blocks_everyone(self):
        meta = {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_FORWARDED_FOR": "192.168.21.5"}
        codes = {self.ask("x%d@vishakha.com" % i, **meta).status_code for i in range(20)}
        self.assertEqual(codes, {302})

    def test_site_wide_limit(self):
        for i in range(150):
            RateHit.objects.create(bucket="reset-all", key="all")
        self.assertEqual(self.ask("RL001").status_code, 429)


class LoginAndMailCapTests(TestCase):
    def test_login_per_address_limit(self):
        url = reverse("accounts:login")
        codes = [self.client.post(url, {"identifier": "a", "password": "b"}, **PUBLIC).status_code for _ in range(42)]
        self.assertEqual(codes.count(429), 2)
        self.assertEqual(codes[0], 200)

    def test_site_wide_mail_cap(self):
        for i in range(300):
            EmailDelivery.objects.create(purpose="registration", recipient=f"u{i}@vishakha.com", status="sent")
        u = User.objects.create_user("rl2", password="Old-Password-7391-abc")
        EmployeeProfile.objects.create(user=u, employee_id="RL002", company_email="rl.two@vishakha.com")
        self.client.post(reverse("accounts:password_reset"), {"identifier": "RL002"})
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(EmailDelivery.objects.filter(recipient="rl.two@vishakha.com", status="throttled").exists())
