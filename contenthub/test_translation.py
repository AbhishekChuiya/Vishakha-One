"""Update 32 (P1-44): Hindi fields, the Translate button and Hindi display (same model as Project Shiksha)."""
import os
import tempfile
from unittest import mock

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from contenthub import translation
from contenthub.models import Announcement, Resource
from portal.test_batchb import person


class FakeEngine:
    name = 'fake'

    def __init__(self):
        self.seen = []

    def translate(self, texts, lang):
        self.seen += texts
        return ['HI:' + t for t in texts]


@override_settings(VAR_DIR=tempfile.mkdtemp())
class TranslationTests(TestCase):
    def setUp(self):
        cache.clear()
        env = mock.patch.dict(os.environ, {'VONE_NO_TRANSLATE_SPAWN': '1'}); env.start(); self.addCleanup(env.stop)
        os.environ.pop('AUTO_TRANSLATE', None)          # tests must not depend on the developer's real .env
        self.adm = person('94000001', superuser=True)
        self.emp = person('94000002')
        self.a = Client(); self.a.force_login(self.adm)
        self.e = Client(); self.e.force_login(self.emp)
        self.n = Announcement.objects.create(title='Plant shutdown', summary='Maintenance on Sunday', body='Please plan ahead.', is_published=True)
        self.r = Resource.objects.create(title='Leave policy', summary='Maintenance on Sunday', is_published=True)

    def test_fills_only_empty_fields_and_reuses_repeats(self):
        Announcement.objects.filter(pk=self.n.pk).update(title_hi='मेरा अनुवाद')
        eng = FakeEngine()
        n = translation.fill_missing(eng)
        self.n.refresh_from_db(); self.r.refresh_from_db()
        self.assertEqual(self.n.title_hi, 'मेरा अनुवाद')                       # typed Hindi is never overwritten
        self.assertEqual(self.n.summary_hi, 'HI:Maintenance on Sunday')
        self.assertEqual(self.r.summary_hi, 'HI:Maintenance on Sunday')
        self.assertEqual(eng.seen.count('Maintenance on Sunday'), 1)            # the same line is translated once
        self.assertEqual(n, 4)
        self.assertEqual(translation.fill_missing(FakeEngine()), 0)             # nothing left

    def test_translating_does_not_touch_approval_or_updated_time(self):
        before = Announcement.objects.get(pk=self.n.pk)
        translation.fill_missing(FakeEngine())
        after = Announcement.objects.get(pk=self.n.pk)
        self.assertEqual((before.approval_status, before.updated_at), (after.approval_status, after.updated_at))

    def test_run_pending_reports_status(self):
        self.assertEqual(translation.run_pending(engine=FakeEngine()), 5)
        self.assertEqual(translation.get_status()['state'], 'idle')
        self.assertIn('Finished', translation.get_status()['message'])

    def test_hindi_shown_in_hindi_english_otherwise(self):
        translation.fill_missing(FakeEngine())
        self.n.refresh_from_db()
        from django.utils import translation as dj
        from portal.templatetags.vone_ui import loc
        with dj.override('hi'):
            self.assertEqual(loc(self.n, 'title'), 'HI:Plant shutdown')
        with dj.override('en'):
            self.assertEqual(loc(self.n, 'title'), 'Plant shutdown')
        Announcement.objects.filter(pk=self.n.pk).update(title_hi='')
        self.n.refresh_from_db()
        with dj.override('hi'):
            self.assertEqual(loc(self.n, 'title'), 'Plant shutdown')            # no Hindi yet -> English

    def test_employee_page_in_hindi(self):
        translation.fill_missing(FakeEngine())
        r = self.e.post('/i18n/setlang/', {'language': 'hi', 'next': '/'}, follow=True)
        self.assertContains(self.e.get('/news/'), 'HI:Plant shutdown')

    def test_admin_page_switched_off_and_on(self):
        r = self.a.get(reverse('content_manager:translations'))
        self.assertContains(r, 'Hindi translation'); self.assertContains(r, 'OFF'); self.assertContains(r, 'Hindi coverage')
        with mock.patch.dict(os.environ, {'AUTO_TRANSLATE': 'local'}):
            self.assertContains(self.a.get(reverse('content_manager:translations')), 'Translate everything that is missing now')

    def test_run_button_off_and_not_installed(self):
        r = self.a.post(reverse('content_manager:translations_run'), follow=True)
        self.assertContains(r, 'switched off')
        with mock.patch.dict(os.environ, {'AUTO_TRANSLATE': 'local'}):
            r = self.a.post(reverse('content_manager:translations_run'), follow=True)
            self.assertContains(r, 'not installed')

    def test_run_button_starts_background(self):
        with mock.patch.dict(os.environ, {'AUTO_TRANSLATE': 'google', 'GOOGLE_TRANSLATE_KEY': 'x'}), mock.patch('contenthub.translation.start_background', return_value=True) as sb:
            r = self.a.post(reverse('content_manager:translations_run'), follow=True)
        sb.assert_called_once(); self.assertContains(r, 'Translation started')

    def test_non_admin_blocked(self):
        self.assertNotEqual(self.e.get(reverse('content_manager:translations')).status_code, 200)
        self.assertNotEqual(self.e.post(reverse('content_manager:translations_run')).status_code, 200)

    def test_form_has_hindi_section_and_saves_hindi(self):
        r = self.a.get(reverse('content_manager:new', args=['announcements']))
        self.assertContains(r, 'Hindi version (optional)'); self.assertContains(r, 'name="body_hi"')
        r = self.a.post(reverse('content_manager:new', args=['announcements']), {'title': 'T', 'category': 'news', 'priority': 'normal', 'title_hi': 'शीर्षक', 'body_hi': 'पूरा पाठ', 'display_order': '0', 'save_action': 'draft'})
        self.assertEqual(r.status_code, 302, r.content.decode()[:0] or getattr(r.context.get('form'), 'errors', None) if r.context else None)
        x = Announcement.objects.get(title='T'); self.assertEqual((x.title_hi, x.body_hi), ('शीर्षक', 'पूरा पाठ'))

    def test_stale_working_status_reads_as_stopped(self):
        import json
        with open(translation._status_path(), 'w') as f:
            json.dump({'state': 'working', 'message': 'x', 'heartbeat': 1}, f)
        self.assertEqual(translation.get_status()['state'], 'stopped')

    def test_saving_content_schedules_only_when_switched_on(self):
        with mock.patch.dict(os.environ, {'VONE_NO_TRANSLATE_SPAWN': ''}), mock.patch('contenthub.translation.threading.Timer') as t:
            Announcement.objects.create(title='x')
            t.assert_not_called()
            with mock.patch.dict(os.environ, {'AUTO_TRANSLATE': 'google'}):
                Announcement.objects.create(title='y')
            t.assert_called_once()
