import os
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

U = get_user_model()


class MediaAccessTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'content' / 'resources').mkdir(parents=True)
        (self.root / 'feedback').mkdir()
        (self.root / 'content' / 'resources' / 'policy.pdf').write_bytes(b'%PDF-1.4 hello world 0123456789')
        (self.root / 'content' / 'resources' / 'evil.html').write_text('<script>alert(1)</script>')
        (self.root / 'feedback' / 'shot.png').write_bytes(b'\x89PNG')
        (self.root.parent / 'secret.txt').write_text('top secret')
        self.ov = override_settings(MEDIA_ROOT=self.root)
        self.ov.enable()
        self.user = U.objects.create_user('mediauser', 'm@vishakha.com', 'pw-12345-x')

    def tearDown(self):
        self.ov.disable()
        self.tmp.cleanup()

    def test_anonymous_cannot_read_files(self):
        r = self.client.get('/media/content/resources/policy.pdf')
        self.assertEqual(r.status_code, 401)
        self.assertNotIn(b'hello', getattr(r, 'content', b''))

    def test_signed_in_can_read_and_gets_safe_headers(self):
        self.client.force_login(self.user)
        r = self.client.get('/media/content/resources/policy.pdf')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-1.4 hello world 0123456789')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        self.assertTrue(r['Content-Disposition'].startswith('inline'))

    def test_html_is_never_shown_inline(self):
        self.client.force_login(self.user)
        r = self.client.get('/media/content/resources/evil.html')
        self.assertTrue(r['Content-Disposition'].startswith('attachment'))
        self.assertIn('sandbox', r['Content-Security-Policy'])

    def test_feedback_screenshots_and_traversal_are_blocked(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/media/feedback/shot.png').status_code, 404)
        self.assertEqual(self.client.get('/media/content/../../secret.txt').status_code, 404)
        self.assertEqual(self.client.get('/media/%2e%2e/secret.txt').status_code, 404)
        self.assertEqual(self.client.get('/media/nothing/here.pdf').status_code, 404)

    def test_range_requests_for_video_seeking(self):
        self.client.force_login(self.user)
        r = self.client.get('/media/content/resources/policy.pdf', HTTP_RANGE='bytes=0-4')
        self.assertEqual(r.status_code, 206)
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-')
        self.assertEqual(r['Content-Range'], 'bytes 0-4/31')

    def test_nginx_accel_mode(self):
        self.client.force_login(self.user)
        with mock.patch.dict(os.environ, {'VONE_MEDIA_ACCEL': '/protected-media/'}):
            r = self.client.get('/media/content/resources/policy.pdf')
        self.assertEqual(r['X-Accel-Redirect'], '/protected-media/content/resources/policy.pdf')


class HeaderTests(TestCase):
    def test_headers_on_public_page(self):
        r = self.client.get('/accounts/login/')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        self.assertIn("frame-ancestors 'self'", r['Content-Security-Policy'])
        self.assertIn('microphone=(self)', r['Permissions-Policy'])
        self.assertTrue(r['Referrer-Policy'])
        self.assertIn('no-store', r['Cache-Control'])

    def test_signed_in_pages_are_not_cached(self):
        u = U.objects.create_superuser('hdr', 'h@vishakha.com', 'pw-12345-x')
        self.client.force_login(u)
        r = self.client.get('/content-manager/')
        self.assertIn('no-store', r['Cache-Control'])
        self.assertIn('Cookie', r['Vary'])
