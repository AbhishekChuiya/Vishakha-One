from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from contenthub.models import Announcement
from portal.test_batchb import person
import io
from PIL import Image


def png():
    b = io.BytesIO(); Image.new('RGB', (40, 30), 'red').save(b, 'PNG'); return SimpleUploadedFile('p.png', b.getvalue(), 'image/png')


class Update58(TestCase):
    def setUp(self):
        self.client.force_login(person('adm58', superuser=True))

    def pub(self, **kw):
        return Announcement.objects.create(approval_status='approved', is_published=True, **kw)

    def test_news_has_no_recognition(self):
        self.pub(title='RecoPost', category='recognition'); self.pub(title='NewsPost', category='news')
        r = self.client.get('/news/')
        self.assertContains(r, 'NewsPost'); self.assertNotContains(r, 'RecoPost'); self.assertNotContains(r, 'category=recognition')

    def test_life_form_has_selectable_category_and_saves_album(self):
        r = self.client.get('/content-manager/announcements/new/?area=life')
        self.assertContains(r, 'Celebrations'); self.assertNotContains(r, 'name="category"')
        r = self.client.post('/content-manager/announcements/new/?area=life', {'title': 'Diwali', 'album': 'celebrations', 'image': png(), 'published_at': '2026-12-23T10:00', 'priority': 'normal', 'display_order': '0', 'action': 'draft'})
        a = Announcement.objects.filter(title='Diwali').first()
        self.assertIsNotNone(a, 'none')
        self.assertEqual((a.category, a.album), ('gallery', 'celebrations'))

    def test_news_form_has_no_album(self):
        self.assertNotContains(self.client.get('/content-manager/announcements/new/'), 'name="album"')

    def test_life_album_filter(self):
        for t, al in (('PicA', 'celebrations'), ('PicB', 'csr')):
            self.pub(title=t, category='gallery', album=al, image=png())
        r = self.client.get('/life/', {'category': 'photos', 'album': 'csr'})
        self.assertContains(r, 'PicB'); self.assertNotContains(r, 'PicA')

    def test_apps_load_more_markup(self):
        r = self.client.get('/')
        self.assertContains(r, 'data-apps-more')
