from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from contenthub.models import ContentNotification, Event
from portal.test_batchb import person
from portal.models import Award, AwardLike, LoginAttempt

User = get_user_model()


class Update50Tests(TestCase):
    def setUp(self):
        self.admin = person('97000001', superuser=True)
        self.emp = person('90002500')
        self.client.force_login(self.admin)

    def test_who_liked_page_and_list(self):
        a = Award.objects.create(person_name='Ravi', category='Star', is_published=True)
        AwardLike.objects.create(user=self.emp, award=a)
        r = self.client.get(reverse('content_manager:recognition_admin'))
        self.assertContains(r, 'who?')
        r = self.client.get(reverse('content_manager:recognition_likes', args=[a.pk]))
        self.assertContains(r, 'Test 90002500')
        r = self.client.get(reverse('content_manager:recognition_likes', args=[a.pk]) + '?export=csv')
        self.assertEqual(r.status_code, 200)

    def test_who_liked_requires_login(self):
        a = Award.objects.create(person_name='Ravi', category='Star')
        self.client.logout()
        r = self.client.get(reverse('content_manager:recognition_likes', args=[a.pk]))
        self.assertNotEqual(r.status_code, 200)

    def test_wrong_password_shows_name(self):
        LoginAttempt.objects.create(key='90002500', ip='1.2.3.4', success=False)
        LoginAttempt.objects.create(key='nobody', ip='1.2.3.4', success=False)
        r = self.client.get(reverse('content_manager:security'))
        self.assertContains(r, 'Test 90002500')
        self.assertContains(r, 'Unknown account')

    def test_bell_feed_includes_work_notifications_and_count(self):
        ContentNotification.objects.create(recipient=self.emp, actor=self.admin, section='news', object_id=1, title='T', message='m', kind='pending')
        self.client.force_login(self.emp)
        d = self.client.get('/notifications/feed/').json()
        self.assertGreaterEqual(d['unread_count'], 1)
        self.assertTrue(any(i.get('work') for i in d['items']))

    def test_home_has_has_new_class_when_unread(self):
        ContentNotification.objects.create(recipient=self.emp, actor=self.admin, section='news', object_id=1, title='T', message='m', kind='approved')
        self.client.force_login(self.emp)
        self.assertContains(self.client.get('/'), 'has-new')

    def test_notification_go_missing_record_goes_to_section_list(self):
        n = ContentNotification.objects.create(recipient=self.admin, actor=self.emp, section='news', object_id=99999, title='Gone', message='m', kind='pending')
        r = self.client.get(reverse('content_manager:notification_go', args=[n.pk]))
        self.assertEqual(r.status_code, 302)
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_notification_go_other_users_notification_is_not_opened(self):
        n = ContentNotification.objects.create(recipient=self.emp, actor=self.admin, section='news', object_id=1, title='T', message='m', kind='pending')
        r = self.client.get(reverse('content_manager:notification_go', args=[n.pk]))
        n.refresh_from_db()
        self.assertFalse(n.is_read)
        self.assertEqual(r.status_code, 404)
