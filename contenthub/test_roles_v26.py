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
        self.assertEqual(roles.role_label(person('r1', roles.HR)), 'HR')
        self.assertEqual(roles.role_label(person('r2', roles.HR, roles.APPROVER_ROLE)), 'HR Approver')
        self.assertEqual(roles.role_label(person('r3', roles.RECEPTION, roles.HR)), 'HR / Reception')
        self.assertEqual(roles.role_label(person('r4', superuser=True)), 'Super Admin')

    def test_header_shows_the_role(self):
        for name, groups, label in (('h1', (roles.HR,), 'HR'), ('h2', (roles.RECEPTION, roles.APPROVER_ROLE), 'Reception Approver')):
            c = Client(); c.force_login(person(name, *groups))
            self.assertContains(c.get('/content-manager/'), f'<small>{label}</small>')
        c = Client(); c.force_login(person('h4', superuser=True))
        self.assertContains(c.get('/content-manager/'), '<small>Super Admin</small>')

    def test_approver_can_edit_a_requesters_content_and_requester_cannot_publish(self):
        req = person('q1', roles.HR); app = person('q2', roles.HR, roles.APPROVER_ROLE)
        a = Announcement.objects.create(title='By requester', category='news', submitted_by=req, approval_status='pending')
        c = Client(); c.force_login(app)
        self.assertEqual(c.get(f'/content-manager/announcements/{a.pk}/edit/').status_code, 200)
        r = c.post(f'/content-manager/announcements/{a.pk}/edit/', {'title': 'Edited by approver', 'category': 'circular', 'priority': 'normal', 'display_order': 0,
                                                                    'save_action': 'publish'})
        a.refresh_from_db()
        self.assertEqual(a.title, 'Edited by approver'); self.assertTrue(a.is_published)
        cr = Client(); cr.force_login(req)
        self.assertEqual(cr.post('/content-manager/announcements/new/', {'title': 'x', 'category': 'circular', 'priority': 'normal', 'display_order': 0, 'save_action': 'publish'}).status_code, 403)

    def test_only_the_super_admin_can_delete(self):
        a = Announcement.objects.create(title='To delete', category='news')
        for name, groups, sup, code in (('d1', (roles.HR,), False, 403), ('d2', (roles.HR, roles.APPROVER_ROLE), False, 403), ('d3', (), True, 302)):
            c = Client(); c.force_login(person(name, *groups, superuser=sup))
            r = c.post(f'/content-manager/announcements/{a.pk}/delete/')
            self.assertEqual(r.status_code, code, name)
            if code == 302:
                self.assertFalse(Announcement.objects.filter(pk=a.pk).exists())

    def test_tidy_groups_moves_members_and_removes_old_groups(self):
        old = {n: Group.objects.create(name=n) for n in ('Content Admin', 'HR Approvers', 'Requester', 'Canteen Managers')}
        u1 = User.objects.create_user('t1', password=PW); u1.groups.add(old['Content Admin'])
        u2 = User.objects.create_user('t2', password=PW); u2.groups.add(old['HR Approvers'])
        u3 = User.objects.create_user('t3', password=PW); u3.groups.add(old['Requester'])
        dry = roles.tidy_groups(apply=False, log=lambda *a: None)
        self.assertTrue(Group.objects.filter(name='Content Admin').exists())                  # a dry run changes nothing
        self.assertIn(('t3', 'Requester'), dry['needs_department'])
        roles.tidy_groups(apply=True, log=lambda *a: None)
        names = lambda u: set(u.groups.values_list('name', flat=True))
        self.assertEqual(names(u1), {'Administration', 'Approver'})
        self.assertEqual(names(u2), {'HR', 'Approver'})
        self.assertEqual(names(u3), set())
        for n in old:
            self.assertFalse(Group.objects.filter(name=n).exists(), n)

    def test_set_cm_role_sets_departments_and_approver(self):
        u = person('s1', roles.RECEPTION)
        extra = Group.objects.create(name='HR-extra'); u.groups.add(extra)
        call_command('set_cm_role', 's1', '--department', 'hr', '--department', 'reception', '--approver', stdout=io.StringIO())
        names = set(u.groups.values_list('name', flat=True))
        self.assertEqual(names & set(roles.ROLE_GROUPS), {roles.HR, roles.RECEPTION, roles.APPROVER_ROLE}); self.assertIn('HR-extra', names)
        call_command('set_cm_role', 's1', '--department', 'none', '--approver', stdout=io.StringIO())
        self.assertEqual(set(u.groups.values_list('name', flat=True)) & set(roles.ROLE_GROUPS), set())    # approver alone is not allowed

    def test_set_cm_role_rejects_unknown_people_and_departments(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command('set_cm_role', 'nobody', '--department', 'hr', stdout=io.StringIO())
        person('s2')
        with self.assertRaises(CommandError):
            call_command('set_cm_role', 's2', '--department', 'canteen', stdout=io.StringIO())


class SaveErrorSummaryTests(TestCase):
    def test_failed_schedule_lists_the_reason_at_the_top(self):
        c = Client(); c.force_login(person('e1', roles.HR, roles.APPROVER_ROLE))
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
        c = Client(); c.force_login(person('e2', roles.HR))
        html = c.post('/content-manager/announcements/new/', {'title': '', 'category': 'circular', 'priority': 'normal', 'display_order': 0, 'save_action': 'draft'}).content.decode()
        self.assertIn('id="cm-errors"', html); self.assertIn('data-goto="id_title"', html)

    def test_clean_form_has_no_summary(self):
        c = Client(); c.force_login(person('e3', roles.HR))
        self.assertNotIn('id="cm-errors"', c.get('/content-manager/announcements/new/').content.decode())
