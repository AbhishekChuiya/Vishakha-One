from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from contenthub.archiving import archive_due, run_if_due
from contenthub.models import Activity, Announcement, Event, JobOpening, Resource
from employees.models import EmployeeProfile

User = get_user_model()


def pub(model, **kw):
    kw.setdefault('is_published', True)
    kw.setdefault('approval_status', 'approved')
    kw.setdefault('published_at', timezone.now() - timedelta(days=60))
    return model.objects.create(**kw)


class ArchivingTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.old_news = pub(Announcement, title='Old news', category='news', expires_at=now - timedelta(days=10))
        self.fresh_news = pub(Announcement, title='Fresh news', category='news', expires_at=now + timedelta(days=5))
        self.recent_expiry = pub(Announcement, title='Just expired', category='news', expires_at=now - timedelta(days=1))
        self.doc = pub(Resource, title='Old doc', kind='document', expires_at=now - timedelta(days=9))
        self.job = pub(JobOpening, title='Old job', department='X', location='Y', deadline=timezone.localdate() - timedelta(days=12))
        self.past_event = pub(Event, title='Past event', starts_at=now - timedelta(days=9))
        self.future_event = pub(Event, title='Future event', starts_at=now + timedelta(days=3))
        self.series = pub(Event, title='Ended series', starts_at=now - timedelta(days=90), recurrence='weekly',
                          recurrence_until=timezone.localdate() - timedelta(days=10))
        self.live_series = pub(Event, title='Live series', starts_at=now - timedelta(days=90), recurrence='weekly')
        self.poll = pub(Activity, title='Closed poll', kind='poll', closes_at=now - timedelta(days=9))

    def test_finished_items_are_archived_and_current_ones_kept(self):
        result = archive_due()
        for obj in (self.old_news, self.doc, self.job, self.past_event, self.series, self.poll):
            obj.refresh_from_db()
            self.assertTrue(obj.is_archived, obj.title)
            self.assertFalse(obj.is_published)
            self.assertIsNotNone(obj.archived_at)
        for obj in (self.fresh_news, self.recent_expiry, self.future_event, self.live_series):
            obj.refresh_from_db()
            self.assertFalse(obj.is_archived, obj.title)
        self.assertEqual(sum(result.values()), 6)

    def test_dry_run_changes_nothing_and_command_works(self):
        archive_due(dry_run=True)
        self.old_news.refresh_from_db(); self.assertFalse(self.old_news.is_archived)
        call_command('archive_expired_content', '--days', '0', verbosity=0)
        self.recent_expiry.refresh_from_db(); self.assertTrue(self.recent_expiry.is_archived)

    def test_hourly_guard_runs_once(self):
        cache.delete('vone-auto-archive')
        self.assertTrue(sum(run_if_due().values()))
        self.assertEqual(run_if_due(), {})

    def test_content_manager_triggers_archiving_without_cron(self):
        cache.delete('vone-auto-archive')
        admin = User.objects.create_superuser('arch_admin', 'arch@vishakha.com', 'pw-arch-12345-x')
        EmployeeProfile.objects.create(user=admin, employee_id='ARCH1', company_email='arch@vishakha.com')
        self.client.force_login(admin)
        self.client.get('/content-manager/')
        self.old_news.refresh_from_db(); self.assertTrue(self.old_news.is_archived)


class AdminArchivePageTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('arch_admin2', 'arch2@vishakha.com', 'pw-arch-12345-x')
        EmployeeProfile.objects.create(user=self.admin, employee_id='ARCH2', company_email='arch2@vishakha.com')
        now = timezone.now()
        self.archived = pub(Announcement, title='Archived circular', category='circular', is_archived=True)
        self.expired = pub(Announcement, title='Expired notice', category='announcement', expires_at=now - timedelta(days=1))
        self.live = pub(Announcement, title='Live notice', category='announcement')
        self.old_job = pub(JobOpening, title='Closed role', department='X', location='Y', deadline=timezone.localdate() - timedelta(days=1))
        self.client.force_login(self.admin)

    def test_lists_archived_and_expired_from_every_section(self):
        page = self.client.get('/content-manager/archive/')
        self.assertEqual(page.status_code, 200)
        for t in ('Archived circular', 'Expired notice', 'Closed role'):
            self.assertContains(page, t)
        self.assertNotContains(page, 'Live notice')
        self.assertContains(page, 'Restore'); self.assertContains(page, 'Archive now')

    def test_filters(self):
        only_expired = self.client.get('/content-manager/archive/?show=expired')
        self.assertContains(only_expired, 'Expired notice'); self.assertNotContains(only_expired, 'Archived circular')
        only_archived = self.client.get('/content-manager/archive/?show=archived')
        self.assertContains(only_archived, 'Archived circular'); self.assertNotContains(only_archived, 'Expired notice')
        self.assertContains(self.client.get('/content-manager/archive/?q=closed'), 'Closed role')

    def test_archive_now_and_restore_return_to_the_archive_page(self):
        r = self.client.post(f'/content-manager/announcements/{self.expired.pk}/archive/', {'next': 'archive'})
        self.assertRedirects(r, '/content-manager/archive/')
        self.expired.refresh_from_db(); self.assertTrue(self.expired.is_archived)
        self.client.post(f'/content-manager/announcements/{self.archived.pk}/archive/', {'next': 'archive'})
        self.archived.refresh_from_db(); self.assertFalse(self.archived.is_archived); self.assertEqual(self.archived.approval_status, 'draft')

    def test_employees_have_no_archive_and_cannot_open_the_admin_page(self):
        u = User.objects.create_user('90007777', password='pw-emp-12345-x')
        EmployeeProfile.objects.create(user=u, employee_id='90007777', company_email='emp7@vishakha.com')
        self.client.force_login(u)
        self.assertNotContains(self.client.get('/'), 'href="/archive/"')
        self.assertEqual(self.client.get('/archive/').status_code, 404)
        page = self.client.get('/content-manager/archive/', follow=True)
        self.assertNotContains(page, 'Archived circular')     # no section permissions -> nothing listed
