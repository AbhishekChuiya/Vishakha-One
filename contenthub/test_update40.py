"""Update 40: Super Admin role that cannot be removed, and employee feedback."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.test import Client, TestCase
from django.urls import reverse

from contenthub import roles
from contenthub.models import ContentNotification
from portal.models import Feedback
from portal.test_batchb import person

User = get_user_model()


def login(user):
    c = Client(); c.force_login(user); return c


class SuperAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.sa = login(person('su_boss', superuser=True))
        self.save = reverse('content_manager:team_access_save')

    def test_a_super_admin_can_make_someone_a_super_admin(self):
        u = person('su_new', roles.HR)
        self.sa.post(self.save, {'user_id': u.pk, 'superadmin': '1'})
        u.refresh_from_db(); self.assertTrue(u.is_superuser and u.is_staff)
        self.assertEqual(roles.role_label(u), 'Super Admin')

    def test_nobody_else_can_make_a_super_admin(self):
        hr = login(person('su_hr', roles.HR, roles.APPROVER_ROLE)); u = person('su_t')
        self.assertEqual(hr.post(self.save, {'user_id': u.pk, 'superadmin': '1'}).status_code, 403)
        u.refresh_from_db(); self.assertFalse(u.is_superuser)

    def test_the_team_page_locks_existing_super_admins(self):
        person('su_staff', roles.HR)
        html = self.sa.get(reverse('content_manager:team_access')).content.decode()
        self.assertIn('cannot be removed from the portal', html)
        self.assertEqual(html.count('name="superadmin"'), 1)                 # only the ordinary person has the box; the Super Admin is locked

    def test_a_super_admin_cannot_be_demoted_deactivated_or_deleted(self):
        other = person('su_other', superuser=True)
        other.is_superuser = False
        with self.assertRaises(PermissionDenied), transaction.atomic():
            other.save()
        other = User.objects.get(pk=other.pk); other.is_active = False
        with self.assertRaises(PermissionDenied), transaction.atomic():
            other.save()
        with self.assertRaises(PermissionDenied), transaction.atomic():
            User.objects.get(pk=other.pk).delete()
        self.assertTrue(User.objects.get(pk=other.pk).is_superuser)

    def test_normal_saves_of_a_super_admin_still_work(self):
        u = User.objects.get(username='su_boss'); u.first_name = 'Boss'; u.save()
        from django.utils import timezone
        u.last_login = timezone.now(); u.save(update_fields=['last_login'])

    def test_it_can_still_revoke_from_the_server_command_line(self):
        other = person('su_it', superuser=True)
        with mock.patch.dict('os.environ', {'VONE_ALLOW_SUPERADMIN_REVOKE': '1'}):
            other.is_superuser = False; other.save()
        self.assertFalse(User.objects.get(pk=other.pk).is_superuser)

    def test_django_admin_locks_the_super_admin_fields(self):
        boss = User.objects.get(username='su_boss')
        r = self.sa.get(reverse('admin:auth_user_change', args=[boss.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('name="is_superuser"', r.content.decode()); self.assertNotIn('name="is_active"', r.content.decode())
        self.assertEqual(self.sa.post(reverse('admin:auth_user_delete', args=[boss.pk]), {'post': 'yes'}).status_code, 403)
        normal = person('su_normal')
        self.assertIn('name="is_superuser"', self.sa.get(reverse('admin:auth_user_change', args=[normal.pk])).content.decode())


class FeedbackTests(TestCase):
    def setUp(self):
        cache.clear()
        self.emp = person('fb_emp'); self.c = login(self.emp)
        self.url = reverse('portal:feedback')
        self.hr = person('fb_hr', roles.HR); self.sa = person('fb_sa', superuser=True)
        self.recep = person('fb_rec', roles.RECEPTION)

    def send(self, **kw):
        data = {'category': 'idea', 'message': 'Please add a holiday calendar to the home page.', **kw}
        return self.c.post(self.url, data)

    def test_employee_can_send_feedback_and_sees_it_in_my_feedback(self):
        r = self.send(rating='4')
        self.assertEqual(r.status_code, 302)
        fb = Feedback.objects.get(); self.assertEqual((fb.user, fb.employee_id, fb.rating, fb.category, fb.status), (self.emp, 'FB_EMP', 4, 'idea', 'new'))
        self.assertContains(self.c.get(self.url), 'holiday calendar')

    def test_the_page_is_for_signed_in_people_only(self):
        self.assertEqual(Client().get(self.url).status_code, 302)
        self.assertEqual(Client().post(self.url, {'category': 'idea', 'message': 'x' * 20}).status_code, 302)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_the_employee_menu_links_to_feedback(self):
        self.assertContains(self.c.get(reverse('portal:home')), self.url)

    def test_bad_input_is_refused_with_a_reason(self):
        self.assertContains(self.send(message='short'), 'at least 10 characters', status_code=400)
        self.assertContains(self.send(category='hack'), 'choose what your feedback', status_code=400)
        self.assertContains(self.send(rating='9'), '1 to 5 stars', status_code=400)
        self.assertContains(self.send(message='x' * 2001), 'under 2000', status_code=400)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_anonymous_feedback_stores_no_identity(self):
        self.send(anonymous='1')
        fb = Feedback.objects.get()
        self.assertTrue(fb.is_anonymous); self.assertIsNone(fb.user); self.assertEqual((fb.name, fb.employee_id), ('', ''))
        self.assertNotContains(self.c.get(self.url), 'holiday calendar')                    # and so it is not under My feedback either
        note = ContentNotification.objects.filter(section='feedback').first()
        self.assertNotIn('fb_emp', note.message); self.assertIn('Anonymous', note.message)

    def test_a_few_per_day_only(self):
        for _ in range(5):
            self.assertEqual(self.send().status_code, 302)
        self.assertContains(self.send(), 'try again tomorrow', status_code=400)
        self.assertEqual(Feedback.objects.count(), 5)

    def test_script_in_a_message_is_shown_as_text(self):
        self.send(message='<script>alert(1)</script> hello there')
        html = self.c.get(self.url).content.decode()
        self.assertNotIn('<script>alert(1)</script>', html); self.assertIn('&lt;script&gt;', html)

    def test_super_admin_and_hr_are_told_but_reception_is_not(self):
        self.send()
        got = set(ContentNotification.objects.filter(section='feedback').values_list('recipient__username', flat=True))
        self.assertEqual(got, {'fb_hr', 'fb_sa'})

    def test_only_super_admin_and_hr_can_open_the_inbox(self):
        self.send()
        url = reverse('content_manager:feedback')
        self.assertEqual(login(self.hr).get(url).status_code, 200); self.assertEqual(login(self.sa).get(url).status_code, 200)
        self.assertEqual(login(self.recep).get(url).status_code, 403); self.assertEqual(self.c.get(url).status_code, 403)
        self.assertContains(login(self.hr).get(url), 'holiday calendar')

    def test_reply_and_status_reach_the_employee(self):
        self.send(); fb = Feedback.objects.get()
        with mock.patch('portal.push.send_to_users') as push:
            login(self.hr).post(reverse('content_manager:feedback_update', args=[fb.pk]), {'status': 'done', 'reply': 'Added in the next update.'})
        fb.refresh_from_db(); self.assertEqual((fb.status, fb.reply, fb.handled_by), ('done', 'Added in the next update.', self.hr))
        self.assertTrue(push.called)
        html = self.c.get(self.url).content.decode()
        self.assertIn('Added in the next update.', html); self.assertIn('Resolved', html)

    def test_reception_cannot_reply(self):
        self.send(); fb = Feedback.objects.get()
        r = login(self.recep).post(reverse('content_manager:feedback_update', args=[fb.pk]), {'status': 'done', 'reply': 'x'})
        self.assertEqual(r.status_code, 403); fb.refresh_from_db(); self.assertEqual(fb.status, 'new')

    def test_filters_and_csv_export_neutralise_formulas(self):
        self.send(message='=HYPERLINK("http://evil") please check this')
        url = reverse('content_manager:feedback')
        body = login(self.hr).get(url, {'export': 'csv'}).content.decode('utf-8-sig')
        self.assertIn("'=HYPERLINK", body)
        self.assertNotContains(login(self.hr).get(url, {'category': 'praise'}), '<article class="cm-card cm-fb">')
        self.assertContains(login(self.hr).get(url, {'category': 'idea'}), '<article class="cm-card cm-fb">')

    def test_opening_the_notification_goes_to_the_inbox(self):
        self.send()
        n = ContentNotification.objects.get(recipient=self.hr)
        r = login(self.hr).post(reverse('content_manager:notification_open', args=[n.pk]))
        self.assertRedirects(r, reverse('content_manager:feedback'), fetch_redirect_response=False)


import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

_MEDIA = tempfile.mkdtemp(prefix='vone_fb_')


def png_bytes(size=(40, 30), exif=False):
    from PIL import Image
    img = Image.new('RGB', size, (200, 30, 40)); out = io.BytesIO()
    if exif:
        e = Image.Exif(); e[0x010F] = 'SecretCameraMaker'; img.save(out, 'JPEG', exif=e)
    else:
        img.save(out, 'PNG')
    return out.getvalue()


@override_settings(MEDIA_ROOT=_MEDIA)
class FeedbackMoreFieldsTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass(); shutil.rmtree(_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.emp = person('fm_emp'); self.c = login(self.emp); self.url = reverse('portal:feedback')
        self.hr = person('fm_hr', roles.HR)

    def send(self, **kw):
        data = {'category': 'problem', 'message': 'The canteen page keeps timing out on my phone.', **kw}
        return self.c.post(self.url, data)

    def test_all_the_new_details_are_saved(self):
        r = self.send(subject='Canteen page slow', area='canteen', impact='some', contact='1', HTTP_USER_AGENT='Mozilla/5.0 (Linux; Android 13) Mobile Safari')
        self.assertEqual(r.status_code, 302)
        fb = Feedback.objects.get()
        self.assertEqual((fb.subject, fb.area, fb.impact, fb.allow_contact), ('Canteen page slow', 'canteen', 'some', True))
        self.assertEqual(fb.device, 'Computer')                           # the test client sends no phone browser string

    def test_a_phone_is_recognised(self):
        self.c.post(self.url, {'category': 'idea', 'message': 'Add a dark mode please, thank you.'}, HTTP_USER_AGENT='Mozilla/5.0 (iPhone) Mobile Safari')
        self.assertEqual(Feedback.objects.get().device, 'Phone / tablet')

    def test_impact_is_only_kept_for_problems_and_must_be_valid(self):
        self.send(category='idea', impact='blocked')
        self.assertEqual(Feedback.objects.get().impact, '')
        self.assertContains(self.send(impact='huge'), 'how much it affects', status_code=400)
        self.assertContains(self.send(area='nowhere'), 'part of the portal', status_code=400)
        self.assertContains(self.send(subject='x' * 121), 'under 120', status_code=400)

    def test_new_categories_exist(self):
        for cat in ('feature', 'question'):
            self.assertEqual(self.send(category=cat).status_code, 302)
        self.assertEqual(set(Feedback.objects.values_list('category', flat=True)), {'feature', 'question'})

    def test_anonymous_never_allows_contact(self):
        self.send(anonymous='1', contact='1')
        self.assertFalse(Feedback.objects.get().allow_contact)

    def test_a_screenshot_is_saved_shrunk_and_stripped_of_metadata(self):
        up = SimpleUploadedFile('me.jpg', png_bytes(exif=True), content_type='image/jpeg')
        self.assertEqual(self.send(screenshot=up).status_code, 302)
        fb = Feedback.objects.get(); self.assertTrue(fb.screenshot)
        self.assertNotIn('me.jpg', fb.screenshot.name)                    # a random name, never the employee's own file name
        from PIL import Image
        with Image.open(fb.screenshot.path) as saved:
            self.assertFalse(saved.getexif())                              # the camera maker tag is gone

    def test_a_fake_or_huge_screenshot_is_refused(self):
        self.assertContains(self.send(screenshot=SimpleUploadedFile('x.png', b'not a picture at all', content_type='image/png')), 'attach a picture', status_code=400)
        self.assertContains(self.send(screenshot=SimpleUploadedFile('x.svg', b'<svg onload=alert(1)/>', content_type='image/svg+xml')), 'attach a picture', status_code=400)
        self.assertContains(self.send(screenshot=SimpleUploadedFile('big.png', b'0' * (3 * 1024 * 1024 + 1), content_type='image/png')), 'too big', status_code=400)
        self.assertEqual(Feedback.objects.count(), 0)

    def test_screenshot_is_private_to_reviewers(self):
        self.send(screenshot=SimpleUploadedFile('a.png', png_bytes(), content_type='image/png'))
        fb = Feedback.objects.get(); url = reverse('content_manager:feedback_image', args=[fb.pk])
        r = login(self.hr).get(url)
        self.assertEqual(r.status_code, 200); self.assertIn('no-store', r['Cache-Control']); self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(self.c.get(url).status_code, 403)                  # the employee's own account may not browse screenshots here
        self.assertEqual(login(person('fm_rec', roles.RECEPTION)).get(url).status_code, 403)
        self.assertEqual(Client().get(url).status_code, 302)

    def test_inbox_shows_the_details_and_filters_by_area_and_screenshot(self):
        self.send(subject='Canteen page slow', area='canteen', impact='blocked', contact='1', screenshot=SimpleUploadedFile('a.png', png_bytes(), content_type='image/png'))
        self.send(category='idea', message='Please add a seating map of the office floor.', area='home')
        inbox = reverse('content_manager:feedback'); hr = login(self.hr)
        html = hr.get(inbox).content.decode()
        for text in ('Canteen page slow', 'Canteen Menu', 'I cannot do my work', 'OK to contact', 'Screenshot sent with this feedback'):
            self.assertIn(text, html, text)
        self.assertEqual(hr.get(inbox, {'area': 'canteen'}).content.decode().count('<article class="cm-card cm-fb">'), 1)
        self.assertEqual(hr.get(inbox, {'with': 'screenshot'}).content.decode().count('<article class="cm-card cm-fb">'), 1)
        self.assertEqual(hr.get(inbox, {'q': 'seating'}).content.decode().count('<article class="cm-card cm-fb">'), 1)

    def test_csv_has_the_new_columns(self):
        self.send(subject='=2+2 title', area='canteen')
        body = login(self.hr).get(reverse('content_manager:feedback'), {'export': 'csv'}).content.decode('utf-8-sig')
        self.assertIn('Part of portal', body.splitlines()[0]); self.assertIn("'=2+2 title", body)

    def test_blocking_problems_say_so_in_the_notification(self):
        self.send(impact='blocked')
        self.assertIn('I cannot do my work', ContentNotification.objects.filter(recipient=self.hr).first().title)

    def test_page_shows_the_new_form_items(self):
        html = self.c.get(self.url).content.decode()
        for text in ('A feature I need', 'A question', 'Which part of the portal?', 'Add a screenshot', 'The team may contact me about this', 'enctype="multipart/form-data"'):
            self.assertIn(text, html, text)


class NamesAndWhereTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from employees.models import EmployeeProfile
        U = get_user_model()
        self.admin = U.objects.create_superuser('adm41', 'adm41@vishakha.com', 'pw-12345-x')
        self.emp = U.objects.create_user('90009001', 'mansi.ghosh@vishakha.com', 'pw-12345-x')
        EmployeeProfile.objects.create(user=self.emp, employee_id='90009001', company_email='mansi.ghosh@vishakha.com')

    def test_online_and_team_show_name_from_email(self):
        from portal import presence
        presence.record(self.emp, '/events/', force=True)
        self.client.force_login(self.admin)
        r = self.client.get('/content-manager/online/')
        self.assertContains(r, 'Mansi Ghosh')
        self.assertContains(r, 'Events &amp; Activities')
        r = self.client.get('/content-manager/team-access/?q=90009001')
        self.assertContains(r, 'Mansi Ghosh')
        self.assertContains(r, 'ID 90009001')

    def test_background_calls_do_not_change_where(self):
        from portal.models import UserPresence
        self.client.force_login(self.emp)
        self.client.get('/events/')
        self.client.get('/search/suggest/?q=ab', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.client.get('/push/key/')
        self.assertEqual(UserPresence.objects.get(user=self.emp).where, 'Events & Activities')


class TimeAndSeenTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        U = get_user_model()
        self.admin = U.objects.create_superuser('adm42', 'adm42@vishakha.com', 'pw-12345-x')
        self.emp = U.objects.create_user('90009002', 'ravi.kumar@vishakha.com', 'pw-12345-x')

    def test_old_page_views_count_as_seen(self):
        from portal.models import PageView
        PageView.objects.create(user=self.emp, employee_id='90009002', path='/apps/', section='My Apps')
        self.client.force_login(self.admin)
        r = self.client.get('/content-manager/online/')
        self.assertContains(r, 'Ravi Kumar')
        self.assertContains(r, 'My Apps')
        self.assertNotContains(r, 'Not seen yet')
        self.assertEqual(self.client.get('/content-manager/online/?show=never').context['counts']['never'], 0)

    def test_time_is_added_between_pings_and_shown(self):
        from datetime import timedelta
        from django.utils import timezone
        from portal import presence
        from portal.models import ActiveTime, UserPresence
        presence.record(self.emp, '/apps/', force=True)
        UserPresence.objects.filter(user=self.emp).update(last_seen=timezone.now() - timedelta(seconds=60),
                                                         session_start=timezone.now() - timedelta(seconds=600))
        presence.record(self.emp, '/news/', force=True)
        secs = ActiveTime.objects.get(user=self.emp).seconds
        self.assertTrue(85 <= secs <= 95, secs)            # 30 token + 60 gap
        self.client.force_login(self.admin)
        r = self.client.get('/content-manager/online/')
        self.assertContains(r, 'for 10 min')
        self.assertContains(r, '1 min')
        r = self.client.get('/content-manager/reports/?days=1')
        self.assertContains(r, 'Total time used')

    def test_long_gap_starts_a_new_visit(self):
        from datetime import timedelta
        from django.utils import timezone
        from portal import presence
        from portal.models import ActiveTime, UserPresence
        presence.record(self.emp, '/apps/', force=True)
        UserPresence.objects.filter(user=self.emp).update(last_seen=timezone.now() - timedelta(hours=3))
        presence.record(self.emp, '/apps/', force=True)
        self.assertEqual(ActiveTime.objects.get(user=self.emp).seconds, 60)   # two new visits, 30 each, the 3 hour gap is not counted
