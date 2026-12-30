import io
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image
from contenthub.models import Resource, PolicyAck
from contenthub.textindex import extract_text
from portal.test_batchb import person


def png(name='h.png'):
    b = io.BytesIO(); Image.new('RGB', (60, 90), 'white').save(b, 'PNG'); return SimpleUploadedFile(name, b.getvalue(), 'image/png')


def pdf_with(text):
    """A tiny but valid one-page PDF that contains `text`."""
    stream = f'BT /F1 14 Tf 20 100 Td ({text}) Tj ET'
    objs = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>',
            '<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>',
            f'<</Length {len(stream)}>>\nstream\n{stream}\nendstream', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>']
    out, offs = '%PDF-1.4\n', []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += f'{i} 0 obj\n{o}\nendobj\n'
    x = len(out)
    out += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n' + ''.join(f'{o:010d} 00000 n \n' for o in offs)
    out += f'trailer\n<</Root 1 0 R/Size {len(objs) + 1}>>\nstartxref\n{x}\n%%EOF'
    return SimpleUploadedFile('p.pdf', out.encode(), 'application/pdf')


def pub(**kw):
    return Resource.objects.create(approval_status='approved', is_published=True, **kw)


class Update59(TestCase):
    def setUp(self):
        self.admin = person('adm59', superuser=True)
        self.emp = person('emp59')
        self.client.force_login(self.emp)

    def test_holiday_calendar_page_and_menu(self):
        pub(title='2027 Head Office', kind='holiday_calendar', department='Head Office', file=png())
        pub(title='2027 Plant', kind='holiday_calendar', department='Plant', file=png('b.png'))
        r = self.client.get('/holidays/')
        self.assertContains(r, '2027 Head Office'); self.assertContains(r, '2027 Plant'); self.assertContains(r, 'hol-card')
        self.assertContains(self.client.get('/'), 'Holiday Calendar')
        self.assertNotContains(self.client.get('/documents/'), '2027 Head Office')     # it has its own page

    def test_acknowledge_flow_and_new_version(self):
        d = pub(title='Code of Conduct', kind='policy', requires_ack=True, version='1.0')
        self.assertContains(self.client.get('/'), 'waiting for your acknowledgement')
        self.assertContains(self.client.get('/documents/?category=policy'), 'I have read this')
        self.client.post(reverse('portal:acknowledge', args=[d.pk]), {'next': '/documents/?category=policy'})
        self.assertEqual(PolicyAck.objects.count(), 1)
        self.assertContains(self.client.get('/documents/?category=policy'), 'You have read this')
        self.assertNotContains(self.client.get('/'), 'waiting for your acknowledgement')
        d.version = '2.0'; d.save()                                           # a revised document: asked again
        self.assertContains(self.client.get('/documents/?category=policy'), 'I have read this')
        self.assertContains(self.client.get('/'), 'waiting for your acknowledgement')
        self.client.post(reverse('portal:acknowledge', args=[d.pk]), {'next': '//evil.example'})   # no open redirect
        self.assertEqual(PolicyAck.objects.filter(version='2.0').count(), 1)

    def test_ack_needs_flag(self):
        d = pub(title='Plain', kind='policy')
        self.assertEqual(self.client.post(reverse('portal:acknowledge', args=[d.pk])).status_code, 404)

    def test_cm_ack_report_and_csv(self):
        d = pub(title='Safety Rules', kind='policy', requires_ack=True, version='1')
        PolicyAck.objects.create(user=self.emp, resource=d, version='1')
        self.client.force_login(self.admin)
        r = self.client.get(reverse('content_manager:acknowledgements'))
        self.assertContains(r, 'Safety Rules')
        r = self.client.get(reverse('content_manager:acknowledgement_detail', args=[d.pk]), {'export': 'csv'})
        self.assertEqual(r['Content-Type'].split(';')[0], 'text/csv')
        self.assertNotIn('emp59', r.content.decode())                          # emp59 already read it
        self.assertContains(self.client.get(reverse('content_manager:content_insights')), 'Content insights')
        self.client.force_login(self.emp)
        self.assertEqual(self.client.get(reverse('content_manager:acknowledgements')).status_code, 403)

    def test_search_inside_documents(self):
        d = pub(title='Annual rules', kind='policy', file=pdf_with('Gratuity eligibility after five years'))
        self.assertIn('gratuity', d.search_text.lower())
        r = self.client.get('/search/', {'q': 'gratuity'})
        self.assertContains(r, 'Annual rules')
        self.assertContains(self.client.get('/documents/?category=policy&q=gratuity'), 'Annual rules')
        self.assertNotContains(self.client.get('/documents/?category=policy&q=zzzzqqq'), 'Annual rules')

    def test_unreadable_file_still_saves(self):
        d = pub(title='Bad', kind='policy', file=SimpleUploadedFile('x.pdf', b'not a pdf'))
        self.assertEqual(d.search_text, '')

    def test_header_spacer_css(self):
        css = open('static/css/vone_polish.css').read()
        self.assertIn('.vx-search~.vx-grow', css)


class Pwa59(TestCase):
    def test_offline_page_is_public_and_worker_caches_only_it(self):
        r = self.client.get('/offline/')
        self.assertContains(r, 'You are offline')
        js = self.client.get('/service-worker.js').content.decode()
        self.assertIn("OFFLINE = '/offline/'", js); self.assertIn("mode === 'navigate'", js)
        self.assertNotIn('cache.put', js); self.assertNotIn('addAll', js)
        names = [s['name'] for s in self.client.get('/manifest.webmanifest').json()['shortcuts']]
        self.assertIn('Holiday Calendar', names)
