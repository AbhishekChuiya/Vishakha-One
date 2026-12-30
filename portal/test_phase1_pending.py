"""Update 31: pinned updates, job filters, content-open tracking, spreadsheet exports, privacy notice and consent."""
import io

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from contenthub.models import Announcement, JobOpening, Resource
from portal.models import Award, ConsentRecord, PageView, PrivacyNotice
from portal.test_batchb import person


def ann(title, **kw):
    kw.setdefault('category', 'news')
    return Announcement.objects.create(title=title, summary=title, is_published=True, approval_status='approved', published_at=timezone.now(), **kw)


class PinnedAndJobs(TestCase):
    def setUp(self):
        cache.clear()
        self.c = Client(); self.c.force_login(person('93100001'))

    def test_pinned_first_and_marked(self):
        ann('Normal newer'); ann('Pinned older', is_pinned=True)
        Announcement.objects.filter(title='Pinned older').update(published_at=timezone.now() - timezone.timedelta(days=5))
        html = self.c.get('/news/').content.decode()
        self.assertLess(html.index('Pinned older'), html.index('Normal newer'))
        self.assertIn('PINNED', html)

    def test_job_filters(self):
        for t, d, l in [('Engineer', 'Production', 'Pune'), ('Accountant', 'Finance', 'Mumbai')]:
            JobOpening.objects.create(title=t, department=d, location=l, summary=t, is_published=True, approval_status='approved')
        r = self.c.get('/careers/?department=Finance')
        self.assertContains(r, 'Accountant'); self.assertNotContains(r, 'Engineer</b>')
        r = self.c.get('/careers/?location=Pune')
        self.assertContains(r, 'Engineer'); self.assertNotContains(r, 'Accountant</b>')
        self.assertContains(self.c.get('/careers/'), 'All departments')


class OpenTracking(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person('93200001'); self.c = Client(); self.c.force_login(self.u)
        self.doc = Resource.objects.create(title='Leave Policy', kind='policy', external_url='https://example.com/leave.pdf', is_published=True, approval_status='approved')

    def test_open_counts_and_redirects(self):
        r = self.c.get(reverse('portal:open_resource', args=[self.doc.pk]))
        self.assertRedirects(r, 'https://example.com/leave.pdf', fetch_redirect_response=False)
        v = PageView.objects.get(); self.assertEqual((v.ref, v.section, v.employee_id), (f'resource:{self.doc.pk}', 'Policies', '93200001'))

    def test_play_ping_counts(self):
        self.assertEqual(self.c.post(reverse('portal:open_resource', args=[self.doc.pk])).status_code, 204)
        self.assertEqual(PageView.objects.filter(ref=f'resource:{self.doc.pk}').count(), 1)

    def test_hidden_and_anonymous(self):
        self.doc.is_published = False; self.doc.save()
        self.assertEqual(self.c.get(reverse('portal:open_resource', args=[self.doc.pk])).status_code, 404)
        self.assertEqual(Client().get(reverse('portal:open_resource', args=[self.doc.pk])).status_code, 302)

    def test_cards_link_through_the_counter(self):
        self.assertContains(self.c.get('/documents/?category=policy'), f'/open/{self.doc.pk}/')

    def test_report_names_the_document(self):
        adm = person('93200002', superuser=True); a = Client(); a.force_login(adm)
        self.c.get(reverse('portal:open_resource', args=[self.doc.pk]))
        r = a.get(reverse('content_manager:usage_report'))
        self.assertContains(r, 'Leave Policy'); self.assertContains(r, 'Policy')
        x = a.get(reverse('content_manager:usage_report') + '?export=xlsx')
        wb = load_workbook(io.BytesIO(x.content)); self.assertIn('Most opened content', wb.sheetnames)


class Exports(TestCase):
    def setUp(self):
        cache.clear(); self.adm = person('93300001', superuser=True); self.a = Client(); self.a.force_login(self.adm)

    def test_recognition_export_both_formats(self):
        Award.objects.create(person_name='=Evil', category='Spot', description='d')
        x = self.a.get(reverse('content_manager:recognition_admin') + '?export=xlsx')
        ws = load_workbook(io.BytesIO(x.content)).active; self.assertEqual(ws['B2'].value, "'=Evil")
        c = self.a.get(reverse('content_manager:recognition_admin') + '?export=csv')
        self.assertIn('text/csv', c['Content-Type'])

    def test_event_participants_and_poll_results_xlsx(self):
        from contenthub.models import Activity, Event
        ev = Event.objects.create(title='Town Hall', starts_at=timezone.now(), is_published=True, approval_status='approved')
        x = self.a.get(reverse('content_manager:event_participants', args=[ev.pk]) + '?format=xlsx')
        self.assertEqual(x.status_code, 200); load_workbook(io.BytesIO(x.content))
        act = Activity.objects.create(title='Poll', kind='poll', is_published=True, approval_status='approved')
        x = self.a.get(reverse('content_manager:activity_results', args=[act.pk]) + '?format=xlsx')
        self.assertEqual(x.status_code, 200); load_workbook(io.BytesIO(x.content))


@override_settings(VONE_REQUIRE_CONSENT=True)
class Consent(TestCase):
    def setUp(self):
        cache.clear(); self.u = person('93400001'); self.c = Client(); self.c.force_login(self.u)

    def test_redirected_until_accepted(self):
        r = self.c.get('/news/')
        self.assertEqual(r.status_code, 302); self.assertTrue(r['Location'].startswith('/consent/?next=%2Fnews%2F'))
        self.assertEqual(self.c.get('/privacy/').status_code, 200)             # the notice itself is always readable
        self.assertEqual(self.c.get('/static/css/vone_ui.css').status_code in (200, 404), True)

    def test_must_tick_the_box(self):
        r = self.c.post('/consent/', {'next': '/news/'})
        self.assertContains(r, 'tick the box'); self.assertEqual(ConsentRecord.objects.count(), 0)

    def test_accept_then_free(self):
        r = self.c.post('/consent/', {'agree': 'on', 'next': '/news/'})
        self.assertRedirects(r, '/news/', fetch_redirect_response=False)
        self.assertEqual(ConsentRecord.objects.get().version, 1)
        self.assertEqual(self.c.get('/news/').status_code, 200)

    def test_next_cannot_leave_the_site(self):
        r = self.c.post('/consent/', {'agree': 'on', 'next': 'https://evil.example/'})
        self.assertRedirects(r, '/', fetch_redirect_response=False)

    def test_new_version_asks_again(self):
        self.c.post('/consent/', {'agree': 'on'})
        n = PrivacyNotice.current(); n.version = 2; n.save()
        self.assertEqual(self.c.get('/news/').status_code, 302)

    def test_background_calls_get_403_not_a_page(self):
        r = self.c.post('/bookmarks/toggle/1/', HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code, 403); self.assertEqual(r.json()['error'], 'consent')

    def test_content_manager_not_blocked(self):
        adm = person('93400002', superuser=True); a = Client(); a.force_login(adm)
        self.assertEqual(a.get('/content-manager/').status_code, 200)

    def test_admin_edit_bump_and_export(self):
        adm = person('93400003', superuser=True); a = Client(); a.force_login(adm)
        self.c.post('/consent/', {'agree': 'on'})
        url = reverse('content_manager:privacy_admin')
        self.assertContains(a.get(url), 'Notice version')
        a.post(url, {'title': 'New title', 'body': 'New body text', 'body_hi': 'नया पाठ', 'ask_again': 'on'})
        n = PrivacyNotice.current(); self.assertEqual((n.title, n.version), ('New title', 2))
        self.assertEqual(self.c.get('/news/').status_code, 302)
        x = a.get(url + '?export=xlsx'); ws = load_workbook(io.BytesIO(x.content)).active; self.assertEqual(ws['A2'].value, '93400001')

    def test_hindi_text_shown_in_hindi(self):
        n = PrivacyNotice.current(); n.body_hi = 'हिंदी सूचना'; n.save()
        self.c.cookies['django_language'] = 'hi'
        self.assertContains(self.c.get('/privacy/', HTTP_ACCEPT_LANGUAGE='hi'), 'सूचना')

    def test_non_admin_cannot_edit(self):
        r = self.c.post(reverse('content_manager:privacy_admin'), {'title': 'x', 'body': 'y'})
        self.assertNotEqual(r.status_code, 200); self.assertEqual(PrivacyNotice.current().title, 'Your privacy on Vishakha One')
