"""Update 28: Rewards & Recognition (admin adds cards, employees view them)."""
import io

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image

from portal.models import Award, AwardLike
from portal.test_batchb import person

User = get_user_model()


def png(size=(20, 20)):
    b = io.BytesIO(); Image.new('RGB', size, 'red').save(b, 'PNG'); return SimpleUploadedFile('p.png', b.getvalue(), 'image/png')


class EmployeeViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.emp = person('92000001')
        self.c = Client(); self.c.force_login(self.emp)
        self.a = Award.objects.create(person_name='Gajendra Patel', designation='Shift In-charge', department='Quality Control',
                                      category='Spot Reward', description='Caught a delamination issue early.')
        self.b = Award.objects.create(person_name='Chintan Sanghavi', category='Kaizen Star')
        self.h = Award.objects.create(person_name='Hidden Person', is_published=False)

    def test_login_required(self):
        self.assertEqual(Client().get(reverse('portal:recognition')).status_code, 302)

    def test_wall_shows_cards_not_hidden(self):
        r = self.c.get(reverse('portal:recognition'))
        self.assertContains(r, 'Gajendra Patel'); self.assertContains(r, 'Shift In-charge'); self.assertContains(r, 'Caught a delamination')
        self.assertContains(r, 'Chintan Sanghavi'); self.assertNotContains(r, 'Hidden Person')

    def test_optional_fields_may_be_empty(self):
        r = self.c.get(reverse('portal:recognition'))
        self.assertEqual(r.status_code, 200)

    def test_category_filter(self):
        r = self.c.get('/recognition/?category=Spot+Reward')
        self.assertContains(r, 'Gajendra'); self.assertNotContains(r, 'Chintan')

    def test_employees_cannot_post_anything(self):
        self.assertEqual(self.c.post('/recognition/', {'person_name': 'x'}).status_code, 200)
        self.assertEqual(Award.objects.count(), 3)

    def test_home_shows_latest(self):
        self.assertContains(self.c.get('/'), 'Gajendra Patel')

    def test_home_hides_section_when_empty(self):
        Award.objects.all().delete()
        self.assertNotContains(self.c.get('/'), 'h-kudos')

    def test_like_toggle_and_count(self):
        url = reverse('portal:recognition_like', args=[self.a.pk])
        self.assertEqual(self.c.get(url).status_code, 405)
        j = self.c.post(url).json(); self.assertEqual((j['liked'], j['count']), (True, 1))
        self.assertContains(self.c.get(reverse('portal:recognition')), 'aria-pressed="true"')
        j = self.c.post(url).json(); self.assertEqual((j['liked'], j['count']), (False, 0))
        self.assertEqual(AwardLike.objects.count(), 0)

    def test_cannot_like_hidden_card(self):
        self.assertEqual(self.c.post(reverse('portal:recognition_like', args=[self.h.pk])).status_code, 404)

    def test_login_required_to_like(self):
        self.assertEqual(Client().post(reverse('portal:recognition_like', args=[self.a.pk])).status_code, 302)

    def test_delta4_is_in_the_directory(self):
        from portal.models import CompanyApplication
        d = CompanyApplication.objects.get(name='Delta 4')
        self.assertEqual(d.url, 'https://vishakha.deltafour.co/'); self.assertTrue(d.is_active)

    def test_hindi_page_renders(self):
        self.assertEqual(self.c.get('/recognition/', HTTP_ACCEPT_LANGUAGE='hi').status_code, 200)


class AdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.adm = person('92100001', superuser=True)
        self.emp = person('92100002')
        self.a = Client(); self.a.force_login(self.adm)
        self.e = Client(); self.e.force_login(self.emp)

    def test_add_with_only_name(self):
        r = self.a.post(reverse('content_manager:recognition_add'), {'person_name': 'Only Name', 'is_published': 'on'})
        self.assertRedirects(r, reverse('content_manager:recognition_admin'))
        x = Award.objects.get(); self.assertEqual(x.created_by, self.adm); self.assertFalse(x.image)

    def test_add_with_everything_and_image(self):
        self.a.post(reverse('content_manager:recognition_add'), {'person_name': 'Full', 'designation': 'AGM', 'department': 'Sales', 'category': 'Kaizen',
                    'description': 'Won an order.', 'is_published': 'on', 'image': png()})
        x = Award.objects.get(); self.assertTrue(x.image.name.startswith('content/recognition/')); x.image.delete(save=False)

    def test_name_required(self):
        r = self.a.post(reverse('content_manager:recognition_add'), {'designation': 'x'})
        self.assertContains(r, 'Not saved'); self.assertEqual(Award.objects.count(), 0)

    def test_big_or_fake_image_refused(self):
        r = self.a.post(reverse('content_manager:recognition_add'), {'person_name': 'X', 'image': SimpleUploadedFile('a.png', b'notanimage', 'image/png')})
        self.assertContains(r, 'Not saved'); self.assertEqual(Award.objects.count(), 0)
        import contenthub.admin_tools as t
        big = png(); big.size = t.MAX_AWARD_IMAGE + 1
        f = t.AwardForm({'person_name': 'X'}, {'image': big}); f.is_valid()
        self.assertIn('larger than 5 MB', str(f.errors))

    def test_edit_hide_show_delete(self):
        x = Award.objects.create(person_name='Edit Me')
        self.a.post(reverse('content_manager:recognition_edit', args=[x.pk]), {'person_name': 'Edited', 'is_published': 'on'})
        x.refresh_from_db(); self.assertEqual(x.person_name, 'Edited')
        self.a.post(reverse('content_manager:recognition_toggle', args=[x.pk])); x.refresh_from_db(); self.assertFalse(x.is_published)
        self.assertNotContains(self.e.get('/recognition/'), 'Edited')
        self.a.post(reverse('content_manager:recognition_toggle', args=[x.pk])); x.refresh_from_db(); self.assertTrue(x.is_published)
        self.a.post(reverse('content_manager:recognition_delete', args=[x.pk])); self.assertEqual(Award.objects.count(), 0)

    def test_list_and_search(self):
        Award.objects.create(person_name='Alpha One', department='Sales'); Award.objects.create(person_name='Beta Two')
        r = self.a.get(reverse('content_manager:recognition_admin') + '?q=alpha')
        self.assertContains(r, 'Alpha One'); self.assertNotContains(r, 'Beta Two')

    def test_non_admin_blocked_everywhere(self):
        x = Award.objects.create(person_name='Keep Me')
        for name, args in [('recognition_admin', []), ('recognition_add', []), ('recognition_edit', [x.pk])]:
            self.assertNotEqual(self.e.get(reverse('content_manager:' + name, args=args)).status_code, 200)
        self.e.post(reverse('content_manager:recognition_add'), {'person_name': 'Sneaky'})
        self.e.post(reverse('content_manager:recognition_toggle', args=[x.pk])); self.e.post(reverse('content_manager:recognition_delete', args=[x.pk]))
        x.refresh_from_db(); self.assertTrue(x.is_published); self.assertEqual(Award.objects.count(), 1)
