"""Life at Vishakha is culture only, clickable updates, circular attachments, running notice bar, benefits section."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub.models import Announcement, AnnouncementReceipt, Resource
from employees.models import EmployeeProfile

User = get_user_model()
PW = "Notices-Test-Pass-2210-x"


def png():
    import io
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", (40, 40), (200, 30, 40)).save(b, "PNG"); return b.getvalue()


def pub(model, **kw):
    kw.setdefault("is_published", True); kw.setdefault("approval_status", "approved")
    kw.setdefault("published_at", timezone.now() - timedelta(hours=1))
    return model.objects.create(**kw)


class NoticeTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("90011001", password=PW, email="aarti.shah@vishakha.com")
        EmployeeProfile.objects.create(user=self.u, employee_id="90011001", company_email="aarti.shah@vishakha.com")
        self.c = Client(); self.c.force_login(self.u)

    def test_announcement_photos_never_appear_in_life_at_vishakha(self):
        news = pub(Announcement, title="Plant visit news", category="news")
        news.image.save("n.png", SimpleUploadedFile("n.png", png(), "image/png"), save=True)
        circ = pub(Announcement, title="Circular with photo", category="circular")
        circ.image.save("c.png", SimpleUploadedFile("c.png", png(), "image/png"), save=True)
        page = self.c.get("/").content.decode()
        self.assertNotIn('id="h-gal"', page)                           # nothing in the culture gallery yet
        album = pub(Announcement, title="Diwali celebration", category="gallery")
        album.image.save("g.png", SimpleUploadedFile("g.png", png(), "image/png"), save=True)
        page = self.c.get("/").content.decode()
        gal = page[page.index('id="h-gal"'):]
        gal = gal[:gal.index("</section>")]
        self.assertIn("Diwali celebration", gal)
        self.assertNotIn(news.image.url, gal); self.assertNotIn(circ.image.url, gal)
        for a in (news, circ, album):
            a.image.delete(save=False)

    def test_latest_updates_scroll_sideways_and_cards_open_the_item(self):
        for i in range(8):
            pub(Announcement, title=f"Update number {i}", category="news")
        page = self.c.get("/").content.decode()
        self.assertIn('id="r-news"', page)
        self.assertEqual(page.count('data-rail-next="r-news"'), 1)
        a = Announcement.objects.first()
        self.assertIn(reverse("portal:news_detail", args=[a.pk]), page)
        r = self.c.get(reverse("portal:news_detail", args=[a.pk]))
        self.assertContains(r, a.title)

    def test_detail_page_only_for_published_items_and_marks_notices_read(self):
        hidden = pub(Announcement, title="Hidden", category="news", is_archived=True)
        self.assertEqual(self.c.get(reverse("portal:news_detail", args=[hidden.pk])).status_code, 404)
        notice = pub(Announcement, title="Plant shutdown", category="announcement")
        self.assertIn("Plant shutdown", self.c.get("/").content.decode())            # on the running bar
        self.c.get(reverse("portal:news_detail", args=[notice.pk]))
        self.assertTrue(AnnouncementReceipt.objects.filter(recipient=self.u, announcement=notice).exists())
        self.assertNotIn("Plant shutdown", self.c.get("/").content.decode().split('aria-label="Company notices"')[-1][:1200] if 'aria-label="Company notices"' in self.c.get("/").content.decode() else "")

    def test_leadership_and_circular_count_as_company_notices(self):
        pub(Announcement, title="Chairman message", category="leadership")
        pub(Announcement, title="Leave circular", category="circular")
        home = self.c.get("/").content.decode()
        self.assertIn("Chairman message", home); self.assertIn("Leave circular", home)
        self.assertIn('<span class="vx-dot">2</span>', home)                          # bell counts them
        page = self.c.get("/notifications/").content.decode()
        self.assertIn("Chairman message", page); self.assertIn("Leave circular", page)

    def test_ticker_and_waving_hand_markup(self):
        pub(Announcement, title="Urgent thing", category="announcement", priority="urgent")
        pub(Announcement, title="Other thing", category="circular")
        home = self.c.get("/").content.decode()
        self.assertIn('class="ticker urgent"', home)
        self.assertIn('class="tk-track"', home)
        self.assertIn('<span class="nm">Aarti<span class="wave"', home)               # the wave sits right after the name

    def test_circular_attachment_is_shown_and_downloadable(self):
        a = Announcement(title="Leave circular", category="circular", is_published=True, approval_status="approved",
                         published_at=timezone.now() - timedelta(hours=1))
        a.attachment.save("circular.pdf", SimpleUploadedFile("circular.pdf", b"%PDF-1.4 hello", "application/pdf"), save=True)
        detail = self.c.get(reverse("portal:news_detail", args=[a.pk])).content.decode()
        self.assertIn(a.attachment.url, detail); self.assertIn("download", detail)
        self.assertIn("clip", self.c.get("/news/").content.decode())                  # paperclip on the card
        a.attachment.delete(save=False)


class AttachmentFormTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("attadmin", "a@vishakha.com", PW)
        self.c = Client(); self.c.force_login(self.admin)

    def post(self, upload):
        data = {"title": "Circular X", "category": "circular", "priority": "normal", "display_order": 0, "save_action": "publish", "attachment": upload}
        return self.c.post(reverse("content_manager:new", args=["announcements"]), data)

    def test_pdf_attaches_and_dangerous_types_are_refused(self):
        self.assertEqual(self.post(SimpleUploadedFile("c.pdf", b"%PDF-1.4", "application/pdf")).status_code, 302)
        a = Announcement.objects.get(); self.assertTrue(a.attachment); a.attachment.delete(save=False)
        Announcement.objects.all().delete()
        r = self.post(SimpleUploadedFile("evil.html", b"<script>alert(1)</script>", "text/html"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Announcement.objects.count(), 0)

    def test_form_explains_the_attachment_option(self):
        page = self.c.get(reverse("content_manager:new", args=["announcements"])).content.decode()
        self.assertIn("Attach a document", page)


class BenefitsTests(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("90011002", password=PW, email="b.s@vishakha.com")
        EmployeeProfile.objects.create(user=self.u, employee_id="90011002", company_email="b.s@vishakha.com")
        self.c = Client(); self.c.force_login(self.u)

    def test_benefits_guidance_and_bank_offers_have_one_home(self):
        pub(Resource, title="Health insurance", kind="benefit", external_url="https://e.com/h")
        pub(Resource, title="How to claim", kind="benefit_guide", external_url="https://e.com/g")
        pub(Resource, title="Axis salary account offer", kind="bank_benefit", external_url="https://e.com/a",
            expires_at=timezone.now() + timedelta(days=30))
        pub(Resource, title="Expired bank offer", kind="bank_benefit", external_url="https://e.com/x",
            expires_at=timezone.now() - timedelta(days=1))
        pub(Resource, title="Plain policy", kind="policy", external_url="https://e.com/p")
        page = self.c.get("/benefits/").content.decode()
        for t in ("Health insurance", "Axis salary account offer", "Valid till"):
            self.assertIn(t, page)
        self.assertNotIn("Expired bank offer", page); self.assertNotIn("Plain policy", page); self.assertNotIn("How to claim", page)
        self.assertIn('id="bank-offers"', page)
        self.assertIn("/benefits/", self.c.get("/").content.decode())                 # in the menu

    def test_benefits_search(self):
        pub(Resource, title="Gym membership", kind="benefit", external_url="https://e.com/gym")
        pub(Resource, title="Travel allowance", kind="benefit", external_url="https://e.com/t")
        page = self.c.get("/benefits/?q=gym").content.decode()
        self.assertIn("Gym membership", page); self.assertNotIn("Travel allowance", page)
