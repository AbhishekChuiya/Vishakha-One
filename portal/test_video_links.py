"""Videos that live on YouTube / OneDrive etc.: thumbnail on the card, click opens the link. Also CSRF self-healing for bookmarks."""
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from contenthub.models import Resource
from employees.models import EmployeeProfile

User = get_user_model()
PW = "pw-video-12345-x"


def video(**kw):
    kw.setdefault("kind", "training"); kw.setdefault("is_published", True); kw.setdefault("approval_status", "approved")
    kw.setdefault("published_at", timezone.now() - timedelta(hours=1))
    return Resource.objects.create(**kw)


class VideoLinkModelTests(TestCase):
    def test_youtube_ids_from_all_common_link_shapes(self):
        for url in ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "https://youtu.be/dQw4w9WgXcQ?t=5", "https://m.youtube.com/watch?v=dQw4w9WgXcQ&list=x",
                    "https://www.youtube.com/embed/dQw4w9WgXcQ", "https://www.youtube.com/shorts/dQw4w9WgXcQ", "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"):
            r = Resource(title="v", kind="training", external_url=url)
            self.assertEqual(r.youtube_id, "dQw4w9WgXcQ", url)
            self.assertEqual(r.video_host, "YouTube")
            self.assertEqual(r.thumbnail_url, "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg")

    def test_other_hosts_have_no_automatic_thumbnail(self):
        cases = {"https://1drv.ms/v/s!abc": "OneDrive", "https://vishakha-my.sharepoint.com/:v:/g/x": "SharePoint", "https://vimeo.com/123": "Vimeo",
                 "https://example.com/film.mp4": "Link", "https://www.youtube.com/watch?v=": "YouTube"}
        for url, host in cases.items():
            r = Resource(title="v", kind="training", external_url=url)
            self.assertEqual(r.thumbnail_url, "", url)
            self.assertEqual(r.video_host, host, url)

    def test_youtube_lookalikes_and_garbage_are_ignored(self):
        for url in ("https://evil.com/watch?v=dQw4w9WgXcQ", "https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/watch?v=<script>", "not a url"):
            self.assertEqual(Resource(title="v", kind="training", external_url=url).youtube_id, "", url)

    def test_uploaded_cover_wins_over_youtube_picture(self):
        r = Resource(title="v", kind="training", external_url="https://youtu.be/dQw4w9WgXcQ", cover_image="content/resource_covers/c.jpg")
        self.assertTrue(r.thumbnail_url.endswith("content/resource_covers/c.jpg"))


class VideoLibraryPageTests(TestCase):
    def setUp(self):
        u = User.objects.create_user("90006666", password=PW)
        EmployeeProfile.objects.create(user=u, employee_id="90006666", company_email="vid6@vishakha.com")
        self.client.force_login(u)
        self.yt = video(title="Safety induction", external_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.od = video(title="Plant tour", kind="corporate_film", external_url="https://1drv.ms/v/s!plant")

    def card(self, html, title):
        return re.search(r'<article class="mcard">(?:(?!</article>).)*?' + re.escape(title) + r'.*?</article>', html, re.S).group(0)

    def test_thumbnail_opens_the_link_in_a_new_tab(self):
        html = self.client.get("/documents/?category=videos").content.decode()
        yt = self.card(html, "Safety induction")
        self.assertIn("https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg", yt)
        pk = re.search(r'href="/open/(\d+)/"', yt).group(1)       # opens through the counter ...
        self.assertRedirects(self.client.get(f"/open/{pk}/"), "https://www.youtube.com/watch?v=dQw4w9WgXcQ", fetch_redirect_response=False)  # ... then on to YouTube
        self.assertIn("playbadge", yt); self.assertIn("YouTube", yt)
        od = self.card(self.client.get("/life/?category=videos").content.decode(), "Plant tour")
        self.assertNotIn("ytimg", od); self.assertIn("playbadge", od); self.assertIn("OneDrive", od)
        pk = re.search(r'href="/open/(\d+)/"', od).group(1)
        self.assertRedirects(self.client.get(f"/open/{pk}/"), "https://1drv.ms/v/s!plant", fetch_redirect_response=False)

    def test_uploaded_cover_is_used_for_onedrive_videos(self):
        Resource.objects.filter(pk=self.od.pk).update(cover_image="content/resource_covers/plant.jpg")
        self.assertIn("content/resource_covers/plant.jpg", self.card(self.client.get("/life/?category=videos").content.decode(), "Plant tour"))

    def test_home_documents_and_bookmarks_show_thumbnails_too(self):
        self.client.post(f"/bookmarks/toggle/{self.yt.pk}/")
        self.assertContains(self.client.get("/bookmarks/"), "i.ytimg.com/vi/dQw4w9WgXcQ")
        self.assertContains(self.client.get("/search/", {"q": "safety induction"}), "Safety induction")


class BookmarkCsrfTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("90006777", password=PW)
        EmployeeProfile.objects.create(user=self.u, employee_id="90006777", company_email="bm7@vishakha.com")
        self.res = video(title="Any video", external_url="https://youtu.be/dQw4w9WgXcQ")
        self.c = Client(enforce_csrf_checks=True); self.c.force_login(self.u)
        self.xhr = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest", "HTTP_ACCEPT": "application/json"}

    def test_missing_token_gives_a_machine_readable_csrf_error(self):
        r = self.c.post(f"/bookmarks/toggle/{self.res.pk}/", **self.xhr)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json(), {"ok": False, "error": "csrf", "why": "token"})

    def test_fresh_token_endpoint_makes_the_next_post_work(self):
        t = self.c.get("/csrf/").json()["token"]
        r = self.c.post(f"/bookmarks/toggle/{self.res.pk}/", HTTP_X_CSRFTOKEN=t, **self.xhr)
        self.assertEqual(r.status_code, 200); self.assertTrue(r.json()["bookmarked"])

    def test_csrf_endpoint_needs_sign_in_and_get_only(self):
        self.assertEqual(Client().get("/csrf/").status_code, 302)
        self.assertEqual(self.c.post("/csrf/", HTTP_X_REQUESTED_WITH="XMLHttpRequest").status_code in (403, 405), True)

    def test_normal_browser_form_failures_still_show_the_standard_page(self):
        r = self.c.post("/i18n/setlang/", {"language": "hi"})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("application/json", r["Content-Type"])

    def test_javascript_retries_with_a_fresh_token_and_explains_failures(self):
        from django.contrib.staticfiles import finders
        js = open(finders.find("js/vone_ui.js"), encoding="utf-8").read()
        for needle in ('"/csrf/"', "Reload the page and try again", "not approved for saving changes", "Your session expired"):
            self.assertIn(needle, js)
