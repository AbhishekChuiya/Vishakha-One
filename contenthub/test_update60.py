from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from contenthub.models import Resource, ResourceVersion
from contenthub.test_update59 import pdf_with, pub
from portal.models import PageView
from portal.test_batchb import person


class Update60(TestCase):
    def setUp(self):
        self.emp = person('emp60'); self.admin = person('adm60', superuser=True)
        self.client.force_login(self.emp)

    def test_search_hit_opens_the_pdf_viewer_at_the_word(self):
        d = pub(title='ICICI offer', kind='bank_benefit', file=pdf_with('ICICI salary account benefits'))
        r = self.client.get('/search/', {'q': 'salary'})
        self.assertContains(r, '/view/%d/?q=salary' % d.pk)
        v = self.client.get('/view/%d/' % d.pk, {'q': 'salary'})
        self.assertContains(v, 'value="salary"'); self.assertContains(v, 'pdf.min.js')
        self.assertTrue(PageView.objects.filter(ref='resource:%d' % d.pk).exists())
        sug = self.client.get('/search/suggest/', {'q': 'salary'}).json()
        self.assertIn('/view/%d/' % d.pk, str(sug))

    def test_viewer_only_for_pdfs(self):
        d = pub(title='Plain', kind='document', external_url='https://example.com')
        self.assertEqual(self.client.get('/view/%d/' % d.pk).status_code, 404)

    def test_new_file_keeps_old_version(self):
        d = pub(title='Leave Policy', kind='policy', version='1.0', version_note='First', file=pdf_with('old text'))
        self.assertNotContains(self.client.get('/documents/?category=policy'), 'Updated version')
        old_name = d.file.name
        d.file = pdf_with('new text'); d.version = '2.0'; d.version_note = 'Notice 60 days'; d.save()
        v = ResourceVersion.objects.get(resource=d)
        self.assertEqual((v.version, v.file.name), ('1.0', old_name))
        page = self.client.get('/documents/?category=policy').content.decode()
        self.assertIn('Updated version 2.0', page); self.assertIn('Older versions (1)', page); self.assertIn('Version 1.0', page)
        d.title = 'Leave Policy 2'; d.save()                           # an ordinary edit adds no version
        self.assertEqual(d.versions.count(), 1)

    def test_insights_show_names(self):
        d = pub(title='Safety Manual', kind='policy', file=pdf_with('x'))
        PageView.objects.create(user=self.emp, employee_id='E60', path='/open/', section='Documents', ref='resource:%d' % d.pk)
        self.client.force_login(self.admin)
        r = self.client.get(reverse('content_manager:content_insights'))
        self.assertContains(r, 'Safety Manual'); self.assertContains(r, 'See everyone')
        r = self.client.get(reverse('content_manager:content_insights_who', args=['resource-%d' % d.pk]))
        self.assertContains(r, 'Safety Manual')
        csv = self.client.get(reverse('content_manager:content_insights_who', args=['resource-%d' % d.pk]), {'export': 'csv'})
        self.assertEqual(csv['Content-Type'].split(';')[0], 'text/csv')
        self.assertEqual(self.client.get(reverse('content_manager:content_insights_who', args=['bogus-1'])).status_code, 404)

    def test_csr_banner_defaults_and_override(self):
        h = self.client.get('/').content.decode()
        self.assertIn('Corporate Social Responsibility', h); self.assertIn('Giving Back Together', h)
        self.assertIn('https://vishakhafoundation.org/', h); self.assertIn('Visit Foundation Website', h)
        pub(title='Our Impact', kind='csr_cover', summary='Care in action', external_url='https://example.org/x')
        h = self.client.get('/').content.decode()
        self.assertIn('Our Impact', h); self.assertIn('https://example.org/x', h)

    def test_mobile_css(self):
        css = open('static/css/vone_polish.css').read()
        for needle in ('.vx-top .dn{display:none}', '.vx-search:focus-within', 'overflow-x:auto;scroll-snap-type'):
            self.assertIn(needle, css)
