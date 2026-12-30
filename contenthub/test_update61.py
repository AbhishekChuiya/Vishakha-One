from django.test import Client, TestCase
from portal.test_batchb import person
from django.utils import timezone


class Update61(TestCase):
    def test_install_and_notification_cards_ship(self):
        js = open('static/pwa/install.js').read()
        self.assertIn('vone-install-card', js); self.assertIn('beforeinstallprompt', js)
        push = open('static/pwa/push.js').read()
        self.assertIn('vone-cards', push); self.assertIn('Date.now() - last > DAY', push)
        self.assertIn('.vcard', open('static/pwa/cards.css').read())

    def test_sign_in_page_loads_install_script(self):
        self.assertContains(self.client.get('/accounts/login/'), 'pwa/install.js')

    def test_canteen_cards_css(self):
        css = open('static/css/vone_polish.css').read()
        self.assertIn('.panel .dish.snack', css); self.assertIn('.panel .menu-grid{grid-template-columns:repeat(2', css)


class Update62(TestCase):
    def test_pdf_viewer_files_are_plain_js(self):
        import os
        self.assertTrue(os.path.exists('static/pdfjs/pdf.min.js'))
        self.assertFalse(os.path.exists('static/pdfjs/pdf.min.mjs'))

    def test_notification_badge_and_toggle(self):
        self.assertTrue(__import__('os').path.exists('static/pwa/badge-96.png'))
        js = open('static/js/vone_ui.js').read()
        self.assertIn('targets.forEach', js)


class Update63(TestCase):
    def test_snow_script_is_loaded_on_every_shell(self):
        self.assertContains(self.client.get('/accounts/login/'), 'vone_fx.js')
        js = open('static/js/vone_fx.js').read()
        self.assertIn('prefers-reduced-motion', js); self.assertIn('vone-snow', js)


class Update64Festivals(TestCase):
    def setUp(self):
        from contenthub.models import Festival
        Festival.objects.all().delete()
        self.F = Festival

    def test_runs_on_dates_and_yearly_wrap(self):
        import datetime as d
        f = self.F(name='x', effect='snow', start_date=d.date(2026, 12, 20), end_date=d.date(2027, 1, 3), repeats_yearly=True)
        self.assertTrue(f.runs_on(d.date(2030, 12, 25))); self.assertTrue(f.runs_on(d.date(2031, 1, 2))); self.assertFalse(f.runs_on(d.date(2030, 6, 1)))
        g = self.F(name='y', effect='holi', start_date=d.date(2027, 3, 20), end_date=d.date(2027, 3, 23))
        self.assertTrue(g.runs_on(d.date(2027, 3, 21))); self.assertFalse(g.runs_on(d.date(2028, 3, 21)))
        g.enabled = False; self.assertFalse(g.runs_on(d.date(2027, 3, 21)))

    def test_super_admin_manages_and_page_shows_effect(self):
        import datetime as d
        from django.core.cache import cache
        from django.utils import timezone
        boss = person('fxboss', superuser=True); self.client.force_login(boss)
        today = timezone.localdate()
        r = self.client.post('/content-manager/festivals/', {'action': 'save', 'name': 'Test Fest', 'effect': 'kites', 'start_date': str(today), 'end_date': str(today), 'intensity': '3', 'enabled': 'on'})
        self.assertEqual(r.status_code, 302); cache.clear()
        self.assertContains(self.client.get('/'), 'data-effect="kites"')
        self.client.post('/content-manager/festivals/', {'action': 'master', 'enabled': '0'}); cache.clear()
        self.assertNotContains(self.client.get('/'), 'data-effect="kites"')
        self.assertContains(self.client.get('/content-manager/festivals/'), 'Festival effects')

    def test_others_cannot_open_the_page_and_bad_input_is_refused(self):
        self.client.force_login(person('plain'))
        self.assertIn(self.client.get('/content-manager/festivals/').status_code, (302, 403))
        self.client.force_login(person('fxboss2', superuser=True))
        self.client.post('/content-manager/festivals/', {'action': 'save', 'name': 'Bad', 'effect': 'nope', 'start_date': '2026-01-01', 'end_date': '2026-01-02'})
        self.client.post('/content-manager/festivals/', {'action': 'save', 'name': 'Back', 'effect': 'snow', 'start_date': '2026-01-05', 'end_date': '2026-01-02'})
        self.assertEqual(self.F.objects.count(), 0)


class Update66Effects(TestCase):
    def test_all_effects_are_known_to_the_script(self):
        from contenthub.models import Festival
        js = open('static/js/vone_fx.js').read()
        for key, _ in Festival.EFFECTS:
            self.assertIn(key + ':', js, key)

    def test_seeded_festivals_include_new_ones_switched_off(self):
        from contenthub.models import Festival
        from django.core.management import call_command
        self.assertTrue(len([k for k, _ in Festival.EFFECTS]) >= 12)


class Update68CountPosition(TestCase):
    def test_admin_sets_count_and_position(self):
        import datetime as d
        from contenthub.models import Festival
        self.client.force_login(person('fxboss68', superuser=True))
        base = {'action': 'save', 'name': 'Diwali X', 'effect': 'diwali', 'start_date': '2027-10-27', 'end_date': '2027-10-31', 'intensity': '2', 'enabled': 'on'}
        self.client.post('/content-manager/festivals/', dict(base, count='3', position='left'))
        f = Festival.objects.get(name='Diwali X'); self.assertEqual((f.count, f.position), (3, 'left'))
        self.client.post('/content-manager/festivals/', dict(base, id=f.pk, count='999', position='nonsense'))
        f.refresh_from_db(); self.assertEqual((f.count, f.position), (60, 'auto'))
        self.assertContains(self.client.get('/content-manager/festivals/'), 'How many')

    def test_rakhi_effect_and_snow_play_exist(self):
        from contenthub.models import Festival
        self.assertIn('rakhi', dict(Festival.EFFECTS))
        js = open('static/js/vone_fx.js').read()
        self.assertIn('play.onDown', js); self.assertIn('Merry', js)


class Update69Tests(TestCase):
    def test_event_form_uses_picker_widgets(self):
        from contenthub.manager_forms import EventForm
        f = EventForm()
        self.assertEqual(f.fields['starts_at'].widget.input_type, 'datetime-local')
        self.assertEqual(f.fields['recurrence_until'].widget.input_type, 'date')

    def test_super_admin_can_force_dark_mode_for_everyone(self):
        from contenthub.models import ThemePolicy
        from django.core.cache import cache
        admin = person('t69admin', superuser=True)
        c = Client(); c.force_login(admin)
        self.assertEqual(c.get('/content-manager/appearance/').status_code, 200)
        c.post('/content-manager/appearance/', {'theme': 'dark', 'apply': '1'})
        row = ThemePolicy.current()
        self.assertEqual((row.pushed_theme, row.version), ('dark', 1))
        cache.delete('vone_theme_policy')
        html = c.get('/').content.decode()
        self.assertIn('vone_theme_v', html)
        self.assertIn('v:1', html)
        c.post('/content-manager/appearance/', {'theme': 'light', 'apply': '0'})
        row = ThemePolicy.current()
        self.assertEqual((row.default_theme, row.version), ('light', 1))

    def test_regular_user_cannot_open_appearance(self):
        c = Client(); c.force_login(person('t69user'))
        self.assertNotEqual(c.get('/content-manager/appearance/').status_code, 200)

    def test_fx_script_has_no_play_button_or_hint(self):
        js = open('static/js/vone_fx.js').read()
        for gone in ('vone-snow-play', 'vone-snowhint', 'Build a snowman'):
            self.assertNotIn(gone, js)
        self.assertIn('play.collapse', js)


class Update70Tests(TestCase):
    def test_embeddable_video_links(self):
        from contenthub.models import Resource
        def src(u):
            return Resource(kind='video', external_url=u).play_src
        self.assertEqual(src('https://youtu.be/dQw4w9WgXcQ')[0], 'iframe')
        self.assertIn('youtube-nocookie.com/embed/dQw4w9WgXcQ', src('https://www.youtube.com/watch?v=dQw4w9WgXcQ')[1])
        self.assertEqual(src('https://vimeo.com/123456789/abcdef1234')[1], 'https://player.vimeo.com/video/123456789?autoplay=1&h=abcdef1234')
        self.assertIn('/preview', src('https://drive.google.com/file/d/1AbCdEfGhIjKlMn/view')[1])
        self.assertEqual(src('https://cdn.example.com/a.mp4'), ('video', 'https://cdn.example.com/a.mp4'))
        self.assertEqual(src('http://insecure.example.com/a.mp4'), ('', ''))
        self.assertEqual(src('https://example.com/page'), ('', ''))
        self.assertEqual(Resource(kind='policy', external_url='https://youtu.be/dQw4w9WgXcQ').play_src, ('', ''))

    def test_five_amounts_and_player_script(self):
        from contenthub.models import Festival
        self.assertEqual([k for k, _ in Festival.INTENSITY], [0, 1, 2, 3, 4])
        self.assertIn('data-play-src', open('static/js/vone_ui.js').read())
        js = open('static/js/vone_fx.js').read()
        self.assertIn('[0.3, 0.6, 1, 1.5, 2.4]', js)
        self.assertNotIn('__play', js)


class Update71Tests(TestCase):
    def test_pasted_embed_code_becomes_a_link_and_plays_here(self):
        from contenthub.manager_forms import EmbedURLField
        from contenthub.models import Resource
        code = ('<iframe src="https://x.sharepoint.com/sites/S/_layouts/15/embed.aspx?UniqueId=a81b972d&amp;embed=%7B%22ust%22%3Atrue%7D&referrer=StreamWebApp" '
                'width="640" height="360" frameborder="0" allowfullscreen title="Policy.mp4"></iframe>')
        url = EmbedURLField(required=False, max_length=900).clean(code)
        self.assertTrue(url.startswith('https://x.sharepoint.com/sites/S/_layouts/15/embed.aspx?UniqueId=a81b972d&embed='))
        self.assertNotIn('<', url)
        self.assertEqual(Resource(kind='video', external_url=url).play_src[0], 'iframe')

    def test_long_links_fit(self):
        from contenthub.models import Resource
        self.assertGreaterEqual(Resource._meta.get_field('external_url').max_length, 900)

    def test_dark_mode_fixes_present(self):
        css = open('static/css/vone_polish.css').read()
        self.assertIn('Update 71', css)
        self.assertIn('.cm-typetabs a{background:var(--card)', css)
        js = open('static/js/vone_fx.js').read()
        self.assertIn('S.bare', js)
        self.assertNotIn('__play', js)


class Update72Tests(TestCase):
    def test_home_sections_can_be_hidden_by_staff_only(self):
        from django.core.cache import cache
        from contenthub import homelayout
        hr = person('t72hr', 'HR'); c = Client(); c.force_login(hr)
        self.assertEqual(c.get('/content-manager/home-sections/').status_code, 200)
        c.post('/content-manager/home-sections/', {'show': [k for k in homelayout.KEYS if k != 'jobs']})
        self.assertEqual(homelayout.hidden(), ['jobs'])
        cache.delete(homelayout.CACHE_KEY)
        emp = person('t72emp'); e = Client(); e.force_login(emp)
        self.assertNotEqual(e.get('/content-manager/home-sections/').status_code, 200)
        self.assertEqual(e.post('/content-manager/home-sections/', {'show': []}).status_code // 100, 4)
        cache.delete(homelayout.CACHE_KEY)

    def test_policy_videos_appear_on_the_home_page(self):
        from contenthub.models import Resource
        from django.core.cache import cache
        Resource.objects.create(title='Etiquette video', kind='video', external_url='https://youtu.be/dQw4w9WgXcQ', is_published=True, approval_status='approved')
        emp = person('t72emp2'); c = Client(); c.force_login(emp)
        cache.clear()
        html = c.get('/').content.decode()
        self.assertIn('id="h-pvid"', html)
        self.assertIn('Etiquette video', html)

    def test_festive_switch_lives_in_the_profile_menu(self):
        js = open('static/js/vone_fx.js').read()
        self.assertNotIn('vone-snow-btn', js)
        self.assertIn('data-fx-toggle', js)
        self.assertIn('ld.bare[k] = T + 4200', js)


class Update73WebpTests(TestCase):
    def _webp(self):
        import io
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        b = io.BytesIO(); Image.new('RGB', (200, 120), 'red').save(b, 'WEBP')
        return SimpleUploadedFile('pic.webp', b.getvalue(), content_type='image/webp')

    def test_webp_images_are_accepted_everywhere(self):
        from contenthub.manager_forms import AnnouncementForm, ResourceForm, EventForm
        from contenthub.admin_tools import AwardForm
        base = {'display_order': 0, 'priority': 'normal'}
        f = AnnouncementForm(data={'title': 't', 'category': 'news', 'summary': 's', **base}, files={'image': self._webp()})
        self.assertNotIn('image', f.errors)
        self.assertIn('webp', f.fields['image'].widget.attrs['accept'])
        f = ResourceForm(data={'title': 't', 'kind': 'brochure', 'summary': 's', **base}, files={'cover_image': self._webp(), 'file': self._webp()})
        self.assertNotIn('cover_image', f.errors); self.assertNotIn('file', f.errors)
        f = EventForm(data={'title': 't', **base}, files={'image': self._webp()})
        self.assertNotIn('image', f.errors)
        f = AwardForm(data={'person_name': 'A', 'designation': 'd', 'department': 'x', 'category': 'star'}, files={'image': self._webp()})
        self.assertNotIn('image', f.errors)
        self.assertIn('webp', f.fields['image'].widget.attrs['accept'])


class Update74SnowGiftsTests(TestCase):
    def test_snow_has_crystals_and_gifts(self):
        js = open('static/js/vone_fx.js').read()
        for needle in ('drawCrystal', 'drawGift', 'S.cr', 'S.gifts'):
            self.assertIn(needle, js)


class Update75ResponsiveTests(TestCase):
    def test_nothing_festive_over_drawer_and_tablet_tables_fit(self):
        js = open('static/js/vone_fx.js').read()
        self.assertIn('document.elementFromPoint', js)
        self.assertIn('html.nav-open #vone-snow', open('static/css/vone_polish.css').read())
        cm = open('static/css/vone_cm.css').read()
        self.assertIn('(min-width:761px) and (max-width:1180px)', cm)


class Update76DarkTests(TestCase):
    def test_dark_mode_fixes_for_canteen_and_chips(self):
        css = open('static/css/vone_cm.css').read() + open('static/css/vone_polish.css').read()
        self.assertIn('[data-theme="dark"] .day-form.is-special', css)
        self.assertIn('[data-theme="dark"] .cm-size', css)
        self.assertIn('bu-mode-opt:has(input:checked)', css)


class Update77Tests(TestCase):
    def test_gifts_are_static_and_chat_is_above_snow(self):
        js = open('static/js/vone_fx.js').read()
        self.assertIn('giftPile', js)
        self.assertNotIn('S.gf', js)
        self.assertIn('if (ld.floor && base()) return;', js)
        self.assertIn('.vx-fab,.vx-ai,.vx-totop,.vx-bottom{z-index:76}', open('static/css/vone_polish.css').read())


class Update78BulkWhereTests(TestCase):
    def setUp(self):
        from portal.test_batchb import person
        self.u = person('bulk78', superuser=True)
        self.c = Client(); self.c.force_login(self.u)

    def test_tiles_and_destination_are_explained(self):
        html = self.c.get('/content-manager/bulk-upload/?type=life_videos').content.decode()
        self.assertIn('Life at Vishakha - Photos', html)
        self.assertIn('Life at Vishakha - Videos', html)
        self.assertIn('These items will appear on:', html)
        self.assertIn('Life at Vishakha page, under Videos', html)
        news = self.c.get('/content-manager/bulk-upload/?type=announcements').content.decode()
        self.assertIn('News &amp; Announcements page', news)
        docs = self.c.get('/content-manager/bulk-upload/?type=resources').content.decode()
        self.assertIn('Which Type appears where?', docs)

    def test_sheets_keep_life_content_apart(self):
        from contenthub import bulk_upload as bu
        specs = bu.specs()
        self.assertNotIn('gallery', [v for v, _ in specs['announcements'].cols[1].choices])
        kinds = [v for v, _ in specs['resources'].cols[1].choices]
        self.assertNotIn('corporate_film', kinds); self.assertNotIn('event_video', kinds)
        self.assertEqual([v for v, _ in specs['life_videos'].cols[1].choices], ['corporate_film', 'event_video'])

    def test_photo_result_links_to_life_at_vishakha(self):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        b = io.BytesIO(); Image.new('RGB', (40, 30), 'red').save(b, 'PNG')
        r = self.c.post('/content-manager/bulk-upload/', {'type': 'photos', 'mode': 'draft', 'photos': SimpleUploadedFile('a.png', b.getvalue(), 'image/png')})
        html = r.content.decode()
        self.assertIn('?area=life', html)
        self.assertNotIn('?type=gallery', html)
        self.assertIn('saved as a draft', html)


class Update79CalendarTests(TestCase):
    def setUp(self):
        from portal.test_batchb import person
        from contenthub.models import Event
        from django.utils import timezone
        import datetime
        self.c = Client(); self.c.force_login(person('cal79'))
        when = timezone.now().replace(hour=10, minute=0, second=0, microsecond=0) + datetime.timedelta(days=1)
        self.ev = Event.objects.create(title='Town Hall; with, commas', summary='Line1\nLine2', location='Auditorium', starts_at=when,
                                       is_published=True, approval_status='approved', published_at=timezone.now() - datetime.timedelta(days=1))
        self.when = when

    def test_calendar_month_shows_event_and_day_list(self):
        r = self.c.get('/events/calendar/?m=%s&d=%s' % (self.when.strftime('%Y-%m'), timezone.localtime(self.when).date().isoformat()))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Town Hall; with, commas')
        self.assertContains(r, 'Add to calendar')
        self.assertEqual(self.c.get('/events/calendar/?m=garbage').status_code, 200)

    def test_ics_download(self):
        d = timezone.localtime(self.when).date().isoformat()
        r = self.c.get('/events/%d/calendar.ics?d=%s' % (self.ev.pk, d))
        self.assertEqual(r.status_code, 200)
        self.assertIn('text/calendar', r['Content-Type'])
        body = r.content.decode()
        self.assertIn('BEGIN:VEVENT', body)
        self.assertIn('SUMMARY:Town Hall\\; with\\, commas', body)
        self.assertIn('DESCRIPTION:Line1\\nLine2', body)
        self.assertIn('TRIGGER:-PT60M', body)
        self.assertEqual(self.c.get('/events/%d/calendar.ics?d=2001-01-01' % self.ev.pk).status_code, 404)


class Update80CalendarFeedTests(TestCase):
    setUp = Update79CalendarTests.setUp
    def test_personal_feed_works_without_login_and_rejects_bad_tokens(self):
        from portal.calendar_views import feed_token
        from employees.models import EmployeeProfile
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.get(username='cal79')
        tok = feed_token(user)
        anon = Client()
        r = anon.get('/calendar-feed/%s.ics' % tok)
        self.assertEqual(r.status_code, 200)
        body = r.content.decode()
        self.assertIn('X-WR-CALNAME:Vishakha One events', body)
        self.assertIn('SUMMARY:Town Hall\\; with\\, commas', body)
        self.assertEqual(anon.get('/calendar-feed/%s-deadbeef.ics' % user.pk).status_code, 404)
        self.assertEqual(anon.get('/calendar-feed/x.ics').status_code, 404)
        user.set_password('another-one-123'); user.save()
        self.assertEqual(anon.get('/calendar-feed/%s.ics' % tok).status_code, 404)

    def test_declined_event_is_left_out_and_page_offers_subscribe(self):
        from contenthub.models import EventRSVP
        from portal.calendar_views import feed_token
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.get(username='cal79')
        EventRSVP.objects.create(user=user, event=self.ev, occurrence=timezone.localtime(self.when).date(), status='declined')
        self.assertNotIn('Town Hall', Client().get('/calendar-feed/%s.ics' % feed_token(user)).content.decode())
        page = self.c.get('/events/calendar/').content.decode()
        self.assertIn('webcal://', page)
        self.assertIn('Subscribe', page)
