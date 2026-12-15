from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from contenthub import notification_rules, push_signals
from contenthub.models import Event, JobOpening, NewJoiner, NotificationRule, PushedContent, Resource


class GenericPushTests(TestCase):
    def setUp(self):
        cache.clear()

    def on(self, key):
        NotificationRule.objects.update_or_create(key=key, defaults={'push_enabled': True, 'bell_enabled': False})
        notification_rules.clear_cache()

    def run_push(self, obj):
        with mock.patch('portal.push.enabled', return_value=True), mock.patch('portal.push.send_to_everyone', return_value=3) as send:
            n = push_signals.push_if_due(obj)
        return n, send

    def test_off_by_default(self):
        r = Resource.objects.create(title='Leave Policy', kind='policy', is_published=True, published_at=timezone.now())
        n, send = self.run_push(r)
        self.assertEqual(n, 0)
        send.assert_not_called()

    def test_policy_pushed_once_when_switched_on(self):
        self.on('policy')
        r = Resource.objects.create(title='Leave Policy', kind='policy', is_published=True, published_at=timezone.now())
        n, send = self.run_push(r)
        self.assertEqual(n, 3)
        self.assertIn('Leave Policy', send.call_args[0][0])
        n2, send2 = self.run_push(r)
        self.assertEqual(n2, 0)
        self.assertEqual(PushedContent.objects.count(), 1)

    def test_old_content_is_never_replayed(self):
        self.on('policy')
        r = Resource.objects.create(title='Old', kind='policy', published_at=timezone.now() - timezone.timedelta(days=3))
        self.assertEqual(self.run_push(r)[0], 0)

    def test_drafts_and_pending_are_not_pushed(self):
        self.on('event')
        e = Event.objects.create(title='Draft', is_published=False, published_at=timezone.now(), starts_at=timezone.now())
        self.assertEqual(self.run_push(e)[0], 0)
        e2 = Event.objects.create(title='Pending', approval_status='pending', published_at=timezone.now(), starts_at=timezone.now())
        self.assertEqual(self.run_push(e2)[0], 0)

    def test_each_kind_maps_to_its_switch(self):
        for key, obj in (('joiner', NewJoiner(employee_name='Asha', published_at=timezone.now())),
                         ('job', JobOpening(title='Fitter', published_at=timezone.now())),
                         ('document', Resource(title='Brochure', kind='brochure', published_at=timezone.now()))):
            self.assertEqual(push_signals._generic(obj)[0], key)

    def test_due_content_sweep_runs(self):
        self.on('policy')
        Resource.objects.create(title='Fresh', kind='policy', is_published=True, published_at=timezone.now())
        PushedContent.objects.all().delete()
        with mock.patch('portal.push.enabled', return_value=True), mock.patch('portal.push.send_to_everyone', return_value=1):
            self.assertEqual(push_signals.send_due_content(), 1)


class LikeAnimationWiringTests(TestCase):
    def test_both_like_buttons_use_the_shared_animation(self):
        js = open('static/js/vone_ui.js').read()
        self.assertEqual(js.count('likeFx(btn, d.liked);'), 2)
        self.assertIn('function likeFx', js)
        self.assertIn('"unpop"', js)

    def test_sound_wakes_on_gestures(self):
        js = open('static/js/vone_ui.js').read()
        self.assertIn('"pointerdown"', js)
        self.assertIn('turn on the notification sound', js)
