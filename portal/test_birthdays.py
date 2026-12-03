"""Birthdays: spreadsheet upload, dashboard, likes."""
import io
from datetime import date, timedelta

import openpyxl
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub import birthday_import as bi, roles
from contenthub.models import Birthday, BirthdayLike
from employees.models import EmployeeProfile

User = get_user_model()
PW = "Birthday-Test-Pass-6623-x"


def xlsx(rows, header=("Employee ID", "Name", "Department", "Date of Birth")):
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    b = io.BytesIO(); wb.save(b); return b.getvalue()


def emp(name, **kw):
    u = User.objects.create_user(name, password=PW, email=f"{name}@vishakha.com", **kw)
    EmployeeProfile.objects.create(user=u, employee_id=name, company_email=f"{name}@vishakha.com")
    return u


class ParserTests(SimpleTestCase):
    def test_many_date_styles_and_year_is_dropped(self):
        csv = ("Employee ID,Name,Dept,DOB\n"
               "E1,Asha,HR,14-Mar-1990\nE2,Ravi,IT,14/03/1991\nE3,Meena,Fin,1992-07-21\nE4,Karan,Ops,21 July\nE5,Leap,HR,29-Feb-1996\n"
               "E6,Sam,HR,5-Dec\n").encode()
        rows = {r["employee_id"]: (r["month"], r["day"]) for r in bi.parse_upload("b.csv", csv).rows}
        self.assertEqual(rows, {"E1": (3, 14), "E2": (3, 14), "E3": (7, 21), "E4": (7, 21), "E5": (2, 29), "E6": (12, 5)})

    def test_excel_dates_serials_and_heading_synonyms(self):
        data = xlsx([("E1", "Asha", "HR", date(1990, 3, 14)), ("", "Ravi", "IT", 33000)], header=("Emp Code", "Employee Name", "Division", "Birthday"))
        rows = bi.parse_upload("b.xlsx", data).rows
        self.assertEqual((rows[0]["month"], rows[0]["day"]), (3, 14))
        self.assertEqual(rows[1]["name"], "Ravi")

    def test_bad_rows_are_skipped_with_clear_messages(self):
        csv = b"Name,Date of Birth\nGood,01-Jan\n,02-Jan\nBadDate,not a date\nImpossible,31-Feb\n"
        res = bi.parse_upload("b.csv", csv)
        self.assertEqual([r["name"] for r in res.rows], ["Good"])
        self.assertEqual(len(res.warnings), 3)

    def test_unusable_files(self):
        for name, data, text in (("b.txt", b"x", "Excel (.xlsx) or CSV"), ("b.csv", b"Foo,Bar\n1,2\n", "Could not find the table"),
                                 ("b.csv", b"Name,DOB\n", "No people"), ("b.xlsx", b"not a zip", "valid Excel")):
            with self.assertRaises(bi.ImportProblem) as cm:
                bi.parse_upload(name, data)
            self.assertIn(text, str(cm.exception))

    def test_sample_file_parses(self):
        data, name, _ = bi.build_sample()
        self.assertEqual(len(bi.parse_upload(name, data).rows), 3)


class BirthdayModelTests(TestCase):
    def test_leap_day_is_celebrated_on_28_feb_in_other_years(self):
        p = Birthday.objects.create(person_name="Leap", month=2, day=29)
        self.assertEqual(p.date_in(2027), date(2027, 2, 28)); self.assertEqual(p.date_in(2028), date(2028, 2, 29))
        self.assertEqual(p.next_date(date(2027, 3, 1)), date(2028, 2, 29))

    def test_next_date_rolls_to_next_year(self):
        p = Birthday.objects.create(person_name="Early", month=1, day=2)
        self.assertEqual(p.next_date(date(2026, 12, 20)), date(2027, 1, 2))

    def test_apply_rows_updates_without_duplicates_and_can_replace(self):
        rows = [{"name": "A", "employee_id": "E1", "department": "HR", "month": 3, "day": 14},
                {"name": "B", "employee_id": "", "department": "", "month": 5, "day": 5}]
        self.assertEqual(bi.apply_rows(rows), (2, 0, 0))
        rows[0]["month"] = 4
        self.assertEqual(bi.apply_rows(rows), (0, 2, 0))
        self.assertEqual(Birthday.objects.count(), 2); self.assertEqual(Birthday.objects.get(employee_id="E1").month, 4)
        self.assertEqual(bi.apply_rows(rows[:1], replace_all=True), (0, 1, 1))
        self.assertEqual(Birthday.objects.count(), 1)


class UploadViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        roles.sync_groups()

    def setUp(self):
        self.hr = User.objects.create_user("hr_user", password=PW); self.hr.groups.add(Group.objects.get(name="HR"))
        self.c = Client(); self.c.force_login(self.hr)
        self.url = reverse("content_manager:birthdays")

    def test_hr_uploads_a_spreadsheet_and_sees_the_list(self):
        r = self.c.post(self.url, {"action": "upload", "file": SimpleUploadedFile("b.xlsx", xlsx([("E1", "Asha Rao", "HR", date(1990, 3, 14))]))}, follow=True)
        self.assertContains(r, "1 added")
        self.assertContains(self.c.get(self.url), "Asha Rao")
        self.assertEqual(Birthday.objects.get().year if hasattr(Birthday, "year") else 0, 0)       # no year of birth stored anywhere

    def test_bad_file_shows_a_friendly_error_and_changes_nothing(self):
        r = self.c.post(self.url, {"action": "upload", "file": SimpleUploadedFile("b.csv", b"nothing,useful\n1,2\n")}, follow=True)
        self.assertContains(r, "Could not find the table")
        self.assertEqual(Birthday.objects.count(), 0)

    def test_add_delete_and_sample_and_permissions(self):
        self.c.post(self.url, {"action": "add", "person_name": "Solo", "employee_id": "s1", "department": "IT", "day": 9, "month": 9})
        p = Birthday.objects.get(); self.assertEqual(p.employee_id, "S1")
        self.c.post(self.url, {"action": "add", "person_name": "Bad", "day": 31, "month": 2})
        self.assertEqual(Birthday.objects.count(), 1)
        self.assertEqual(self.c.get(reverse("content_manager:birthdays_sample")).status_code, 200)
        self.c.post(self.url, {"action": "delete", "pk": p.pk}); self.assertEqual(Birthday.objects.count(), 0)
        outsider = User.objects.create_user("nobody", password=PW); c = Client(); c.force_login(outsider)
        self.assertEqual(c.get(self.url).status_code, 403)
        self.assertEqual(c.post(self.url, {"action": "add", "person_name": "X", "day": 1, "month": 1}).status_code, 403)


class DashboardAndLikeTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.viewer = emp("90013001"); self.celebrant = emp("90013002", first_name="Neha")
        self.c = Client(); self.c.force_login(self.viewer)
        self.p = Birthday.objects.create(person_name="Neha Shah", employee_id="90013002", department="Finance", month=self.today.month, day=self.today.day)
        tomorrow = self.today + timedelta(days=1)
        Birthday.objects.create(person_name="Tomorrow Person", month=tomorrow.month, day=tomorrow.day)
        far = self.today + timedelta(days=40)
        Birthday.objects.create(person_name="Far Away", month=far.month, day=far.day)
        Birthday.objects.create(person_name="Hidden Person", month=self.today.month, day=self.today.day, is_active=False)

    def test_dashboard_shows_today_and_this_week_only(self):
        page = self.c.get("/").content.decode()
        self.assertIn("Neha Shah", page); self.assertIn("Tomorrow Person", page)
        self.assertNotIn("Far Away", page); self.assertNotIn("Hidden Person", page)
        self.assertNotIn("birth year", page.lower())

    def test_birthdays_page_groups(self):
        page = self.c.get("/birthdays/").content.decode()
        self.assertIn("Neha Shah", page); self.assertIn("Tomorrow Person", page)
        self.assertIn("Today", page); self.assertIn("Next 7 days", page)

    def test_like_toggle_counts_and_is_per_person(self):
        url = reverse("portal:birthday_like", args=[self.p.pk])
        r = self.c.post(url).json(); self.assertEqual((r["liked"], r["count"]), (True, 1))
        other = emp("90013003"); c2 = Client(); c2.force_login(other)
        self.assertEqual(c2.post(url).json()["count"], 2)
        self.assertIn(">2<", self.c.get("/").content.decode().replace(" ", "").replace("\n", ""))
        r = self.c.post(url).json(); self.assertEqual((r["liked"], r["count"]), (False, 1))

    def test_cannot_like_early_own_or_by_get(self):
        tomorrow = Birthday.objects.get(person_name="Tomorrow Person")
        self.assertEqual(self.c.post(reverse("portal:birthday_like", args=[tomorrow.pk])).status_code, 400)
        mine = Client(); mine.force_login(self.celebrant)
        self.assertEqual(mine.post(reverse("portal:birthday_like", args=[self.p.pk])).status_code, 400)
        self.assertEqual(self.c.get(reverse("portal:birthday_like", args=[self.p.pk])).status_code, 405)
        self.assertEqual(BirthdayLike.objects.count(), 0)

    def test_celebrant_sees_happy_birthday_and_photo_hook(self):
        mine = Client(); mine.force_login(self.celebrant)
        self.assertIn("Happy birthday!", mine.get("/").content.decode())

    def test_likes_start_fresh_each_year(self):
        BirthdayLike.objects.create(user=self.viewer, birthday=self.p, year=self.today.year - 1)
        self.assertEqual(self.c.post(reverse("portal:birthday_like", args=[self.p.pk])).json()["count"], 1)
        self.assertEqual(BirthdayLike.objects.count(), 2)

    def test_menu_has_birthdays_and_quick_find_is_gone(self):
        page = self.c.get("/").content.decode()
        self.assertIn(reverse("portal:birthdays"), page)
        self.assertNotIn("Quick find", page)
        self.assertIn("News &amp; Announcements", page)
