"""Every request -> approval workflow, for every Content Manager section.

author (Content Authors group)   : saves drafts, submits for approval, cannot publish
approver (Content Approvers)     : sees the queue, approves or asks for changes, can archive
employee                         : sees content only after approval
"""
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub import roles
from contenthub.manager_views import SECTIONS
from contenthub.models import ContentNotification

User = get_user_model()
PW = "Workflow-Test-Pass-9921-x"
TODAY = timezone.localdate().isoformat()
FUTURE = (timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M')

SECTION_DATA = {
    'announcements': dict(title='WF announcement', category='circular', priority='normal', display_order=0),
    'resources': dict(title='WF resource', kind='document', external_url='https://example.com/wf', display_order=0),
    'jobs': dict(title='WF job', department='HR', location='Ahmedabad', employment_type='Full-time', display_order=0),
    'joiners': dict(employee_name='WF Joiner', designation='Analyst', department='Finance', location='Mumbai',
                    joining_date=TODAY, title='WF Joiner', display_order=0),
    'events': dict(title='WF event', starts_at=FUTURE, location='Hall', display_order=0, recurrence='none',
                   remind_before_minutes=60, remind_audience='registered'),
    'thoughts': dict(title='WF thought', show_on=TODAY, display_order=0),
    'activities': dict(title='WF poll', kind='poll', results_visibility='after_vote', display_order=0,
                       **{'q-TOTAL_FORMS': 1, 'q-INITIAL_FORMS': 0, 'q-MIN_NUM_FORMS': 0, 'q-MAX_NUM_FORMS': 1000,
                          'q-0-text': 'Best day?', 'q-0-qtype': 'choice', 'q-0-required': 'on', 'q-0-order': 0,
                          'q-0-options_text': 'Monday\nFriday', 'q-0-correct': ''}),
}


def make_user(name, *group_names):
    u = User.objects.create_user(name, password=PW, email=f'{name}@vishakha.com')
    for g in group_names:
        u.groups.add(Group.objects.get(name=g))
    return u


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        roles.sync_groups()

    def setUp(self):
        self.author = make_user('wf_author', 'Content Authors')
        self.approver = make_user('wf_approver', 'Content Approvers')
        self.a = Client(); self.a.force_login(self.author)
        self.p = Client(); self.p.force_login(self.approver)

    def test_every_section_is_covered(self):
        self.assertEqual(set(SECTIONS), set(SECTION_DATA), 'add the new section to SECTION_DATA so its workflow is tested')

    def _each(self):
        for slug, config in SECTIONS.items():
            if slug in SECTION_DATA:
                yield slug, config['model'], dict(SECTION_DATA[slug])

    def test_full_request_and_approval_lifecycle_for_every_section(self):
        for slug, model, data in self._each():
            with self.subTest(section=slug), mock.patch('portal.push.send_to_users') as push:
                new_url = reverse('content_manager:new', args=[slug])
                # 1. author saves a draft: employees see nothing
                r = self.a.post(new_url, {**data, 'save_action': 'draft'})
                self.assertEqual(r.status_code, 302, f'{slug}: draft save failed: {getattr(r, "context", None) and r.context["form"].errors}')
                rec = model.objects.latest('pk')
                self.assertEqual(rec.approval_status, 'draft')
                self.assertFalse(model.objects.visible().filter(pk=rec.pk).exists())
                # 2. author submits for approval -> approver is told and sees it in the queue
                edit_url = reverse('content_manager:edit', args=[slug, rec.pk])
                r = self.a.post(edit_url, {**data, 'save_action': 'submit'})
                self.assertEqual(r.status_code, 302, f'{slug}: submit failed')
                rec.refresh_from_db(); self.assertEqual(rec.approval_status, 'pending')
                self.assertEqual(rec.submitted_by, self.author)
                self.assertTrue(ContentNotification.objects.filter(recipient=self.approver, section=slug, object_id=rec.pk, kind='pending').exists())
                self.assertFalse(ContentNotification.objects.filter(recipient=self.author, section=slug, object_id=rec.pk, kind='pending').exists())
                self.assertTrue(any(c.args[0] == [self.approver] for c in push.call_args_list), 'approver should get a push')
                queue = self.p.get(reverse('content_manager:approval_queue') + f'?section={slug}&status=pending').content.decode()
                self.assertIn(data['title'], queue, f'{slug}: pending item missing from the approval queue')
                self.assertEqual(self.a.get(reverse('content_manager:approval_queue')).status_code, 403)
                self.assertFalse(model.objects.visible().filter(pk=rec.pk).exists())
                # 3. an author can never publish or approve
                self.assertEqual(self.a.post(new_url, {**data, 'save_action': 'publish'}).status_code, 403)
                self.assertEqual(self.a.post(reverse('content_manager:publish', args=[slug, rec.pk])).status_code, 403)
                self.assertEqual(self.a.post(reverse('content_manager:review', args=[slug, rec.pk]), {'decision': 'approve'}).status_code, 403)
                self.assertEqual(self.a.post(reverse('content_manager:archive', args=[slug, rec.pk])).status_code, 403)
                # 4. approver asks for changes (a note is required)
                review = reverse('content_manager:review', args=[slug, rec.pk])
                self.p.post(review, {'decision': 'reject', 'review_note': ''})
                rec.refresh_from_db(); self.assertEqual(rec.approval_status, 'pending')
                self.p.post(review, {'decision': 'reject', 'review_note': 'Please fix the wording'})
                rec.refresh_from_db(); self.assertEqual(rec.approval_status, 'rejected')
                note = ContentNotification.objects.get(recipient=self.author, section=slug, object_id=rec.pk, kind='changes')
                self.assertIn('Please fix', note.message + rec.review_note)
                self.assertFalse(model.objects.visible().filter(pk=rec.pk).exists())
                # 5. author fixes and resubmits -> approver is told again
                self.a.post(edit_url, {**data, 'save_action': 'submit'})
                rec.refresh_from_db(); self.assertEqual(rec.approval_status, 'pending')
                self.assertTrue(ContentNotification.objects.filter(recipient=self.approver, object_id=rec.pk, section=slug, kind='resubmitted').exists())
                # 6. approver approves -> live for employees, author is told
                self.p.post(review, {'decision': 'approve'})
                rec.refresh_from_db()
                self.assertEqual((rec.approval_status, rec.is_published), ('approved', True))
                self.assertTrue(ContentNotification.objects.filter(recipient=self.author, section=slug, object_id=rec.pk, kind='approved').exists())
                self.assertTrue(model.objects.visible().filter(pk=rec.pk).exists(), f'{slug}: approved item not visible to employees')
                # 7. approver archives it -> gone from employees
                self.p.post(reverse('content_manager:archive', args=[slug, rec.pk]))
                self.assertFalse(model.objects.visible().filter(pk=rec.pk).exists())

    def test_approvers_cannot_submit_and_can_publish_directly_for_every_section(self):
        for slug, model, data in self._each():
            with self.subTest(section=slug):
                new_url = reverse('content_manager:new', args=[slug])
                self.assertEqual(self.p.post(new_url, {**data, 'save_action': 'submit'}).status_code, 403)
                r = self.p.post(new_url, {**data, 'save_action': 'publish'})
                self.assertEqual(r.status_code, 302, f'{slug}: direct publish failed')
                self.assertTrue(model.objects.visible().filter(pk=model.objects.latest('pk').pk).exists())

    def test_scheduled_publishing_for_every_section(self):
        for slug, model, data in self._each():
            with self.subTest(section=slug):
                r = self.p.post(reverse('content_manager:new', args=[slug]), {**data, 'save_action': 'schedule', 'published_at': FUTURE})
                self.assertEqual(r.status_code, 302, f'{slug}: schedule failed')
                rec = model.objects.latest('pk')
                self.assertTrue(rec.is_published and rec.published_at > timezone.now())
                self.assertFalse(model.objects.visible().filter(pk=rec.pk).exists())          # not yet
                model.objects.filter(pk=rec.pk).update(published_at=timezone.now() - timedelta(minutes=1))
                self.assertTrue(model.objects.visible().filter(pk=rec.pk).exists())            # its time has come

    def test_people_in_the_wrong_group_see_nothing_they_should_not(self):
        outsider = make_user('wf_nobody')
        c = Client(); c.force_login(outsider)
        for slug in SECTIONS:
            self.assertEqual(c.get(reverse('content_manager:list', args=[slug])).status_code, 403, slug)
        self.assertEqual(c.get(reverse('content_manager:approval_queue')).status_code, 403)

    def test_a_person_with_only_old_permissions_is_fixed_by_the_group_sync(self):
        """The Thought of the Day bug: people given permissions one by one never received the new approve permission."""
        from django.contrib.auth.models import Permission
        old_admin = User.objects.create_user('wf_old_admin', password=PW)
        old_admin.user_permissions.add(*Permission.objects.filter(codename__in=[
            'view_dailythought', 'add_dailythought', 'change_dailythought', 'approve_announcement']))
        c = Client(); c.force_login(old_admin)
        self.assertEqual(c.get(reverse('content_manager:approval_queue') + '?section=thoughts').status_code, 404)   # cannot approve thoughts yet
        from django.core.management import call_command
        import io
        call_command('make_content_admin', 'wf_old_admin', stdout=io.StringIO())
        c = Client(); c.force_login(User.objects.get(username='wf_old_admin'))
        self.assertEqual(c.get(reverse('content_manager:approval_queue') + '?section=thoughts').status_code, 200)

    def test_group_sync_runs_without_error_and_creates_the_expected_groups(self):
        self.assertEqual(roles.sync_groups(), [])
        for name in ('Content Authors', 'Content Approvers', 'Canteen Managers', 'Site Settings Managers', 'Content Administrators'):
            self.assertTrue(Group.objects.filter(name=name).exists(), name)
