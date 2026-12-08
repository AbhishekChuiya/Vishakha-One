"""Update 35: bulk select in the Content Manager, notification pop-up and sidebar highlight."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub.models import Announcement, ContentAuditEvent, ContentNotification
from portal.test_batchb import person


def make(title, **kw):
    kw.setdefault('approval_status', 'draft')
    return Announcement.objects.create(title=title, **kw)


class BulkTests(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = person('95000001', superuser=True)
        self.emp = person('95000002')
        self.a = Client(); self.a.force_login(self.adm)
        self.e = Client(); self.e.force_login(self.emp)
        self.url = reverse('content_manager:bulk', args=['announcements'])

    def post(self, action, objs, follow=False, **extra):
        return self.a.post(self.url, {'action': action, 'ids': [o.pk for o in objs], **extra}, follow=follow)

    def test_list_shows_checkboxes_and_bar(self):
        make('One'); make('Two')
        r = self.a.get(reverse('content_manager:list', args=['announcements']))
        self.assertContains(r, 'data-bulk-all'); self.assertContains(r, 'data-bulk-item'); self.assertContains(r, 'name="action" value="archive"')

    def test_publish_draft_archive_restore_delete(self):
        x, y = make('X'), make('Y')
        self.post('publish', [x, y]); x.refresh_from_db(); y.refresh_from_db()
        self.assertTrue(x.is_published and y.is_published); self.assertEqual(x.approval_status, 'approved')
        self.post('draft', [x]); x.refresh_from_db(); self.assertFalse(x.is_published); self.assertEqual(x.approval_status, 'draft')
        self.post('archive', [x, y]); x.refresh_from_db(); self.assertTrue(x.is_archived); self.assertFalse(x.is_published)
        self.post('restore', [x]); x.refresh_from_db(); self.assertFalse(x.is_archived)
        self.post('delete', [x, y]); self.assertEqual(Announcement.objects.count(), 0)

    def test_approve_only_pending_and_notifies(self):
        p = make('Pending', approval_status='pending', submitted_by=self.emp); d = make('Draft')
        r = self.post('approve', [p, d], follow=True)
        p.refresh_from_db(); d.refresh_from_db()
        self.assertTrue(p.is_published); self.assertEqual(p.approval_status, 'approved'); self.assertFalse(d.is_published)
        self.assertContains(r, '1 item approved'); self.assertContains(r, '1 skipped')
        self.assertTrue(ContentNotification.objects.filter(recipient=self.emp, kind='approved').exists())

    def test_audit_trail(self):
        x = make('Audited'); self.post('publish', [x])
        self.assertTrue(ContentAuditEvent.objects.filter(object_id=x.pk, action='published').exists())

    def test_non_approver_cannot_bulk(self):
        x = make('Mine', is_published=True, approval_status='approved')
        r = self.e.post(self.url, {'action': 'archive', 'ids': [x.pk]})
        x.refresh_from_db(); self.assertFalse(x.is_archived)
        self.e.post(self.url, {'action': 'delete', 'ids': [x.pk]}); self.assertEqual(Announcement.objects.count(), 1)

    def test_nothing_ticked_and_bad_action(self):
        self.assertContains(self.a.post(self.url, {'action': 'publish'}, follow=True), 'Tick at least one item')
        self.assertEqual(self.a.post(self.url, {'action': 'explode', 'ids': [1]}).status_code, 403)

    def test_get_not_allowed_and_login_required(self):
        self.assertEqual(self.a.get(self.url).status_code, 405)
        self.assertEqual(Client().post(self.url, {'action': 'publish', 'ids': [1]}).status_code, 302)

    def test_back_link_is_kept_but_only_inside_content_manager(self):
        x = make('B')
        r = self.post('publish', [x], back='/content-manager/announcements/?status=draft')
        self.assertEqual(r['Location'], '/content-manager/announcements/?status=draft')
        r = self.post('publish', [make('C')], back='https://evil.example/')
        self.assertEqual(r['Location'], reverse('content_manager:list', args=['announcements']))

    def test_archive_page_bulk_restore_across_sections(self):
        x = make('Old', is_archived=True)
        r = self.a.get(reverse('content_manager:archive_page'))
        self.assertContains(r, 'data-bulk-item'); self.assertContains(r, 'announcements:%d' % x.pk)
        self.a.post(reverse('content_manager:archive_bulk'), {'action': 'restore', 'items': ['announcements:%d' % x.pk]})
        x.refresh_from_db(); self.assertFalse(x.is_archived)

    def test_unknown_section_in_archive_bulk_is_ignored(self):
        r = self.a.post(reverse('content_manager:archive_bulk'), {'action': 'delete', 'items': ['nonsense:1']}, follow=True)
        self.assertEqual(r.status_code, 200)


class SidebarAndBellTests(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = person('95100001', superuser=True)
        self.a = Client(); self.a.force_login(self.adm)

    def active(self, html):
        import re
        return re.findall(r'<a class="vx-link on" href="([^"]+)"', html)

    def test_archive_is_highlighted(self):
        self.assertEqual(self.active(self.a.get(reverse('content_manager:archive_page')).content.decode()), [reverse('content_manager:archive_page')])

    def test_other_pages_still_highlight_one_item(self):
        for name in ('dashboard', 'translations', 'privacy_admin', 'recognition_admin', 'usage_report', 'security'):
            self.assertEqual(len(self.active(self.a.get(reverse('content_manager:' + name)).content.decode())), 1, name)
        self.assertEqual(len(self.active(self.a.get(reverse('content_manager:recognition_add')).content.decode())), 1)

    def test_bell_lists_notifications_with_structure(self):
        ContentNotification.objects.create(recipient=self.adm, section='announcements', object_id=1, title='Please review', message='Someone submitted this', kind='pending')
        h = self.a.get(reverse('content_manager:dashboard')).content.decode()
        self.assertIn('class="bl"', h); self.assertIn('cm-n-body', h); self.assertIn('Please review', h); self.assertIn('1 new', h); self.assertIn('Open notification center', h)

    def test_bell_has_dismiss_button_and_hides_read(self):
        n = ContentNotification.objects.create(recipient=self.adm, section='announcements', object_id=1, title='Open one', kind='pending')
        ContentNotification.objects.create(recipient=self.adm, section='announcements', object_id=2, title='Already read', kind='pending', is_read=True)
        h = self.a.get(reverse('content_manager:dashboard')).content.decode()
        self.assertIn(reverse('content_manager:notification_dismiss', args=[n.pk]), h)
        self.assertIn('Open one', h); self.assertNotIn('Already read', h)

    def test_dismiss_marks_read_and_returns_count(self):
        n = ContentNotification.objects.create(recipient=self.adm, section='announcements', object_id=1, title='A', kind='pending')
        ContentNotification.objects.create(recipient=self.adm, section='announcements', object_id=2, title='B', kind='pending')
        r = self.a.post(reverse('content_manager:notification_dismiss', args=[n.pk]), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.json(), {'ok': True, 'unread': 1})
        n.refresh_from_db(); self.assertTrue(n.is_read)

    def test_dismiss_is_post_only_and_private(self):
        other = person('95100002')
        n = ContentNotification.objects.create(recipient=other, section='announcements', object_id=1, title='Not yours', kind='pending')
        self.assertEqual(self.a.get(reverse('content_manager:notification_dismiss', args=[n.pk])).status_code, 405)
        self.assertEqual(self.a.post(reverse('content_manager:notification_dismiss', args=[n.pk])).status_code, 404)
        n.refresh_from_db(); self.assertFalse(n.is_read)

    def test_employee_dismiss_via_xhr(self):
        from datetime import timedelta
        from portal.test_a115_uat import make_employee
        emp = make_employee('bell_emp', 'B9510003', 'bell.emp@vishakha.com'); c = Client(); c.force_login(emp)
        c.get(reverse('portal:home'))                                   # first visit; the notice below is published afterwards
        ann = Announcement.objects.create(title='Dismiss me', summary='x', category='announcement', approval_status='approved', is_published=True, published_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(c.get(reverse('portal:notification_feed')).json()['unread_count'], 1)
        r = c.post(reverse('portal:notification_read', args=[ann.pk]), HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(r.status_code, 200); self.assertTrue(r.json()['ok'])
        self.assertEqual(c.get(reverse('portal:notification_feed')).json()['unread_count'], 0)
