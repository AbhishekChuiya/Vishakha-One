import io, base64
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from contenthub.models import Announcement, Resource
from portal.models import CompanyApplication
from portal.test_batchb import person


def png(color=(200, 50, 50)):
    b = io.BytesIO(); Image.new('RGB', (400, 300), color).save(b, 'PNG'); return b.getvalue()


class Update55(TestCase):
    def setUp(self):
        self.u = person('adm55', superuser=True)
        self.client.force_login(self.u)

    def test_preview_kind_and_doc_attrs(self):
        r = Resource.objects.create(title='Leave Policy', kind='policy', file=SimpleUploadedFile('l.pdf', b'%PDF-1.4'), approval_status='approved', is_published=True)
        self.assertEqual(r.preview_kind, 'pdf')
        r2 = Resource.objects.create(title='Sheet', kind='document', file=SimpleUploadedFile('s.xlsx', b'x'))
        self.assertEqual(r2.preview_kind, '')
        home = self.client.get(reverse('portal:home'))
        self.assertContains(home, 'data-doc-kind="pdf"')

    def test_frame_option_same_origin(self):
        r = self.client.get(reverse('portal:home'))
        self.assertEqual(r.headers.get('X-Frame-Options'), 'SAMEORIGIN')

    def test_feedback_moved(self):
        home = self.client.get(reverse('portal:home')).content.decode()
        self.assertNotIn('class="lbl">Feedback<', home)
        self.assertIn('Give feedback', home)
        h = self.client.get(reverse('portal:section', args=['help']))
        self.assertContains(h, reverse('portal:feedback'))

    def test_delete_application(self):
        a = CompanyApplication.objects.create(name='OldApp', url='https://x.example')
        r = self.client.get(reverse('content_manager:applications'))
        self.assertContains(r, 'Delete application')
        self.client.post(reverse('content_manager:applications'), {'action': 'delete', 'app_id': a.pk})
        self.assertFalse(CompanyApplication.objects.filter(pk=a.pk).exists())

    def test_delete_application_needs_permission(self):
        a = CompanyApplication.objects.create(name='KeepApp', url='https://x.example')
        self.client.force_login(person('plain55'))
        self.client.post(reverse('content_manager:applications'), {'action': 'delete', 'app_id': a.pk})
        self.assertTrue(CompanyApplication.objects.filter(pk=a.pk).exists())

    def test_size_hint_on_form(self):
        r = self.client.get(reverse('content_manager:new', args=['announcements']))
        self.assertContains(r, '1600 × 1200')

    def test_photo_bulk(self):
        url = reverse('content_manager:bulk_upload')
        page = self.client.get(url, {'type': 'photos'})
        self.assertContains(page, 'Choose your pictures')
        files = [SimpleUploadedFile('annual_day-1.png', png()), SimpleUploadedFile('annual_day-2.png', png((10, 90, 200))), SimpleUploadedFile('notes.txt', b'hi')]
        r = self.client.post(url, {'type': 'photos', 'photos': files, 'mode': 'draft'})
        self.assertContains(r, '2 added'); self.assertContains(r, 'not a picture')
        self.assertEqual(Announcement.objects.filter(category='gallery').count(), 2)
        self.assertTrue(Announcement.objects.filter(title='annual day 1').exists())
        # check-only saves nothing
        r = self.client.post(url, {'type': 'photos', 'photos': [SimpleUploadedFile('new_one.png', png((1, 2, 3)))], 'check_only': '1'})
        self.assertContains(r, 'ready to add')
        self.assertFalse(Announcement.objects.filter(title='new one').exists())

    def test_photo_bulk_publish_and_caption(self):
        url = reverse('content_manager:bulk_upload')
        self.client.post(url, {'type': 'photos', 'photos': [SimpleUploadedFile('a.png', png()), SimpleUploadedFile('b.png', png((9, 9, 9)))], 'caption': 'Annual Day', 'mode': 'publish'})
        qs = Announcement.objects.filter(category='gallery', is_published=True)
        self.assertEqual(sorted(qs.values_list('title', flat=True)), ['Annual Day 1', 'Annual Day 2'])

    def test_sheet_upload_page_still_works(self):
        r = self.client.get(reverse('content_manager:bulk_upload'), {'type': 'resources'})
        self.assertContains(r, 'Download the sample sheet'); self.assertContains(r, 'data-drop')
