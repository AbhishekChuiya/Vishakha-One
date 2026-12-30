import re
from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from contenthub.models import Announcement, Resource, Event
from contenthub import navmenu
from portal.test_batchb import person


def pub(model, **kw):
    return model.objects.create(approval_status='approved', is_published=True, **kw)


class Update57(TestCase):
    def setUp(self):
        self.client.force_login(person('adm57', superuser=True))
        pdf = lambda n: SimpleUploadedFile(n, b'%PDF-1.4')
        pub(Resource, title='InsiderOne', kind='insider', file=pdf('i.pdf'))
        pub(Resource, title='PolicyOne', kind='policy', file=pdf('p.pdf'))
        pub(Resource, title='BrochureOne', kind='brochure', file=pdf('b.pdf'))
        pub(Resource, title='PolicyVideoOne', kind='video', external_url='https://example.com/v')
        pub(Resource, title='FilmOne', kind='corporate_film', external_url='https://example.com/f')

    def test_documents_all_is_shelves(self):
        r = self.client.get(reverse('portal:section', args=['documents']))
        html = r.content.decode()
        for label in ('Vishakha Insider', 'Policies', 'Brochures &amp; Brand', 'Policy &amp; training videos'):
            self.assertIn('<h2>%s</h2>' % label, html)
        shelf = lambda name: html[html.index('<h2>%s</h2>' % name):].split('</section>')[0]
        self.assertIn('InsiderOne', shelf('Vishakha Insider')); self.assertNotIn('PolicyOne', shelf('Vishakha Insider'))
        self.assertIn('PolicyOne', shelf('Policies')); self.assertNotIn('BrochureOne', shelf('Policies'))
        self.assertIn('PolicyVideoOne', shelf('Policy &amp; training videos'))
        self.assertNotIn('FilmOne', html)

    def test_documents_filter_is_flat(self):
        r = self.client.get(reverse('portal:section', args=['documents']), {'category': 'policy'})
        self.assertContains(r, 'PolicyOne'); self.assertNotContains(r, 'InsiderOne'); self.assertNotContains(r, 'shelf')

    def test_life_shows_only_company_films(self):
        r = self.client.get(reverse('portal:section', args=['life']), {'category': 'videos'})
        self.assertContains(r, 'FilmOne'); self.assertNotContains(r, 'PolicyVideoOne')
        home = self.client.get(reverse('portal:home')).content.decode()
        self.assertIn('FilmOne', home); self.assertIn('id="h-pvid"', home)  # policy videos now have their own home shelf (Update 72)

    def test_news_has_no_events(self):
        r = self.client.get(reverse('portal:section', args=['news']))
        self.assertNotContains(r, 'Upcoming events')

    def test_same_window_links(self):
        for url in (reverse('portal:section', args=['documents']), reverse('portal:section', args=['life']), reverse('portal:home')):
            html = self.client.get(url).content.decode()
            body = html[html.index('<main'):]
            for tag in re.findall(r'<a [^>]*href="/open/\d+/[^>]*>', body):
                self.assertNotIn('_blank', tag, tag)

    def test_menu_has_groups_and_home_follows_it(self):
        html = self.client.get(reverse('portal:home')).content.decode()
        nav = html[html.index('class="vx-nav"'):html.index('</nav>', html.index('class="vx-nav"'))]
        for g in ('Workspace', 'Library', 'People', 'Services'):
            self.assertIn('>%s<' % g, nav)
        order = lambda k: int(re.search(r"aria-labelledby=\"h-%s\"" % k, html) and re.search(r'style="order:(\d+)"[^>]*aria-labelledby="h-%s"' % k, html).group(1))
        self.assertLess(order('events'), order('cook'))
        self.client.post(reverse('content_manager:menu_order'), {'menu': 'employee', 'key': 'events', 'dir': 'up'})
        self.client.post(reverse('content_manager:menu_order'), {'menu': 'employee', 'key': 'events', 'dir': 'up'})
        self.client.post(reverse('content_manager:menu_order'), {'menu': 'employee', 'key': 'events', 'dir': 'up'})
        self.assertEqual([i[0] for i in navmenu.employee_items()][0], 'events')

    def test_buttons_are_flat(self):
        css = open('static/css/vone_polish.css').read()
        self.assertNotIn('3D buttons: every button', css)
        self.assertNotIn('--b3-lip', css)

    def test_cm_policy_videos_are_documents(self):
        r = self.client.get(reverse('content_manager:list', args=['resources']))
        self.assertContains(r, 'PolicyVideoOne'); self.assertNotContains(r, 'FilmOne')
        r = self.client.get(reverse('content_manager:list', args=['resources']), {'area': 'life'})
        self.assertContains(r, 'FilmOne'); self.assertNotContains(r, 'PolicyVideoOne')
