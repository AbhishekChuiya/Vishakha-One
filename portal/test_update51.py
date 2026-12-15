from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub.models import Resource
from portal.templatetags.vone_ui import hue, policy_icon, _ICONS
from portal.test_batchb import person


class Update51Tests(TestCase):
    def test_policy_icons_exist_and_match(self):
        cases = {'Attendance Policy': 'clock', 'Car Lease Policy': 'car', 'Domestic Travel Policy': 'plane', 'Dress Code Policy': 'shirt',
                 'Employee Insurance': 'medical', 'Leave Policy': 'calendar-check', 'Study Leave Policy': 'cap',
                 'Mobile Device Leasing Policy': 'phone', 'Diversity, Equality and Inclusion': 'scale', 'Whistle Blower Policy': 'megaphone',
                 'POSH-Prevention of Sexual Harassment at Work Place': 'shield', 'Relocation Policy': 'truck', 'Something Else': 'file'}
        for title, icon in cases.items():
            self.assertEqual(policy_icon(title), icon, title)
            self.assertIn(icon, _ICONS)

    def test_every_hue_has_an_avatar_colour(self):
        css = open('static/css/vone_polish.css').read()
        for n in range(1, 7):
            self.assertIn('.award-av.h%d{' % n, css.replace('}.award-av', '}\n.award-av'))
        self.assertTrue(all(1 <= hue(x) <= 6 for x in ('Ankit Patel', 'Bhavesh Prajapati', 'Vipul Parmar')))

    def test_home_shows_company_policies_rail_with_all_policies(self):
        u = person('97000020')
        for i in range(6):
            Resource.objects.create(title=f'Policy {i}', kind='policy', is_published=True, approval_status='approved', published_at=timezone.now(), external_url='https://example.com')
        self.client.force_login(u)
        from portal.models import ConsentRecord, PrivacyNotice
        ConsentRecord.objects.get_or_create(user=u, version=PrivacyNotice.current().version)
        r = self.client.get('/')
        self.assertContains(r, 'Company policies')
        self.assertNotContains(r, 'Recently published policies')
        self.assertContains(r, 'pcard', count=6)

    def test_content_manager_menu_highlights_current_page(self):
        admin = person('97000021', superuser=True)
        self.client.force_login(admin)
        for name, label in (('online_now', 'Who is online'), ('team_access', 'Team access'), ('security', 'Sign-in Security'),
                            ('translations', 'Hindi translation'), ('recognition_admin', 'Rewards')):
            html = self.client.get(reverse('content_manager:' + name)).content.decode()
            on = [seg for seg in html.split('<a class="vx-link ')[1:] if seg.startswith('on')]
            self.assertEqual(len(on), 1, name)
            self.assertIn(label, on[0], name)
