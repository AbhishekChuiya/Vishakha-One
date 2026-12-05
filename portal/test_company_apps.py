import os

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.test import TestCase

from employees.models import EmployeeProfile
from portal.company_apps import APPLICATIONS
from portal.models import CompanyApplication

User = get_user_model()

EXPECTED = {
    "Vishakha Group": "https://www.vishakha.com/",
    "VRPL IOT": "http://vrpliot.vishakhagroup.com:8080/",
    "Quest2Travel": "https://quest2travel.in/vishakha",
    "Legatrix": "https://prod.legatrix.in/Legatrix-Vishakha-Live/",
    "Service Excellence Portal": "https://vresolved.vishakhapolyfab.com/",
    "Odoo": "https://odoo.vishakhapolyfab.com/web/database/selector",
    "PeopleStrong": "https://vishakha.peoplestrong.com/altLogin.jsf",
    "CLMS": "http://labourworks.vishakhagroup.com:251/labourworks/Login.aspx",
    "Gyaanshala": "https://gyaanshala.percipio.com/login?state=/#/",
    "SAP Fiori": "https://vpplwebwdp.vishakhapolyfab.com:44300/sap/bc/ui2/flp",
    "ProcureGenie": "https://vishakhavendors.procuregenie.com/login",
    "SAP Business One": "https://sapserver:8100/dispatcher/",
    "Shiksha": "https://shiksha.vishakha.live:5001/",
}


class OfficialAppsTests(TestCase):
    def test_migration_set_every_link(self):
        for name, url in EXPECTED.items():
            self.assertEqual(CompanyApplication.objects.get(name=name).url, url, name)

    def test_rerun_is_idempotent_and_keeps_other_apps(self):
        CompanyApplication.objects.create(name="Custom Tool", url="https://example.com")
        n = CompanyApplication.objects.count()
        call_command("update_company_apps", verbosity=0)
        self.assertEqual(CompanyApplication.objects.count(), n)
        self.assertTrue(CompanyApplication.objects.filter(name="Custom Tool").exists())
        self.assertEqual(CompanyApplication.objects.filter(name="Shiksha").count(), 1)

    def test_old_names_are_renamed_not_duplicated(self):
        CompanyApplication.objects.filter(name="Legatrix").update(name="Legratrix")
        CompanyApplication.objects.filter(name="Gyaanshala").update(name="GyaanShala")
        call_command("update_company_apps", verbosity=0)
        self.assertEqual(CompanyApplication.objects.filter(name__iexact="legatrix").count(), 1)
        self.assertFalse(CompanyApplication.objects.filter(name="Legratrix").exists())
        self.assertEqual(CompanyApplication.objects.filter(name__iexact="gyaanshala").count(), 1)

    def test_every_logo_file_exists(self):
        for name, _, _, _, _, icon in APPLICATIONS:
            if icon:
                self.assertIsNotNone(finders.find(f"assets/apps/{icon}"), icon)
            app = CompanyApplication.objects.get(name=name)
            if icon:
                self.assertEqual(app.icon_path, f"assets/apps/{icon}")
        self.assertEqual(CompanyApplication.objects.get(name="Shiksha").icon_path, CompanyApplication.objects.get(name="Service Excellence Portal").icon_path)

    def test_uploaded_logo_is_replaced_by_the_official_one(self):
        CompanyApplication.objects.filter(name="PeopleStrong").update(logo="app_logos/old.png")
        call_command("update_company_apps", verbosity=0)
        self.assertFalse(CompanyApplication.objects.get(name="PeopleStrong").logo)

    def test_apps_page_shows_logos_and_favicon_on_every_shell(self):
        u = User.objects.create_user("90009999", password="pw-apps-12345-x")
        EmployeeProfile.objects.create(user=u, employee_id="90009999", company_email="apps9@vishakha.com")
        self.client.force_login(u)
        page = self.client.get("/apps/")
        for icon in ("peoplestrong.png", "clms.png", "legatrix.png", "gyaan.png", "vrpl_iot.png", "quest.png"):
            self.assertContains(page, icon)
        self.assertContains(page, "favicons/favicon.ico")
        self.client.logout()
        for url in ("/accounts/login/", "/content-manager/login/"):
            self.assertContains(self.client.get(url, follow=True), "favicons/favicon.ico", msg_prefix=url)
        self.assertContains(self.client.get("/accounts/login/"), "favicon-32x32.png")

    def test_favicon_files_exist(self):
        for n in ("favicon.ico", "favicon-16x16.png", "favicon-32x32.png", "favicon-96x96.png", "apple-icon-180x180.png"):
            self.assertIsNotNone(finders.find(f"favicons/{n}"), n)
