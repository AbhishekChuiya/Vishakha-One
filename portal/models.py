from django.core.exceptions import ValidationError
from django.db import models

class CompanyApplication(models.Model):
    name = models.CharField(max_length=150, unique=True)
    description = models.CharField(max_length=255, blank=True)
    url = models.URLField(max_length=1000, blank=True)
    category = models.CharField(max_length=100, blank=True)
    icon_path = models.CharField(max_length=500, blank=True, default="", help_text="Path relative to static/, e.g. assets/apps/sap.png")
    logo = models.ImageField(upload_to="app_logos/", blank=True, null=True,
                             help_text="Upload a sharp logo (PNG/SVG-like, ideally 256x256 or larger, transparent background). Overrides the built-in icon.")
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self):
        return self.name

    @property
    def logo_url(self):
        try:
            return self.logo.url if self.logo else ""
        except ValueError:
            return ""


LINK_ICONS = [
    ("search", "Search"), ("file", "Document"), ("folder", "Folder"), ("users", "People"), ("briefcase", "Briefcase"),
    ("award", "Award"), ("image", "Photos"), ("play", "Video"), ("card", "Card / bank"), ("link", "Link"),
    ("star", "Star"), ("calendar", "Calendar"), ("bell", "Bell"), ("utensils", "Canteen"), ("lifebuoy", "Help"),
    ("grid", "Apps"), ("news", "News"), ("home", "Home"), ("settings", "Settings"), ("sparkles", "Sparkles"),
]


def validate_link_url(value):
    """Only site paths or http(s) addresses: never javascript:, data: and similar."""
    value = (value or "").strip()
    if value.startswith("/") and not value.startswith("//"):
        return
    if value.lower().startswith(("https://", "http://")):
        return
    raise ValidationError("Use a page on this site (starting with /) or a full https:// address.")


class HelpfulLink(models.Model):
    """A shortcut in the 'Helpful links' bar under the header. Managed by administrators."""
    title = models.CharField(max_length=60)
    url = models.CharField(max_length=300, validators=[validate_link_url],
                           help_text="A page on this site such as /policies/ or a full https:// address.")
    icon = models.CharField(max_length=30, choices=LINK_ICONS, default="link")
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "title"]
        verbose_name = "helpful link"
        verbose_name_plural = "helpful links"

    def __str__(self):
        return self.title

    @property
    def is_external(self):
        return self.url.lower().startswith(("http://", "https://"))


class PushSubscription(models.Model):
    """One browser/device that agreed to receive notifications for a user."""
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.CharField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_success_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user_id} @ {self.endpoint[:40]}"


class PageView(models.Model):
    """One employee page view, kept for the usage reports in Content Manager (update 27)."""
    user = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    employee_id = models.CharField(max_length=32, blank=True, db_index=True)
    path = models.CharField(max_length=200)
    section = models.CharField(max_length=40, db_index=True)
    ref = models.CharField(max_length=60, blank=True, help_text="For example news:12 when a single news item was opened.")
    mobile = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-at"]
        indexes = [models.Index(fields=["section", "at"])]

    def __str__(self):
        return f"{self.employee_id or self.user_id} {self.path}"


class LoginAttempt(models.Model):
    """A sign-in attempt, used to lock an account for a while after too many wrong passwords."""
    key = models.CharField(max_length=254, db_index=True, help_text="Employee ID, e-mail or username that was typed, lower-case.")
    ip = models.GenericIPAddressField(null=True, blank=True)
    success = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-at"]

    def __str__(self):
        return f"{self.key} {'ok' if self.success else 'failed'} {self.at:%Y-%m-%d %H:%M}"


class RateHit(models.Model):
    """One counted request for the rate limits on sign-in, registration and password reset. Old rows are removed automatically."""
    bucket = models.CharField(max_length=40)
    key = models.CharField(max_length=254, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["bucket", "key", "at"])]


class SecuritySettings(models.Model):
    """Single row: sign-in lock-out and idle sign-out rules, editable by an administrator."""
    max_attempts = models.PositiveSmallIntegerField(default=5, help_text="Wrong passwords allowed before the account is locked. 0 switches the lock off.")
    lockout_minutes = models.PositiveSmallIntegerField(default=15, help_text="How long the account stays locked.")
    idle_timeout_minutes = models.PositiveSmallIntegerField(default=60, help_text="Sign a person out after this many minutes without activity. 0 switches it off.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "security settings"
        verbose_name_plural = "security settings"

    def __str__(self):
        return "Security settings"

    @classmethod
    def current(cls):
        from django.core.cache import cache
        got = cache.get("vone:security")
        if got is not None:
            return got
        try:
            obj = cls.objects.first() or cls.objects.create()
        except Exception:      # table not created yet (before migrate)
            obj = cls()
        cache.set("vone:security", obj, 30)
        return obj

    def save(self, *args, **kwargs):
        from django.core.cache import cache
        self.pk = self.pk or 1
        super().save(*args, **kwargs)
        cache.delete("vone:security")


class Award(models.Model):
    """One recognition card on the Rewards & Recognition wall. Only administrators add these (Content Manager)."""
    person_name = models.CharField("Name", max_length=150)
    designation = models.CharField(max_length=150, blank=True)
    department = models.CharField(max_length=100, blank=True)
    category = models.CharField("Award category", max_length=100, blank=True, help_text="For example Spot Reward or Kaizen Star.")
    description = models.TextField(blank=True, help_text="What the person did. Optional.")
    image = models.ImageField(upload_to="content/recognition/", blank=True, help_text="Optional photo shown on the card.")
    is_published = models.BooleanField(default=True, db_index=True, help_text="Untick to hide it from employees without deleting it.")
    created_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "recognition"
        verbose_name_plural = "recognitions"

    def __str__(self):
        return f"{self.person_name} ({self.category or 'recognition'})"


class AwardLike(models.Model):
    """An employee liking a recognition card. Likes are the only thing employees can do on the wall."""
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="+")
    award = models.ForeignKey(Award, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "award"], name="unique_award_like")]


DEFAULT_PRIVACY_TITLE = "Your privacy on Vishakha One"
DEFAULT_PRIVACY_BODY = """Vishakha One is the employee app of Vishakha Group. This notice explains what we collect when you use it, why, and what your choices are.

What we collect
- Your name, employee ID, company e-mail address, and the profile photo you choose to add.
- Which pages and documents you open, when, and on what kind of device (phone or computer), so we can see which content is useful.
- Your answers to polls, quizzes and event invitations, and the push notification settings of your browser if you allow them.

Why we collect it
- To sign you in and show you the right content.
- To send notices and reminders you asked for.
- To improve the app and report overall usage to the company.

Who can see it
- Only authorised administrators of Vishakha One. Your data is not sold or shared outside the company, except with service providers who run the app for us under agreement.

How long we keep it
- Usage records are kept for a limited period and then removed. Your account stays while you are an employee.

Your choices
- You can turn browser notifications off at any time in your browser settings.
- You can ask HR to correct your details, or to explain what is held about you.

By continuing you confirm that you have read this notice."""


class PrivacyNotice(models.Model):
    """The privacy notice employees accept. Raising the version asks everyone to accept again."""
    title = models.CharField(max_length=150, default=DEFAULT_PRIVACY_TITLE)
    body = models.TextField(default=DEFAULT_PRIVACY_BODY, help_text="English text.")
    body_hi = models.TextField(blank=True, help_text="Optional Hindi text. Shown when the portal is in Hindi.")
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    @classmethod
    def current(cls):
        obj = cls.objects.order_by("id").first()
        return obj or cls.objects.create()


class ConsentRecord(models.Model):
    """One employee accepting one version of the privacy notice."""
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="+")
    version = models.PositiveIntegerField()
    accepted_at = models.DateTimeField(auto_now_add=True)
    language = models.CharField(max_length=5, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "version"], name="unique_consent_per_version")]
        ordering = ["-accepted_at"]


class UserPresence(models.Model):
    """The last moment each signed-in person was seen using the portal. Drives "Who is online" for the Super Admin."""
    user = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="presence")
    last_seen = models.DateTimeField(db_index=True)
    path = models.CharField(max_length=200, blank=True)
    where = models.CharField(max_length=60, blank=True)
    mobile = models.BooleanField(default=False)
    signed_out = models.BooleanField(default=False, help_text="They signed out (or were signed out for being idle) after last_seen.")
    session_start = models.DateTimeField(null=True, blank=True, help_text="When this visit began (a gap of a few minutes starts a new one).")

    class Meta:
        ordering = ["-last_seen"]

    def __str__(self):
        return f"{self.user_id} @ {self.last_seen:%Y-%m-%d %H:%M}"


class ActiveTime(models.Model):
    """Seconds each person had Vishakha One open on a day. Added to while the page pings; powers 'time used' in Who is online and Usage reports."""
    user = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="+")
    day = models.DateField(db_index=True)
    seconds = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "day"], name="uniq_activetime_user_day")]

    def __str__(self):
        return f"{self.user_id} {self.day} {self.seconds}s"


class Feedback(models.Model):
    """An employee's feedback about the portal or the company's content. Read and answered in Content Manager."""
    CATEGORIES = [("idea", "An idea or suggestion"), ("feature", "A feature I need"), ("problem", "Something is not working"),
                  ("content", "Content or information"), ("question", "A question"), ("praise", "Appreciation"), ("other", "Something else")]
    AREAS = [("home", "Home page"), ("news", "News & Announcements"), ("events", "Events & Activities"), ("policies", "Policies & Documents"),
             ("videos", "Videos & Brochures"), ("apps", "My Apps"), ("canteen", "Canteen Menu"), ("birthdays", "Birthdays & New Joiners"),
             ("recognition", "Rewards & Recognition"), ("polls", "Polls, Quizzes & Surveys"), ("search", "Search / Ask Vishakha AI"),
             ("notify", "Notifications"), ("language", "Hindi / language"), ("login", "Sign-in"), ("other", "Something else")]
    IMPACTS = [("minor", "A small annoyance"), ("some", "Slows my work down"), ("blocked", "I cannot do my work")]
    STATUSES = [("new", "New"), ("review", "In review"), ("done", "Resolved")]
    user = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="feedback_given")
    employee_id = models.CharField(max_length=32, blank=True, db_index=True)
    name = models.CharField(max_length=150, blank=True)
    is_anonymous = models.BooleanField(default=False, help_text="Anonymous feedback never stores who sent it.")
    category = models.CharField(max_length=12, choices=CATEGORIES, default="idea")
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    subject = models.CharField(max_length=120, blank=True)
    message = models.TextField(max_length=2000)
    area = models.CharField(max_length=12, choices=AREAS, blank=True)
    impact = models.CharField(max_length=8, choices=IMPACTS, blank=True)
    screenshot = models.ImageField(upload_to="feedback/", blank=True)
    allow_contact = models.BooleanField(default=True, help_text="The sender is happy to be contacted about this.")
    device = models.CharField(max_length=20, blank=True)
    page = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=8, choices=STATUSES, default="new", db_index=True)
    reply = models.TextField(max_length=1000, blank=True)
    handled_by = models.ForeignKey("auth.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_category_display()} - {self.message[:40]}"
