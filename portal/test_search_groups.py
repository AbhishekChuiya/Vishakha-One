"""P1-37: results are grouped by content type and each result opens the selected item directly."""
import re
from datetime import timedelta
from html import unescape

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from contenthub.models import Activity, Announcement, Event, JobOpening, NewJoiner, Resource
from employees.models import EmployeeProfile
from portal.models import CompanyApplication

User = get_user_model()


def pub(model, **kw):
    kw.setdefault('is_published', True); kw.setdefault('approval_status', 'approved')
    kw.setdefault('published_at', timezone.now() - timedelta(hours=1))
    return model.objects.create(**kw)


class GroupedSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        u = User.objects.create_user('90008888', password='pw-search-12345-x')
        EmployeeProfile.objects.create(user=u, employee_id='90008888', company_email='srch@vishakha.com')
        cls.news = pub(Announcement, title='Zephyrix quarterly results', summary='Results', category='news')
        cls.policy = pub(Resource, title='Zephyrix travel policy', kind='policy', external_url='https://example.com/p')
        cls.doc = pub(Resource, title='Zephyrix handbook', kind='document', external_url='https://example.com/d')
        cls.video = pub(Resource, title='Zephyrix induction video', kind='training', external_url='https://example.com/v')
        cls.benefit = pub(Resource, title='Zephyrix health cover', kind='benefit')
        cls.brochure = pub(Resource, title='Zephyrix brochure', kind='brochure')
        cls.event = pub(Event, title='Zephyrix town hall', starts_at=timezone.now() + timedelta(days=3), location='Hall')
        cls.job = pub(JobOpening, title='Zephyrix engineer', department='Tech', location='Surat')
        cls.old_job = pub(JobOpening, title='Zephyrix retired role', department='Tech', location='Surat', deadline=timezone.localdate() - timedelta(days=2))
        cls.act = pub(Activity, title='Zephyrix pulse poll', kind='poll')
        cls.person = pub(NewJoiner, employee_name='Zephyrix Rao', designation='Analyst', department='Finance')
        cls.app = CompanyApplication.objects.create(name='Zephyrix Portal', category='Tools', url='https://example.com/app')
        cls.draft = pub(Announcement, title='Zephyrix secret draft', category='news', is_published=False, approval_status='draft')

    def setUp(self):
        self.client.force_login(User.objects.get(username='90008888'))

    def results(self):
        html = self.client.get('/search/', {'q': 'zephyrix'}).content.decode()
        groups = re.findall(r'<h2[^>]*>([^<]+)</h2>.*?<div class="rows">(.*?)</div></section>', html, re.S)
        return {unescape(t): re.findall(r'href="([^"]+)"><span class="r"><b>([^<]+)</b>', rows) for t, rows in groups}, html

    def test_every_content_type_has_its_own_group(self):
        groups, html = self.results()
        self.assertEqual(set(groups), {'Applications', 'Policies', 'Documents & Resources', 'Videos', 'News & Announcements',
                                       'Events & Activities', 'Careers', 'Polls, Quizzes & Surveys', 'New Joiners'})
        self.assertNotIn('secret draft', html); self.assertNotIn('retired role', html)

    def test_each_result_opens_the_selected_item(self):
        groups, _ = self.results()
        self.assertEqual(groups['News & Announcements'], [(f'/news/{self.news.pk}/', 'Zephyrix quarterly results')])
        self.assertEqual(groups['Polls, Quizzes & Surveys'], [(f'/engage/{self.act.pk}/', 'Zephyrix pulse poll')])
        self.assertEqual(groups['Events & Activities'][0][0], f'/events/#event-{self.event.pk}')
        self.assertEqual(groups['Policies'][0][0], 'https://example.com/p')
        self.assertEqual(groups['Videos'][0][0], 'https://example.com/v')
        self.assertEqual(groups['Careers'][0][0], '/careers/?q=Zephyrix%20engineer')
        self.assertEqual(groups['New Joiners'][0][0], '/joiners/?q=Zephyrix%20Rao')
        docs = dict((n, u) for u, n in groups['Documents & Resources'])
        self.assertEqual(docs['Zephyrix health cover'], '/benefits/')
        self.assertEqual(docs['Zephyrix brochure'], '/documents/?category=brochure')

    def test_internal_destinations_really_show_the_item(self):
        groups, _ = self.results()
        for title, items in groups.items():
            for url, name in items:
                if not url.startswith('/'):
                    continue
                page = self.client.get(url.split('#')[0])
                self.assertEqual(page.status_code, 200, url)
                self.assertContains(page, name.split()[-1] if title == 'New Joiners' else name, msg_prefix=url)
        self.assertContains(self.client.get('/events/'), f'id="event-{self.event.pk}"')

    def test_type_filter_limits_to_one_group_and_typos_still_match(self):
        for scope, expected in (('jobs', {'Careers'}), ('events', {'Events & Activities'}), ('engage', {'Polls, Quizzes & Surveys'}), ('videos', {'Videos'})):
            html = self.client.get('/search/', {'q': 'zephyrix', 'type': scope}).content.decode()
            found = {unescape(t) for t in re.findall(r'<h2[^>]*>([^<]+)</h2>', html)}
            self.assertEqual(found & expected, expected, scope)
            self.assertEqual(len(found - {'Search'}), len(expected), scope)
        self.assertContains(self.client.get('/search/', {'q': 'zefyrix tonw hal'}), 'Zephyrix town hall')

    def test_live_suggestions_open_the_item(self):
        data = self.client.get('/search/suggest/', {'q': 'zephyrix quarterly'}).json()
        urls = [i['url'] for g in data['groups'] if g['title'] == 'News' for i in g['items']]
        self.assertIn(f'/news/{self.news.pk}/', urls)
