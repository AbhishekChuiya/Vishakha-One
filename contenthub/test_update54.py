from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from contenthub.models import Announcement, Resource
from portal.test_batchb import person
import base64

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')


class Update54(TestCase):
    def setUp(self):
        self.u = person('adm54', superuser=True)
        self.client.force_login(self.u)
        Announcement.objects.create(title='PhotoOne', category='gallery', image=SimpleUploadedFile('a.png', PNG, 'image/png'), approval_status='approved', is_published=True)
        Announcement.objects.create(title='NewsOne', category='news', attachment=SimpleUploadedFile('n.pdf', b'%PDF-1.4', 'application/pdf'))
        Announcement.objects.create(title='AnnOne', category='announcement')
        Resource.objects.create(title='PolicyOne', kind='policy', file=SimpleUploadedFile('p.pdf', b'%PDF-1.4'))

    def test_tabs_and_filter(self):
        r = self.client.get(reverse('content_manager:list', args=['announcements']))
        self.assertContains(r, 'cm-typetabs'); self.assertContains(r, 'Announcements')
        self.assertContains(r, 'PDF'); self.assertNotContains(r, 'PhotoOne')        # photos live under Life at Vishakha
        r = self.client.get(reverse('content_manager:list', args=['announcements']), {'type': 'news'})
        self.assertContains(r, 'NewsOne'); self.assertNotContains(r, 'AnnOne')
        r = self.client.get(reverse('content_manager:list', args=['announcements']), {'area': 'life'})
        self.assertContains(r, 'PhotoOne'); self.assertContains(r, 'cm-thumb-btn')

    def test_resources_tabs(self):
        r = self.client.get(reverse('content_manager:list', args=['resources']))
        self.assertContains(r, 'Policies'); self.assertContains(r, 'cm-file')

    def test_form_shows_current(self):
        a = Announcement.objects.get(title='PhotoOne')
        r = self.client.get(reverse('content_manager:edit', args=['announcements', a.pk]))
        self.assertContains(r, 'Currently attached'); self.assertContains(r, 'data-full')

    def test_queue_preview(self):
        a = Announcement.objects.get(title='NewsOne'); a.approval_status = 'pending'; a.save()
        r = self.client.get(reverse('content_manager:approval_queue'))
        self.assertContains(r, 'NewsOne'); self.assertContains(r, 'cm-file')
