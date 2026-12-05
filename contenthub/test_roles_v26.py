"""Requester / Approver / Admin / Super Admin."""
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import Client, TestCase
from django.utils import timezone

from contenthub import roles
from contenthub.models import Announcement
from employees.models import EmployeeProfile

User = get_user_model()
PW = 'pw-roles-12345-x'


def person(username, *groups, superuser=False):
    u = User.objects.create_user(username, password=PW, email=f'{username}@vishakha.com')
    if superuser:
        u.is_superuser = True; u.is_staff = True; u.save()
    EmployeeProfile.objects.create(user=u, employee_id=username, company_email=f'{username}@vishakha.com')
    roles.sync_groups()
    for g in groups:
        u.groups.add(Group.objects.get(name=g))
    return u


class RoleTests(TestCase):
    def test_role_labels(self):
        self.assertEqual(roles.role_label(person('r1', roles.REQUESTER)), 'Requester')
        self.assertEqual(roles.role_label(person('r2', roles.APPROVER_ROLE)), 'Approver')
        self.assertEqual(roles.role_label(person('r3', roles.ADMIN_ROLE)), 'Admin')
        self.assertEqual(roles.role_label(person('r4', superuser=True)), 'Super Admin')

    def test_header_shows_the_role(self):
        for name, group, label in (('h1', roles.REQUESTER, 'Requester'), ('h2', roles.APPROVER_ROLE, 'Approver'), ('h3', roles.ADMIN_ROLE, 'Admin')):
            c = Client(); c.force_login(person(name, group))
            self.assertContains(c.get('/content-manager/'), f'<small>{label}</small>')
        c = Client(); c.force_login(person('h4', superuser=True))
        self.assertContains(c.get('/content-manager/'), '<small>Super Admin</small>')

    def test_approver_can_edit_a_requesters_content_and_requester_cannot_publish(self):
        req = person('q1', roles.REQUESTER); app = person('q2', roles.APPROVER_ROLE)
        a = Announcement.objects.create(title='By requester', category='news', submitted_by=req, approval_status='pending')
        c = Client(); c.force_login(app)
        self.assertEqual(c.get(f'/content-manager/announcements/{a.pk}/edit/').status_code, 200)
        r = c.post(f'/content-manager/announcements/{a.pk}/edit/', {'title': 'Edited by approver', 'category': 'circular', 'priority': 'normal', 'display_order': 0,
                                                                    'save_action': 'publish'})
        a.refresh_from_db()
        self.assertEqual(a.title, 'Edited by approver'); self.assertTrue(a.is_published)
        cr = Client(); cr.force_login(req)
        self.assertEqual(cr.post('/content-manager/announcements/new/', {'title': 'x', 'category': 'circular', 'priority': 'normal', 'display_order': 0, 'save_action': 'publish'}).status_code, 403)

    def test_only_admin_can_delete(self):
        a = Announcement.objects.create(title='To delete', category='news')
        for name, g, code in (('d1', roles.REQUESTER, 403), ('d2', roles.APPROVER_ROLE, 403), ('d3', roles.ADMIN_ROLE, 302)):
            c = Client(); c.force_login(person(name, g))
            r = c.post(f'/content-manager/announcements/{a.pk}/delete/')
            self.assertEqual(r.status_code, code, name)
            if code == 302:
                self.assertFalse(Announcement.objects.filter(pk=a.pk).exists())

    def test_legacy_groups_are_renamed_and_keep_their_members(self):
        for g in (roles.REQUESTER, roles.APPROVER_ROLE, roles.ADMIN_ROLE):
            Group.objects.filter(name=g).delete()
        old = Group.objects.create(name='Content Approvers')
        u = User.objects.create_user('legacy1', password=PW); u.groups.add(old)
        roles.sync_groups()
        self.assertFalse(Group.objects.filter(name='Content Approvers').exists())
        self.assertIn(roles.APPROVER_ROLE, u.groups.values_list('name', flat=True))
        self.assertTrue(Group.objects.get(name=roles.APPROVER_ROLE).permissions.filter(codename='approve_announcement').exists())

    def test_set_cm_role_gives_exactly_one_role(self):
        u = person('s1', roles.REQUESTER)
        hr = Group.objects.create(name='HR-extra'); u.groups.add(hr)
        call_command('set_cm_role', 's1', 'approver', stdout=io.StringIO())
        names = set(u.groups.values_list('name', flat=True))
        self.assertEqual(names & set(roles.ROLE_GROUPS), {roles.APPROVER_ROLE}); self.assertIn('HR-extra', names)
        call_command('set_cm_role', 's1', 'admin', stdout=io.StringIO())
        self.assertEqual(set(u.groups.values_list('name', flat=True)) & set(roles.ROLE_GROUPS), {roles.ADMIN_ROLE})
        call_command('set_cm_role', 's1', 'none', stdout=io.StringIO())
        self.assertEqual(set(u.groups.values_list('name', flat=True)) & set(roles.ROLE_GROUPS), set())

    def test_set_cm_role_rejects_unknown_people(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command('set_cm_role', 'nobody', 'admin', stdout=io.StringIO())


class SaveErrorSummaryTests(TestCase):
    def test_failed_schedule_lists_the_reason_at_the_top(self):
        c = Client(); c.force_login(person('e1', roles.APPROVER_ROLE))
        past = (timezone.now() - timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
        r = c.post('/content-manager/announcements/new/', {'title': 'Plan', 'category': 'circular', 'priority': 'normal', 'display_order': 0,
                                                           'published_at': past, 'save_action': 'schedule'})
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('id="cm-errors"', html)
        summary = html[html.index('id="cm-errors"'):html.index('</section>', html.index('id="cm-errors"'))]
        self.assertIn('Nothing was saved', summary)
        self.assertIn('To schedule, choose a future date and time', summary)
        self.assertIn('data-goto="id_published_at"', summary)
        self.assertLess(html.index('id="cm-errors"'), html.index('class="cm-editor"'))      # above the form, not hidden in Advanced options
        self.assertEqual(Announcement.objects.filter(title='Plan').count(), 0)

    def test_missing_required_field_is_listed_too(self):
        c = Client(); c.force_login(person('e2', roles.REQUESTER))
        html = c.post('/content-manager/announcements/new/', {'title': '', 'category': 'circular', 'priority': 'normal', 'display_order': 0, 'save_action': 'draft'}).content.decode()
        self.assertIn('id="cm-errors"', html); self.assertIn('data-goto="id_title"', html)

    def test_clean_form_has_no_summary(self):
        c = Client(); c.force_login(person('e3', roles.REQUESTER))
        self.assertNotIn('id="cm-errors"', c.get('/content-manager/announcements/new/').content.decode())
