from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from contenthub.models import Announcement, Resource, MenuOrder
from contenthub import navmenu
from portal.test_batchb import person
import io
from PIL import Image


def png():
    b = io.BytesIO(); Image.new('RGB', (40, 30), (200, 20, 20)).save(b, 'PNG'); return b.getvalue()


def pub(model, **kw):
    return model.objects.create(approval_status='approved', is_published=True, **kw)


class Update56(TestCase):
    def setUp(self):
        self.u = person('adm56', superuser=True)
        self.client.force_login(self.u)
        pub(Announcement, title='NewsA', category='news')
        pub(Announcement, title='PhotoA', category='gallery', image=SimpleUploadedFile('p.png', png(), 'image/png'))
        pub(Resource, title='PolicyA', kind='policy', file=SimpleUploadedFile('p.pdf', b'%PDF-1.4'))
        pub(Resource, title='BrochureA', kind='brochure', file=SimpleUploadedFile('b.pdf', b'%PDF-1.4'))
        pub(Resource, title='FormA', kind='document', file=SimpleUploadedFile('f.pdf', b'%PDF-1.4'))
        pub(Resource, title='VideoA', kind='corporate_film', external_url='https://example.com/v')
        pub(Resource, title='CanteenA', kind='canteen_menu', file=SimpleUploadedFile('c.pdf', b'%PDF-1.4'))

    # ------------------------------------------------ employee side
    def test_employee_menu_is_short(self):
        html = self.client.get(reverse('portal:home')).content.decode()
        nav = html[html.index('class="vx-nav"'):html.index('</nav>', html.index('class="vx-nav"'))]
        for gone in ('>Policies<', 'Video Library', 'Brochures &amp; Brand', '>Birthdays<', 'Polls &amp; Quizzes', 'Employee Services'):
            self.assertNotIn(gone, nav)
        for kept in ('Documents', 'Life at Vishakha', 'News &amp; Announcements', 'Events &amp; Activities', 'Canteen Menu'):
            self.assertIn(kept, nav)

    def test_old_pages_redirect(self):
        for old, new in (('policies', 'documents'), ('collateral', 'documents'), ('videos', 'life'), ('services', 'help')):
            r = self.client.get(reverse('portal:section', args=[old]))
            self.assertEqual(r.status_code, 302); self.assertIn('/%s/' % new, r['Location'])

    def test_documents_filter(self):
        url = reverse('portal:section', args=['documents'])
        r = self.client.get(url); self.assertContains(r, 'PolicyA'); self.assertContains(r, 'BrochureA'); self.assertContains(r, 'FormA')
        self.assertNotContains(r, 'CanteenA'); self.assertNotContains(r, 'VideoA')
        r = self.client.get(url, {'category': 'policy'}); self.assertContains(r, 'PolicyA'); self.assertNotContains(r, 'BrochureA')
        r = self.client.get(url, {'category': 'brochure'}); self.assertContains(r, 'BrochureA'); self.assertNotContains(r, 'PolicyA')

    def test_life_page(self):
        url = reverse('portal:section', args=['life'])
        r = self.client.get(url); self.assertContains(r, 'PhotoA'); self.assertContains(r, 'VideoA')
        r = self.client.get(url, {'category': 'photos'}); self.assertContains(r, 'PhotoA'); self.assertNotContains(r, 'VideoA')
        r = self.client.get(url, {'category': 'videos'}); self.assertContains(r, 'VideoA'); self.assertNotContains(r, 'PhotoA')

    def test_news_has_no_gallery(self):
        url = reverse('portal:section', args=['news'])
        r = self.client.get(url); self.assertContains(r, 'NewsA'); self.assertNotContains(r, 'PhotoA')
        r = self.client.get(url, {'category': 'gallery'}); self.assertNotContains(r, 'PhotoA')

    def test_benefits_without_guidance(self):
        r = self.client.get(reverse('portal:section', args=['benefits']))
        self.assertNotContains(r, 'Guidance')

    def test_polls_tab_on_events(self):
        r = self.client.get(reverse('portal:section', args=['events']))
        self.assertContains(r, reverse('portal:engage'))
        r = self.client.get(reverse('portal:engage')); self.assertContains(r, 'subtabs')

    # ------------------------------------------------ Content Manager
    def test_cm_menu(self):
        html = self.client.get(reverse('content_manager:dashboard')).content.decode()
        nav = html[html.index('class="vx-nav"'):html.index('</nav>', html.index('class="vx-nav"'))]
        for gone in ('>Birthdays<', 'Polls, Quizzes &amp; Surveys', 'Policies &amp; Documents'):
            self.assertNotIn(gone, nav)
        for kept in ('Life at Vishakha', '>Documents<', 'Events &amp; Activities', 'Menu order'):
            self.assertIn(kept, nav)

    def test_cm_news_excludes_photos_and_life_shows_them(self):
        r = self.client.get(reverse('content_manager:list', args=['announcements']))
        self.assertContains(r, 'NewsA'); self.assertNotContains(r, 'PhotoA'); self.assertNotContains(r, 'Photos <b>')
        r = self.client.get(reverse('content_manager:list', args=['announcements']), {'area': 'life'})
        self.assertContains(r, 'PhotoA'); self.assertNotContains(r, 'NewsA'); self.assertContains(r, 'cm-subnav')
        r = self.client.get(reverse('content_manager:list', args=['resources']), {'area': 'life'})
        self.assertContains(r, 'VideoA'); self.assertNotContains(r, 'PolicyA')

    def test_cm_documents_hide_canteen_and_videos(self):
        r = self.client.get(reverse('content_manager:list', args=['resources']))
        self.assertContains(r, 'PolicyA'); self.assertNotContains(r, 'CanteenA'); self.assertNotContains(r, 'VideoA')

    def test_cm_forms_choices(self):
        r = self.client.get(reverse('content_manager:new', args=['announcements']))
        self.assertNotContains(r, 'value="gallery"')
        r = self.client.get(reverse('content_manager:new', args=['announcements']), {'area': 'life'})
        self.assertNotContains(r, 'name="category"'); self.assertContains(r, 'Celebrations')
        r = self.client.get(reverse('content_manager:new', args=['resources']))
        self.assertNotContains(r, 'value="canteen_menu"'); self.assertNotContains(r, 'value="benefit_guide"'); self.assertNotContains(r, 'value="corporate_film"')
        r = self.client.get(reverse('content_manager:new', args=['resources']), {'area': 'life'})
        self.assertContains(r, 'value="corporate_film"'); self.assertNotContains(r, 'value="policy"')

    def test_cm_events_subnav(self):
        r = self.client.get(reverse('content_manager:list', args=['events']))
        self.assertContains(r, 'Polls, quizzes')
        r = self.client.get(reverse('content_manager:list', args=['activities'])); self.assertContains(r, 'cm-subnav')

    # ------------------------------------------------ menu order
    def test_menu_order(self):
        url = reverse('content_manager:menu_order')
        self.assertContains(self.client.get(url), 'Employee portal menu')
        before = [i[0] for g in navmenu.cm_ordered().values() for i in g]
        self.assertLess(before.index('canteen'), before.index('applications'))
        self.client.post(url, {'menu': 'cm', 'key': 'applications', 'dir': 'up'})
        after = [i[0] for g in navmenu.cm_ordered().values() for i in g]
        self.assertLess(after.index('applications'), after.index('canteen'))
        html = self.client.get(reverse('content_manager:dashboard')).content.decode()
        self.assertLess(html.index('>Applications<'), html.index('>Canteen Menu<'))
        self.client.post(url, {'menu': 'cm', 'dir': 'reset'})
        self.assertFalse(MenuOrder.objects.filter(menu='cm').exists())

    def test_employee_menu_order(self):
        self.client.post(reverse('content_manager:menu_order'), {'menu': 'employee', 'key': 'help', 'dir': 'up'})
        keys = [i[0] for i in navmenu.employee_items()]
        self.assertLess(keys.index('help'), keys.index('benefits'))
        self.client.post(reverse('content_manager:menu_order'), {'menu': 'employee', 'key': 'canteen', 'dir': 'up'})    # first of its group: stays in the group
        self.assertGreater([i[0] for i in navmenu.employee_items()].index('canteen'), [i[0] for i in navmenu.employee_items()].index('joiners'))

    def test_menu_order_admin_only(self):
        self.client.force_login(person('plain56'))
        r = self.client.post(reverse('content_manager:menu_order'), {'menu': 'cm', 'key': 'applications', 'dir': 'up'})
        self.assertIn(r.status_code, (302, 403))
        self.assertFalse(MenuOrder.objects.exists())
