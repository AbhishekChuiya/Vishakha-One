"""Update 27: usage reports + export, sign-in lock-out, idle sign-out, send/schedule notifications, Hindi labels."""
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub import roles
from contenthub.models import Announcement
from employees.models import EmployeeProfile
from portal import lockout
from portal.models import LoginAttempt, PageView, SecuritySettings

User = get_user_model()
PW = 'pw-batchb-12345-x'


def person(username, *groups, superuser=False):
    u = User.objects.create_user(username, password=PW, email=f'{username}@vishakha.com', first_name='Test', last_name=username)
    if superuser:
        u.is_superuser = True; u.is_staff = True; u.save()
    EmployeeProfile.objects.create(user=u, employee_id=username, company_email=f'{username}@vishakha.com')
    roles.sync_groups()
    for g in groups:
        u.groups.add(Group.objects.get(name=g))
    return u


def employee_login(client, ident, pw):
    return client.post('/accounts/login/', {'identifier': ident, 'password': pw})


class Base(TestCase):
    def setUp(self):
        cache.clear()


class LockoutTests(Base):
    def test_employee_locked_after_five_wrong_passwords(self):
        person('91000001')
        c = Client()
        for _ in range(5):
            self.assertEqual(employee_login(c, '91000001', 'wrong').status_code, 200)
        r = employee_login(c, '91000001', PW)          # right password, but locked
        self.assertContains(r, 'Too many wrong passwords')
        self.assertNotIn('_auth_user_id', c.session)

    def test_unknown_id_is_locked_with_the_same_message(self):
        c = Client()
        for _ in range(5):
            employee_login(c, 'ghost-id', 'x')
        self.assertContains(employee_login(c, 'ghost-id', 'x'), 'Too many wrong passwords')

    def test_good_login_clears_the_count(self):
        person('91000002')
        c = Client()
        for _ in range(4):
            employee_login(c, '91000002', 'wrong')
        self.assertEqual(employee_login(c, '91000002', PW).status_code, 302)
        self.assertEqual(LoginAttempt.objects.filter(key='91000002', success=False).count(), 0)

    def test_lock_ends_after_the_lock_time(self):
        person('91000003')
        c = Client()
        for _ in range(5):
            employee_login(c, '91000003', 'wrong')
        LoginAttempt.objects.filter(key='91000003').update(at=timezone.now() - timedelta(minutes=16))
        self.assertEqual(employee_login(c, '91000003', PW).status_code, 302)

    def test_switch_off_with_zero(self):
        person('91000004')
        SecuritySettings.objects.create(max_attempts=0)
        cache.clear()
        c = Client()
        for _ in range(8):
            employee_login(c, '91000004', 'wrong')
        self.assertEqual(employee_login(c, '91000004', PW).status_code, 302)

    def test_content_manager_login_is_locked_too(self):
        person('91000005', superuser=True)
        c = Client()
        for _ in range(5):
            c.post('/content-manager/login/', {'username': '91000005', 'password': 'wrong'})
        r = c.post('/content-manager/login/', {'username': '91000005', 'password': PW})
        self.assertContains(r, 'Too many wrong passwords', status_code=200)

    def test_admin_can_unlock(self):
        person('91000006')
        admin = person('91000007', superuser=True)
        c = Client()
        for _ in range(5):
            employee_login(c, '91000006', 'wrong')
        self.assertTrue(lockout.is_locked('91000006'))
        a = Client(); a.force_login(admin)
        self.assertContains(a.get(reverse('content_manager:security')), '91000006')
        a.post(reverse('content_manager:security_unlock'), {'key': '91000006'})
        self.assertFalse(lockout.is_locked('91000006'))

    def test_security_page_is_admin_only(self):
        req = person('91000008', roles.REQUESTER)
        c = Client(); c.force_login(req)
        self.assertEqual(c.get(reverse('content_manager:security')).status_code, 403)

    def test_settings_can_be_changed(self):
        admin = person('91000009', superuser=True)
        c = Client(); c.force_login(admin)
        r = c.post(reverse('content_manager:security'), {'max_attempts': 3, 'lockout_minutes': 20, 'idle_timeout_minutes': 45})
        self.assertEqual(r.status_code, 302)
        s = SecuritySettings.objects.first()
        self.assertEqual((s.max_attempts, s.lockout_minutes, s.idle_timeout_minutes), (3, 20, 45))
        bad = c.post(reverse('content_manager:security'), {'max_attempts': 3, 'lockout_minutes': 0, 'idle_timeout_minutes': 45})
        self.assertEqual(bad.status_code, 200)


class IdleTimeoutTests(Base):
    def test_idle_person_is_signed_out(self):
        u = person('91000011')
        c = Client(); c.force_login(u)
        self.assertEqual(c.get('/apps/').status_code, 200)
        s = c.session; s['vone_last'] = int(timezone.now().timestamp()) - 61 * 60; s.save()
        r = c.get('/apps/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/accounts/login/', r['Location'])
        self.assertNotIn('_auth_user_id', c.session)

    def test_active_person_stays_in(self):
        u = person('91000012')
        c = Client(); c.force_login(u)
        c.get('/apps/')
        s = c.session; s['vone_last'] = int(timezone.now().timestamp()) - 30 * 60; s.save()
        self.assertEqual(c.get('/apps/').status_code, 200)

    def test_background_polling_does_not_keep_session_alive(self):
        u = person('91000013')
        c = Client(); c.force_login(u)
        c.get('/apps/')
        old = int(timezone.now().timestamp()) - 30 * 60
        s = c.session; s['vone_last'] = old; s.save()
        c.get('/notifications/feed/')
        self.assertEqual(c.session['vone_last'], old)

    def test_switched_off_with_zero(self):
        SecuritySettings.objects.create(idle_timeout_minutes=0)
        cache.clear()
        u = person('91000014')
        c = Client(); c.force_login(u)
        c.get('/apps/')
        s = c.session; s['vone_last'] = 1; s.save()
        self.assertEqual(c.get('/apps/').status_code, 200)


class UsageTests(Base):
    def test_page_views_are_counted(self):
        u = person('91000021')
        c = Client(); c.force_login(u)
        c.get('/apps/', HTTP_USER_AGENT='Mozilla/5.0 (iPhone) Mobile')
        c.get('/static/css/vone_ui.css')
        c.get('/push/key/')
        c.get('/notifications/feed/')
        rows = PageView.objects.all()
        self.assertEqual(rows.count(), 1)
        self.assertEqual((rows[0].section, rows[0].employee_id, rows[0].mobile), ('My Apps', '91000021', True))

    def test_news_detail_records_the_item(self):
        u = person('91000022')
        n = Announcement.objects.create(title='Big news', category='news', is_published=True, approval_status='approved', published_at=timezone.now() - timedelta(hours=1))
        c = Client(); c.force_login(u)
        c.get(f'/news/{n.pk}/')
        self.assertEqual(PageView.objects.get().ref, f'news:{n.pk}')

    def test_anonymous_and_content_manager_are_not_counted(self):
        Client().get('/accounts/login/')
        admin = person('91000023', superuser=True)
        c = Client(); c.force_login(admin)
        c.get('/content-manager/')
        self.assertEqual(PageView.objects.count(), 0)

    def test_report_shows_numbers_and_exports(self):
        admin = person('91000024', superuser=True)
        emp = person('91000025')
        e = Client(); e.force_login(emp)
        for _ in range(3):
            e.get('/apps/')
        e.get('/events/')
        a = Client(); a.force_login(admin)
        r = a.get(reverse('content_manager:usage_report'))
        self.assertContains(r, 'My Apps')
        self.assertEqual(r.context['total'], 4)
        self.assertEqual(r.context['users'], 1)
        csv_r = a.get(reverse('content_manager:usage_report') + '?export=csv')
        self.assertEqual(csv_r.status_code, 200)
        text = csv_r.content.decode('utf-8-sig')
        self.assertIn('Employee ID', text)
        import csv as _csv
        rows = list(_csv.reader(io.StringIO(text)))
        self.assertEqual(len(rows), 5)          # header + 4 views
        self.assertEqual(rows[1][1], '91000025')
        x = a.get(reverse('content_manager:usage_report') + '?export=xlsx')
        self.assertIn('spreadsheetml', x['Content-Type'])
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(x.content))
        self.assertEqual(wb.sheetnames, ['Summary', 'By section', 'By day', 'Most opened content', 'Page views'])

    def test_report_is_admin_only(self):
        c = Client(); c.force_login(person('91000026', roles.APPROVER_ROLE))
        self.assertEqual(c.get(reverse('content_manager:usage_report')).status_code, 403)

    def test_formula_in_export_is_neutralised(self):
        admin = person('91000027', superuser=True)
        PageView.objects.create(employee_id='=CMD()', path='/x/', section='@Evil')
        a = Client(); a.force_login(admin)
        text = a.get(reverse('content_manager:usage_report') + '?export=csv').content.decode('utf-8-sig')
        self.assertIn("'=CMD()", text)
        self.assertIn("'@Evil", text)

    def test_custom_dates_and_bad_input(self):
        admin = person('91000028', superuser=True)
        a = Client(); a.force_login(admin)
        self.assertEqual(a.get(reverse('content_manager:usage_report') + '?from=2020-01-01&to=2020-01-31').status_code, 200)
        self.assertEqual(a.get(reverse('content_manager:usage_report') + '?from=junk&to=nope&days=abc').status_code, 200)


class SendNotificationTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = person('91000031', roles.ADMIN_ROLE)
        self.c = Client(); self.c.force_login(self.admin)
        self.url = reverse('content_manager:send_notification')

    def test_send_now_is_visible_to_employees(self):
        r = self.c.post(self.url, {'title': 'Office closed Friday', 'message': 'Please plan ahead.', 'priority': 'important', 'when': 'now'})
        self.assertEqual(r.status_code, 302)
        a = Announcement.objects.get(title='Office closed Friday')
        self.assertTrue(Announcement.objects.visible().filter(pk=a.pk).exists())
        self.assertEqual((a.category, a.priority, a.approval_status), ('announcement', 'important', 'approved'))
        emp = person('91000032')
        e = Client(); e.force_login(emp)
        self.assertContains(e.get('/notifications/'), 'Office closed Friday')

    def test_scheduled_is_hidden_until_its_time(self):
        when = (timezone.localtime() + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M')
        r = self.c.post(self.url, {'title': 'Later one', 'message': 'Soon.', 'priority': 'normal', 'when': 'later', 'send_at': when})
        self.assertEqual(r.status_code, 302)
        a = Announcement.objects.get(title='Later one')
        self.assertFalse(Announcement.objects.visible().filter(pk=a.pk).exists())
        self.assertIsNone(a.push_sent_at)
        Announcement.objects.filter(pk=a.pk).update(published_at=timezone.now() - timedelta(minutes=1))
        self.assertTrue(Announcement.objects.visible().filter(pk=a.pk).exists())

    def test_due_scheduled_notice_is_pushed_by_the_tick(self):
        from portal import push
        a = Announcement.objects.create(title='Due', category='announcement', is_published=True, approval_status='approved',
                                        published_at=timezone.now() - timedelta(minutes=1))
        Announcement.objects.filter(pk=a.pk).update(push_sent_at=None)
        from unittest import mock
        with mock.patch.object(push, 'enabled', return_value=True), mock.patch.object(push, 'send_to_everyone', return_value=1) as sent:
            self.assertEqual(push.send_due_notices(), 1)
            self.assertTrue(sent.called)

    def test_past_time_is_refused_with_a_reason(self):
        when = (timezone.localtime() - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M')
        r = self.c.post(self.url, {'title': 'Old', 'message': 'x', 'priority': 'normal', 'when': 'later', 'send_at': when})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Choose a future date and time')
        self.assertContains(r, 'cm-errors')
        self.assertFalse(Announcement.objects.filter(title='Old').exists())

    def test_missing_time_is_refused(self):
        r = self.c.post(self.url, {'title': 'NoTime', 'message': 'x', 'priority': 'normal', 'when': 'later'})
        self.assertContains(r, 'Choose the date and time')

    def test_admin_only(self):
        c = Client(); c.force_login(person('91000033', roles.REQUESTER))
        self.assertEqual(c.get(self.url).status_code, 403)
        self.assertEqual(c.post(self.url, {'title': 'x', 'message': 'y', 'priority': 'normal', 'when': 'now'}).status_code, 403)


class HindiTests(Base):
    def test_pages_show_hindi_labels(self):
        u = person('91000041')
        c = Client(); c.force_login(u)
        c.cookies['django_language'] = 'hi'
        r = c.get('/apps/')
        self.assertContains(r, 'मेरे ऐप्स')
        self.assertContains(r, 'एप्लिकेशन निर्देशिका')
        self.assertContains(c.get('/profile/'), 'फ़ोटो अपलोड करें')

    def test_english_still_works(self):
        u = person('91000042')
        c = Client(); c.force_login(u)
        self.assertContains(c.get('/apps/'), 'Application directory')
