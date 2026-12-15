from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub import notification_rules
from contenthub.models import Announcement, ContentNotification, NotificationRule
from portal import push
from portal.models import ConsentRecord, PrivacyNotice
from portal.test_batchb import person


def pending(user, title='Needs review', category='news'):
    return Announcement.objects.create(title=title, summary='s', category=category, approval_status='pending', is_published=False,
                                       published_at=timezone.now(), submitted_by=user)


class RulesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = person('97000030', superuser=True)
        self.emp = person('97000031')

    def consent(self, u):
        ConsentRecord.objects.get_or_create(user=u, version=PrivacyNotice.current().version)

    def test_defaults_match_previous_behaviour(self):
        self.assertEqual(notification_rules.bell_categories(), ('announcement', 'leadership', 'circular'))
        self.assertTrue(notification_rules.push_allowed('news'))
        self.assertFalse(notification_rules.push_allowed('recognition'))

    def test_admin_can_switch_off_push_and_bell(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse('content_manager:notification_settings'), {'push_news': 'on', 'bell_news': 'on', 'push_announcement': 'on'})
        self.assertEqual(r.status_code, 302)
        cache.clear()
        self.assertEqual(notification_rules.bell_categories(), ('news',))
        self.assertTrue(notification_rules.push_allowed('news'))
        self.assertFalse(notification_rules.push_allowed('circular'))
        self.assertEqual(NotificationRule.objects.count(), len(notification_rules.RULES))

    def test_switched_off_kind_is_not_pushed(self):
        a = Announcement.objects.create(title='C', summary='s', category='circular', approval_status='approved', is_published=True, published_at=timezone.now())
        self.assertTrue(push.notice_is_due(a))
        NotificationRule.objects.create(key='circular', push_enabled=False, bell_enabled=True)
        notification_rules.clear_cache()
        self.assertFalse(push.notice_is_due(a))

    def test_bell_follows_the_setting(self):
        Announcement.objects.create(title='Circ', summary='s', category='circular', approval_status='approved', is_published=True, published_at=timezone.now())
        self.consent(self.emp)
        self.client.force_login(self.emp)
        self.assertEqual(self.client.get('/notifications/feed/').json()['unread_count'], 1)
        NotificationRule.objects.create(key='circular', push_enabled=True, bell_enabled=False)
        notification_rules.clear_cache()
        self.assertEqual(self.client.get('/notifications/feed/').json()['unread_count'], 0)

    def test_settings_page_is_admin_only(self):
        self.consent(self.emp)
        self.client.force_login(self.emp)
        self.assertEqual(self.client.get(reverse('content_manager:notification_settings')).status_code, 403)

    def test_feed_reports_work_count(self):
        ContentNotification.objects.create(recipient=self.admin, actor=self.emp, section='news', object_id=1, title='T', message='m', kind='pending')
        self.consent(self.admin)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/notifications/feed/').json()['work_count'], 1)


class QueueActionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = person('97000040', superuser=True)
        self.author = person('97000041')
        self.client.force_login(self.admin)

    def test_queue_shows_actions(self):
        pending(self.author)
        r = self.client.get(reverse('content_manager:approval_queue'))
        self.assertContains(r, 'Approve')
        self.assertContains(r, 'Request changes')
        self.assertContains(r, 'Delete')

    def test_approve_from_queue_returns_to_queue(self):
        a = pending(self.author)
        r = self.client.post(reverse('content_manager:review', args=['announcements', a.pk]), {'decision': 'approve', 'next': 'queue', 'status': 'pending'})
        self.assertEqual(r.status_code, 302)
        self.assertIn('/approval-queue/', r['Location'])
        a.refresh_from_db()
        self.assertEqual(a.approval_status, 'approved')

    def test_request_changes_needs_a_note_and_notifies(self):
        a = pending(self.author)
        url = reverse('content_manager:review', args=['announcements', a.pk])
        self.client.post(url, {'decision': 'reject', 'next': 'queue'})
        a.refresh_from_db()
        self.assertEqual(a.approval_status, 'pending')
        self.client.post(url, {'decision': 'reject', 'review_note': 'Fix the title', 'next': 'queue'})
        a.refresh_from_db()
        self.assertEqual(a.approval_status, 'rejected')
        self.assertTrue(ContentNotification.objects.filter(recipient=self.author, kind='changes').exists())

    def test_delete_from_queue_goes_back_to_queue(self):
        a = pending(self.author)
        url = reverse('content_manager:delete', args=['announcements', a.pk]) + '?next=queue&status=pending'
        self.assertContains(self.client.get(url), 'approval-queue')
        r = self.client.post(url)
        self.assertIn('/approval-queue/', r['Location'])
        self.assertFalse(Announcement.objects.filter(pk=a.pk).exists())

    def test_next_cannot_redirect_elsewhere(self):
        a = pending(self.author)
        r = self.client.post(reverse('content_manager:review', args=['announcements', a.pk]), {'decision': 'approve', 'next': 'http://evil.example/'})
        self.assertNotIn('evil', r['Location'])
