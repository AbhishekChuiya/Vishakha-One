"""Update 39: who can open what in Content Manager (department matrix), Team access, and Who is online."""
from datetime import timedelta

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub import roles
from contenthub.manager_views import SECTIONS
from portal.models import UserPresence
from portal.test_batchb import person

A, H, R = roles.ADMINISTRATION, roles.HR, roles.RECEPTION


def login(user):
    c = Client(); c.force_login(user); return c


class DepartmentMatrixTests(TestCase):
    def setUp(self):
        cache.clear()

    def expected(self):
        """The user's own table: page -> departments that may open it."""
        everyone = {A, H, R}
        sections = {'announcements': everyone, 'resources': everyone, 'jobs': {H}, 'joiners': {H}, 'events': everyone, 'activities': everyone, 'thoughts': everyone}
        pages = {reverse('content_manager:list', args=[slug]): who for slug, who in sections.items()}
        pages.update({reverse('content_manager:birthdays'): {H}, reverse('content_manager:canteen_menu'): {A},
                      reverse('content_manager:applications'): everyone, reverse('content_manager:recognition_admin'): {H}, reverse('content_manager:feedback'): {H}})
        return pages

    def test_every_page_opens_only_for_the_right_departments(self):
        self.assertEqual(set(SECTIONS), {'announcements', 'resources', 'jobs', 'joiners', 'events', 'activities', 'thoughts'})
        for dept in (A, H, R):
            c = login(person(f'dm_{dept.lower()}', dept))
            for url, who in self.expected().items():
                code = c.get(url).status_code
                self.assertEqual(code == 200, dept in who, f'{dept} -> {url} gave {code}')

    def test_sidebar_only_lists_what_the_department_can_open(self):
        labels = {'Job Openings': {H}, 'New Joiners': {H}, 'Birthdays': {H}, 'Canteen Menu': {A}, 'Rewards &amp; Recognition': {H}, 'Employee Feedback': {H}, 'Applications': {A, H, R}, 'News &amp; Announcements': {A, H, R}}
        for dept in (A, H, R):
            html = login(person(f'sb_{dept.lower()}', dept)).get(reverse('content_manager:dashboard')).content.decode()
            nav = html[html.index('<nav'):html.index('</nav>')]
            for label, who in labels.items():
                self.assertEqual(f'<span class="lbl">{label}</span>' in nav, dept in who, f'{dept}: {label}')
            for admin_only in ('Who is online', 'Team access', 'Usage Reports', 'Send Notification', 'Sign-in Security', 'Hindi translation', 'Privacy'):
                self.assertNotIn(admin_only, nav, f'{dept} must not see {admin_only}')

    def test_super_admin_sees_everything_including_the_admin_tools(self):
        html = login(person('sa1', superuser=True)).get(reverse('content_manager:dashboard')).content.decode()
        nav = html[html.index('<nav'):html.index('</nav>')]
        for label in ('Job Openings', 'Canteen Menu', 'Birthdays', 'Rewards &amp; Recognition', 'Who is online', 'Team access', 'Usage Reports'):
            self.assertIn(label, nav, label)

    def test_approver_only_approves_inside_their_department(self):
        a = login(person('ap_rec', R, roles.APPROVER_ROLE))
        self.assertEqual(a.get(reverse('content_manager:approval_queue') + '?section=jobs').status_code, 404)      # HR section: not theirs
        self.assertEqual(a.get(reverse('content_manager:approval_queue') + '?section=events').status_code, 200)
        lonely = login(person('ap_alone', roles.APPROVER_ROLE))                                                    # approver without a department: nothing
        self.assertEqual(lonely.get(reverse('content_manager:approval_queue')).status_code, 403)

    def test_department_groups_carry_no_stray_permissions(self):
        sync = roles.sync_groups()
        self.assertEqual(sync, [])
        reception = set(Group.objects.get(name=R).permissions.values_list('codename', flat=True))
        for code in ('manage_canteen_menu', 'add_jobopening', 'change_birthday', 'change_award', 'delete_announcement', 'approve_announcement'):
            self.assertNotIn(code, reception, code)


class TeamAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.sa = login(person('ta_super', superuser=True))
        self.url = reverse('content_manager:team_access')
        self.save = reverse('content_manager:team_access_save')

    def test_only_the_super_admin_can_open_or_save(self):
        hr = login(person('ta_hr', H, roles.APPROVER_ROLE)); target = person('ta_t1')
        self.assertEqual(hr.get(self.url).status_code, 403)
        self.assertEqual(hr.post(self.save, {'user_id': target.pk, 'dept': [H]}).status_code, 403)
        self.assertFalse(target.groups.exists())

    def test_page_lists_people_and_finds_new_ones(self):
        person('ta_in', R); person('ta_new')
        html = self.sa.get(self.url).content.decode()
        self.assertIn('ta_in', html); self.assertIn('What each department can manage', html)
        found = self.sa.get(self.url, {'q': 'ta_new'}).content.decode()
        self.assertIn('ta_new', found)

    def test_save_sets_exactly_the_chosen_groups(self):
        u = person('ta_u', R); other = Group.objects.create(name='Policy Editors'); u.groups.add(other)
        self.sa.post(self.save, {'user_id': u.pk, 'dept': [H, A], 'approver': '1'})
        names = set(u.groups.values_list('name', flat=True))
        self.assertEqual(names, {H, A, roles.APPROVER_ROLE, 'Policy Editors'})
        self.sa.post(self.save, {'user_id': u.pk})                                       # nothing ticked = no access, unrelated groups stay
        self.assertEqual(set(u.groups.values_list('name', flat=True)), {'Policy Editors'})

    def test_approver_needs_a_department(self):
        u = person('ta_v')
        self.sa.post(self.save, {'user_id': u.pk, 'approver': '1'})
        self.assertFalse(u.groups.exists())

    def test_a_super_admin_cannot_be_changed_here(self):
        boss = person('ta_boss', superuser=True)
        self.sa.post(self.save, {'user_id': boss.pk, 'dept': [H]})
        self.assertFalse(boss.groups.exists())

    def test_person_gets_access_right_after_being_saved(self):
        u = person('ta_w'); c = login(u)
        self.assertEqual(c.get(reverse('content_manager:list', args=['jobs'])).status_code, 403)
        self.sa.post(self.save, {'user_id': u.pk, 'dept': [H]})
        self.assertEqual(c.get(reverse('content_manager:list', args=['jobs'])).status_code, 200)


class OnlineNowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse('content_manager:online_now')

    def test_only_the_super_admin_sees_who_is_online(self):
        for groups in ((H,), (A, roles.APPROVER_ROLE), ()):
            self.assertEqual(login(person(f'on_{len(groups)}_{groups[0] if groups else "x"}', *groups)).get(self.url).status_code, 403)
        self.assertEqual(Client().get(self.url).status_code, 302)                           # anonymous goes to sign in
        self.assertEqual(login(person('on_super', superuser=True)).get(self.url).status_code, 200)

    def test_opening_a_page_marks_someone_online_and_they_appear_in_the_list(self):
        emp = person('on_emp'); login(emp).get(reverse('portal:home'))
        self.assertTrue(UserPresence.objects.filter(user=emp).exists())
        html = login(person('on_sa', superuser=True)).get(self.url).content.decode()
        self.assertIn('on_emp', html)

    def test_people_who_left_stay_listed_as_offline_with_their_last_active_time(self):
        emp = person('on_gone')
        UserPresence.objects.create(user=emp, last_seen=timezone.now() - timedelta(minutes=10), path='/news/', where='News & Announcements')
        sa = login(person('on_sa2', superuser=True))
        html = sa.get(self.url).content.decode()
        self.assertIn('on_gone', html); self.assertIn('Offline', html); self.assertIn('10 min ago', html)
        self.assertNotIn('on_gone', sa.get(self.url, {'show': 'online'}).content.decode())
        self.assertIn('on_gone', sa.get(self.url, {'show': 'offline'}).content.decode())

    def test_people_who_never_opened_the_portal_are_listed_too(self):
        person('on_never')
        sa = login(person('on_sa4', superuser=True))
        self.assertIn('Not seen yet', sa.get(self.url).content.decode())
        self.assertIn('on_never', sa.get(self.url, {'show': 'never'}).content.decode())

    def test_signing_out_shows_offline_at_once_but_keeps_last_active(self):
        emp = person('on_out'); c = login(emp); c.get(reverse('portal:home'))
        sa = login(person('on_sa5', superuser=True))
        self.assertIn('on_out', sa.get(self.url, {'show': 'online'}).content.decode())
        c.post('/accounts/logout/')
        self.assertNotIn('on_out', sa.get(self.url, {'show': 'online'}).content.decode())
        p = UserPresence.objects.get(user=emp); self.assertTrue(p.signed_out)
        self.assertIn('on_out', sa.get(self.url, {'show': 'offline'}).content.decode())
        login(emp).get(reverse('portal:home'))                                          # signing back in makes them online again
        self.assertIn('on_out', sa.get(self.url, {'show': 'online'}).content.decode())

    def test_search_finds_a_person(self):
        person('on_find_me'); person('on_other')
        html = login(person('on_sa6', superuser=True)).get(self.url, {'q': 'find_me'}).content.decode()
        self.assertIn('on_find_me', html); self.assertNotIn('on_other', html)

    def test_ping_keeps_a_person_online_and_records_where(self):
        emp = person('on_ping'); c = login(emp)
        r = c.post(reverse('portal:presence_ping'), {'p': '/events/'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(UserPresence.objects.get(user=emp).where, 'Events & Activities')
        self.assertEqual(c.get(reverse('portal:presence_ping')).status_code, 405)

    def test_ping_is_refused_for_anonymous_and_after_idle_sign_out(self):
        self.assertEqual(Client().post(reverse('portal:presence_ping')).status_code, 401)
        emp = person('on_idle'); c = login(emp)
        UserPresence.objects.all().delete()
        s = c.session; s['vone_last'] = 1; s.save()                                         # last activity long ago
        self.assertEqual(c.post(reverse('portal:presence_ping')).status_code, 401)
        self.assertFalse(UserPresence.objects.filter(user=emp).exists())

    def test_ping_does_not_extend_the_idle_timer(self):
        emp = person('on_t'); c = login(emp)
        c.get(reverse('portal:home')); before = c.session['vone_last']
        s = c.session; s['vone_last'] = before - 30; s.save()
        c.post(reverse('portal:presence_ping'))
        self.assertEqual(c.session['vone_last'], before - 30)

    def test_the_partial_refresh_returns_rows_only(self):
        login(person('on_p')).get(reverse('portal:home'))
        r = login(person('on_sa3', superuser=True)).get(self.url + '?partial=1')
        self.assertNotIn('<html', r.content.decode()); self.assertIn('on_p', r.content.decode())

    def test_pages_ship_the_presence_ping_script(self):
        js = open('static/js/vone_ui.js', encoding='utf8').read()
        self.assertIn('/presence/ping/', js)
