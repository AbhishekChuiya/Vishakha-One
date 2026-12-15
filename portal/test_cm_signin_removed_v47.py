from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from employees.models import EmployeeProfile

User = get_user_model()
PW = "Strong-Test-Pass-7391-x"


def person(eid, superuser=False):
    u = User.objects.create_user(eid, f"{eid.lower()}@vishakha.com", PW, is_superuser=superuser, is_staff=superuser)
    EmployeeProfile.objects.create(user=u, employee_id=eid, company_email=f"{eid.lower()}@vishakha.com")
    return u


class ContentManagerSignInRemovedTests(TestCase):
    def test_signed_out_visitor_is_sent_to_the_employee_sign_in(self):
        r = self.client.get("/content-manager/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/accounts/login/?next=/content-manager/"), r["Location"])

    def test_old_sign_in_address_redirects_and_never_signs_anyone_in(self):
        person("CMX1", superuser=True)
        r = self.client.post("/content-manager/login/", {"username": "CMX1", "password": PW})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r["Location"])
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_next_on_the_old_address_is_kept_only_inside_content_manager(self):
        r = self.client.get("/content-manager/login/?next=/content-manager/feedback/")
        self.assertIn("next=%2Fcontent-manager%2Ffeedback%2F", r["Location"])
        r = self.client.get("/content-manager/login/?next=https://evil.example/x")
        self.assertIn("next=%2Fcontent-manager%2F", r["Location"])
        self.assertNotIn("evil", r["Location"])

    def test_employee_sign_in_with_next_lands_in_content_manager(self):
        person("CMX2", superuser=True)
        r = self.client.post(reverse("accounts:login"), {"identifier": "CMX2", "password": PW, "next": "/content-manager/"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], "/content-manager/")
        self.assertEqual(self.client.get("/content-manager/").status_code, 200)

    def test_signing_out_of_content_manager_goes_to_the_employee_sign_in(self):
        self.client.force_login(person("CMX3", superuser=True))
        r = self.client.post(reverse("content_manager:logout"))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].endswith(reverse("accounts:login")))

    def test_employee_sign_in_page_has_no_content_manager_link(self):
        r = self.client.get(reverse("accounts:login"))
        self.assertNotContains(r, "Content Manager sign in")
        self.assertNotContains(r, "/content-manager/login/")

    def test_portal_menu_still_links_to_content_manager_for_managers(self):
        self.client.force_login(person("CMX4", superuser=True))
        self.assertContains(self.client.get("/"), reverse("content_manager:dashboard"))
