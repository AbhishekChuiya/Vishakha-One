"""Update 48: bulk upload of content from Excel/CSV, and per-event Attend / Decline."""
import io
import zipfile
from datetime import timedelta
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook
from PIL import Image

from contenthub import bulk_upload as bu
from contenthub.models import Announcement, DailyThought, Event, EventRSVP, JobOpening, NewJoiner, Resource
from portal.models import Award, PushSubscription
from portal.test_batchb import person


def xlsx(head, rows, sheet='Upload'):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(head)
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    b.seek(0)
    b.name = 'sheet.xlsx'
    return b


def csvfile(text, name='sheet.csv'):
    b = io.BytesIO(text.encode('utf-8'))
    b.name = name
    return b


def png():
    b = io.BytesIO()
    Image.new('RGB', (20, 20), 'red').save(b, 'PNG')
    return b.getvalue()


def zipped(**files):
    """zipped(asha__png=bytes) -> a ZIP holding asha.png"""
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for name, data in files.items():
            z.writestr(name.replace('__', '.'), data)
    b.seek(0)
    b.name = 'files.zip'
    return b


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = person('96000001', superuser=True)
        self.c = Client()
        self.c.force_login(self.adm)
        self.url = reverse('content_manager:bulk_upload')

    def upload(self, typ, sheet, zip_file=None, mode='draft', **extra):
        data = {'type': typ, 'file': sheet, 'mode': mode, **extra}
        if zip_file is not None:
            data['files_zip'] = zip_file
        return self.c.post(self.url, data)


class PageTests(Base):
    def test_page_lists_every_type_for_admin(self):
        r = self.c.get(self.url)
        for label in ('Rewards &amp; Recognition', 'New Joiners', 'News &amp; Announcements', 'Policies &amp; Documents', 'Job Openings', 'Events', 'Thought of the Day'):
            self.assertContains(r, label)
        self.assertContains(self.c.get(reverse('content_manager:dashboard')), 'Bulk upload')

    def test_employee_without_rights_is_refused(self):
        e = Client()
        e.force_login(person('96000002'))
        self.assertEqual(e.get(self.url).status_code, 403)
        self.assertEqual(e.get(reverse('content_manager:bulk_upload_sample', args=['joiners'])).status_code, 404)

    def test_anonymous_goes_to_sign_in(self):
        self.assertEqual(Client().get(self.url).status_code, 302)

    def test_every_sample_downloads_and_reads_back(self):
        for key in bu.specs():
            for fmt in ('xlsx', 'csv'):
                r = self.c.get(reverse('content_manager:bulk_upload_sample', args=[key]) + f'?format={fmt}')
                self.assertEqual(r.status_code, 200, key)
                spec = bu.specs()[key]
                rows = bu.read_table('x.' + fmt, r.content)
                start, mapping = bu._header(spec, rows)
                self.assertEqual({c.name for c in mapping.values()}, {c.name for c in spec.cols})

    def test_sample_rows_are_ignored_on_upload(self):
        spec = bu.specs()['jobs']
        content, name, _ = bu.sample_file(spec, 'xlsx')
        b = io.BytesIO(content)
        b.name = name
        r = self.upload('jobs', b)
        self.assertContains(r, 'no rows to upload')
        self.assertEqual(JobOpening.objects.count(), 0)


class RecognitionTests(Base):
    HEAD = ['Name', 'Designation', 'Department', 'Award category', 'What they did', 'Photo file name']

    def sheet(self):
        return xlsx(self.HEAD, [['Example: Sample', 'x', 'y', 'z', 'w', ''],
                                ['Asha Verma', 'Exec', 'Finance', 'Spot Reward', 'Closed books', 'asha.png'],
                                ['Ravi Shah', '', 'IT', 'Kaizen Star', '', '']])

    def test_adds_cards_with_photos_and_skips_duplicates(self):
        r = self.upload('recognition', self.sheet(), zipped(asha__png=png()), mode='publish')
        self.assertContains(r, '2 added')
        self.assertEqual(Award.objects.count(), 2)
        a = Award.objects.get(person_name='Asha Verma')
        self.assertTrue(a.is_published and a.image and a.created_by == self.adm)
        r = self.upload('recognition', self.sheet(), zipped(asha__png=png()), mode='publish')
        self.assertContains(r, '2 already in the portal')
        self.assertEqual(Award.objects.count(), 2)

    def test_keep_hidden(self):
        self.upload('recognition', xlsx(['Name', 'Award category'], [['Meera', 'Star']]), mode='draft')
        self.assertFalse(Award.objects.get().is_published)

    def test_missing_photo_reports_the_row_only(self):
        r = self.upload('recognition', xlsx(['Name', 'Photo file name'], [['Good', ''], ['Bad', 'nothere.png']]), zipped(other__png=png()))
        self.assertContains(r, '1 added')
        self.assertContains(r, '1 need fixing')
        self.assertContains(r, 'nothere.png')
        self.assertEqual(Award.objects.count(), 1)


class JoinerTests(Base):
    def test_joiners_get_a_title_and_date(self):
        sheet = xlsx(['Name', 'Designation', 'Department', 'Location', 'Joining date', 'Photo file name'],
                     [['Rohan Mehta', 'Sales Exec', 'Sales', 'Mumbai', '15-Jan-2026', 'rohan.png'], ['No Date', 'x', 'y', '', '', '']])
        r = self.upload('joiners', sheet, zipped(rohan__png=png()))
        self.assertContains(r, '1 added')
        self.assertContains(r, 'Joining date')
        j = NewJoiner.objects.get()
        self.assertEqual((j.title, str(j.joining_date), j.approval_status, j.is_published), ('Welcome Rohan Mehta', '2026-01-15', 'draft', False))
        self.assertTrue(j.photo)

    def test_publish_now_is_live(self):
        self.upload('joiners', xlsx(['Name', 'Designation', 'Department', 'Joining date'], [['Nita', 'a', 'b', '2026-02-01']]), mode='publish')
        j = NewJoiner.objects.get()
        self.assertTrue(j.is_published and j.approval_status == 'approved')
        self.assertIn(j, NewJoiner.objects.visible())

    def test_bad_image_is_rejected_by_the_normal_form_rules(self):
        r = self.upload('joiners', xlsx(['Name', 'Designation', 'Department', 'Joining date', 'Photo file name'],
                                        [['A', 'b', 'c', '2026-02-01', 'fake.png']]), zipped(fake__png=b'not an image'))
        self.assertContains(r, '1 need fixing')
        self.assertEqual(NewJoiner.objects.count(), 0)


class OtherTypeTests(Base):
    def test_announcements_categories_and_publish_cap(self):
        head = ['Title', 'Category', 'Priority', 'Pin to the top']
        r = self.upload('announcements', xlsx(head, [['Diwali', 'Announcement', 'Important', 'Yes'], ['Cricket', 'Company News', '', ''], ['Bad', 'Nonsense', '', '']]))
        self.assertContains(r, '2 added')
        self.assertContains(r, '1 need fixing')
        a = Announcement.objects.get(title='Diwali')
        self.assertEqual((a.category, a.priority, a.is_pinned, a.is_published), ('announcement', 'important', True, False))
        r = self.upload('announcements', xlsx(['Title'], [[f'N{i}'] for i in range(11)]), mode='publish')
        self.assertContains(r, 'no more than 10')
        self.assertEqual(Announcement.objects.filter(title__startswith='N').count(), 0)

    def test_resources_need_file_or_link(self):
        head = ['Title', 'Type', 'File name', 'Link']
        r = self.upload('resources', xlsx(head, [['Leave Policy', 'Policy', 'leave.pdf', ''],
                                                 ['Welcome video', 'Policy Videos', '', 'https://youtu.be/dQw4w9WgXcQ'],
                                                 ['Empty', 'Policy', '', '']]), zipped(leave__pdf=b'%PDF-1.4 x'))
        self.assertContains(r, '2 added')
        self.assertContains(r, '1 need fixing')
        self.assertEqual(Resource.objects.get(title='Leave Policy').kind, 'policy')

    def test_jobs_and_thoughts(self):
        self.upload('jobs', xlsx(['Job title', 'Department', 'Location', 'Last date to apply'], [['Accountant', 'Finance', 'Pune', '30/06/2026']]))
        self.assertEqual(str(JobOpening.objects.get().deadline), '2026-06-30')
        self.upload('thoughts', xlsx(['Thought', 'Said by', 'Show on (date)'], [['Begin today.', 'Anon', '01-Apr-2026']]))
        self.assertEqual(str(DailyThought.objects.get().show_on), '2026-04-01')

    def test_csv_with_semicolons_and_headings_in_any_order(self):
        r = self.upload('jobs', csvfile('Location;Department;Job title\nPune;Finance;Clerk\n'))
        self.assertContains(r, '1 added')

    def test_missing_required_heading(self):
        self.assertContains(self.upload('jobs', xlsx(['Job title'], [['x']])), 'Could not find the table')

    def test_check_only_saves_nothing(self):
        r = self.upload('jobs', xlsx(['Job title', 'Department', 'Location'], [['A', 'B', 'C']]), check_only='on')
        self.assertContains(r, 'nothing was saved')
        self.assertContains(r, '1 ready to add')
        self.assertEqual(JobOpening.objects.count(), 0)

    def test_too_many_rows(self):
        r = self.upload('thoughts', xlsx(['Thought', 'Show on (date)'], [[f't{i}', '2026-01-01'] for i in range(bu.MAX_ROWS + 1)]))
        self.assertContains(r, 'at most')
        self.assertEqual(DailyThought.objects.count(), 0)

    def test_wrong_file_type_and_bad_zip(self):
        b = io.BytesIO(b'hello')
        b.name = 'x.txt'
        self.assertContains(self.upload('jobs', b), 'Excel (.xlsx) or CSV')
        z = io.BytesIO(b'not a zip')
        z.name = 'f.zip'
        self.assertContains(self.upload('recognition', xlsx(['Name'], [['A']]), z), 'not a valid ZIP')


class PermissionTests(Base):
    def test_non_approver_cannot_publish_but_can_submit(self):
        hr = person('96000010', 'HR')
        c = Client()
        c.force_login(hr)

        def sheet():
            return xlsx(['Job title', 'Department', 'Location'], [['Clerk', 'HR', 'Pune']])
        r = c.post(self.url, {'type': 'jobs', 'file': sheet(), 'mode': 'publish'})
        self.assertContains(r, 'Only an approver')
        self.assertEqual(JobOpening.objects.count(), 0)
        c.post(self.url, {'type': 'jobs', 'file': sheet(), 'mode': 'submit'})
        j = JobOpening.objects.get()
        self.assertEqual((j.approval_status, j.is_published, j.submitted_by), ('pending', False, hr))

    def test_cannot_upload_a_type_without_permission(self):
        c = Client()
        c.force_login(person('96000011', 'Reception'))
        c.post(self.url, {'type': 'jobs', 'file': xlsx(['Job title', 'Department', 'Location'], [['A', 'B', 'C']]), 'mode': 'draft'})
        self.assertEqual(JobOpening.objects.count(), 0)


class EventTests(Base):
    def test_bulk_events_and_rsvp_flag(self):
        head = ['Event name', 'Starts on', 'Location', 'Repeats', 'Ask employees to attend or decline']
        r = self.upload('events', xlsx(head, [['Town Hall', '20-Mar-2030 16:00', 'Hall', '', 'Yes'],
                                              ['Weekly Connect', '21-Mar-2030 10:30', '', 'Every week', ''],
                                              ['No time', '20-Mar-2030', '', '', '']]), mode='publish')
        self.assertContains(r, '2 added')
        self.assertContains(r, 'add the time')
        self.assertTrue(Event.objects.get(title='Town Hall').requires_rsvp)
        w = Event.objects.get(title='Weekly Connect')
        self.assertFalse(w.requires_rsvp)
        self.assertEqual(w.recurrence, 'weekly')
        self.assertEqual(timezone.localtime(w.starts_at).strftime('%H:%M'), '10:30')   # read in Indian time

    def test_form_has_the_switch_off_by_default(self):
        r = self.c.get(reverse('content_manager:new', args=['events']))
        self.assertContains(r, 'requires_rsvp')
        self.assertNotContains(r, 'name="requires_rsvp" checked')

    def test_new_event_default_is_no_buttons(self):
        self.assertFalse(Event._meta.get_field('requires_rsvp').default)

    def test_saving_an_event_with_the_switch(self):
        form_data = {'title': 'Offsite', 'starts_at': '2030-05-01T10:00', 'recurrence': 'none', 'remind_before_minutes': 60,
                     'remind_audience': 'registered', 'requires_rsvp': 'on', 'display_order': 0, 'save_action': 'draft'}
        self.c.post(reverse('content_manager:new', args=['events']), form_data)
        self.assertTrue(Event.objects.get(title='Offsite').requires_rsvp)
        form_data.update(title='Plain')
        form_data.pop('requires_rsvp')
        self.c.post(reverse('content_manager:new', args=['events']), form_data)
        self.assertFalse(Event.objects.get(title='Plain').requires_rsvp)


class RsvpPerEventTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = person('96000020')
        self.c = Client()
        self.c.force_login(self.u)
        base = dict(is_published=True, approval_status='approved', published_at=timezone.now() - timedelta(days=1),
                    starts_at=timezone.now() + timedelta(days=3))
        self.with_rsvp = Event.objects.create(title='Needs reply', requires_rsvp=True, **base)
        self.plain = Event.objects.create(title='Just info', requires_rsvp=False, **base)

    def test_buttons_only_on_events_that_ask(self):
        html = self.c.get('/events/').content.decode()
        a, b = html.index('Needs reply'), html.index('Just info')
        card_a = html[html.rfind('<article', 0, a):html.index('</article>', a)]
        card_b = html[html.rfind('<article', 0, b):html.index('</article>', b)]
        self.assertIn('Attend', card_a)
        self.assertNotIn('Attend', card_b)
        self.assertNotIn('Decline', card_b)
        self.assertNotIn(reverse('portal:event_rsvp', args=[self.plain.pk]), html)

    def test_server_refuses_a_reply_for_an_event_that_does_not_ask(self):
        day = timezone.localtime(self.plain.starts_at).date().isoformat()
        self.c.post(reverse('portal:event_rsvp', args=[self.plain.pk]), {'occurrence': day, 'status': 'going'})
        self.assertEqual(EventRSVP.objects.count(), 0)
        self.c.post(reverse('portal:event_rsvp', args=[self.with_rsvp.pk]), {'occurrence': day, 'status': 'going'})
        self.assertEqual(EventRSVP.objects.count(), 1)

    def test_participants_link_only_for_events_that_ask(self):
        adm = Client()
        adm.force_login(person('96000021', superuser=True))
        r = adm.get(reverse('content_manager:list', args=['events']))
        self.assertContains(r, reverse('content_manager:event_participants', args=[self.with_rsvp.pk]))
        self.assertNotContains(r, reverse('content_manager:event_participants', args=[self.plain.pk]))

    def test_reminder_for_plain_event_goes_to_everyone_with_notifications(self):
        self.plain.starts_at = timezone.now() + timedelta(minutes=30)
        self.plain.remind_before_minutes = 60
        self.plain.remind_audience = 'registered'
        self.plain.save()
        self.with_rsvp.remind_before_minutes = 0
        self.with_rsvp.save()
        PushSubscription.objects.create(user=self.u, endpoint='https://example.com/e', p256dh='k', auth='a')
        out = StringIO()
        call_command('send_event_reminders', '--dry-run', stdout=out)
        self.assertIn('Just info', out.getvalue())
        self.assertIn('1 people', out.getvalue())
