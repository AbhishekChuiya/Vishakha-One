from django.db import models
from django.utils import timezone
from django.db.models import Q


class PublishedQuerySet(models.QuerySet):
    def visible(self):
        now = timezone.now()
        qs = self.filter(is_published=True, approval_status='approved', published_at__lte=now, is_archived=False)
        if any(f.name == 'expires_at' for f in self.model._meta.fields):      # announcements and documents can expire
            qs = qs.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        return qs


class ContentBase(models.Model):
    title = models.CharField(max_length=220)
    summary = models.TextField(blank=True)
    title_hi = models.CharField('Title in Hindi', max_length=400, blank=True, help_text='Optional. Filled in automatically by Translate; you can edit it.')
    summary_hi = models.TextField('Summary in Hindi', blank=True)
    APPROVAL_CHOICES = [
        ('draft', 'Draft'), ('pending', 'Pending approval'),
        ('approved', 'Approved'), ('rejected', 'Changes requested'),
    ]
    # Default approved keeps already-published legacy records visible after migration.
    approval_status = models.CharField(max_length=12, choices=APPROVAL_CHOICES, default='approved', db_index=True)
    submitted_by = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reviewed_by = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(default=timezone.now)
    display_order = models.PositiveIntegerField(default=0)
    is_archived = models.BooleanField(default=False, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = PublishedQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ('display_order', '-published_at')

    def __str__(self):
        return self.title


class Announcement(ContentBase):
    class Meta(ContentBase.Meta):
        permissions = [('approve_announcement', 'Can approve Announcement content')]

    CATEGORY_CHOICES = [('news', 'Company News'), ('announcement', 'Announcement'), ('leadership', 'Leadership Message'), ('circular', 'Circular'), ('recognition', 'Recognition'), ('gallery', 'Life at Vishakha Gallery')]
    PUSH_CATEGORIES = ('news', 'announcement', 'leadership', 'circular')   # these notify employees when published
    NOTICE_CATEGORIES = ('announcement', 'leadership', 'circular')           # shown as company notices / in the bell
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='news')
    image = models.ImageField(upload_to='content/announcements/', blank=True)
    attachment = models.FileField(upload_to='content/announcement_files/', blank=True, help_text='Optional document to attach, for example the circular itself (PDF or Office file, up to 10 MB).')
    body = models.TextField(blank=True)
    body_hi = models.TextField('Full text in Hindi', blank=True)
    event_at = models.DateTimeField(null=True, blank=True, help_text='Optional event date and time (local timezone).')
    event_location = models.CharField(max_length=180, blank=True, help_text='Optional venue or location.')
    PRIORITY_CHOICES = [('normal', 'Normal'), ('important', 'Important'), ('urgent', 'Urgent')]
    priority = models.CharField(max_length=12, choices=PRIORITY_CHOICES, default='normal', db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True, help_text='Optional. Announcement disappears automatically after this time.')
    is_pinned = models.BooleanField(default=False, db_index=True, help_text='Pin to the top of the home page and the news page.')
    push_sent_at = models.DateTimeField(null=True, blank=True, editable=False)


class Resource(ContentBase):
    class Meta(ContentBase.Meta):
        permissions = [('approve_resource', 'Can approve Resource content'), ('manage_policy_only', 'Can manage policy resources only')]

    KIND_CHOICES = [('policy', 'Policy'), ('document', 'Document'), ('brochure', 'Brochure'), ('insider', 'Vishakha Insider'), ('bank_benefit', 'Bank Benefits'), ('canteen_menu', 'Canteen Menu'), ('video', 'Policy Videos'), ('training', 'Training Content'), ('corporate_film', 'Corporate Films'), ('event_video', 'Event Videos'), ('presentation', 'Presentations'), ('brand_material', 'Approved Brand Material'), ('benefit', 'Employee Benefit'), ('benefit_guide', 'Benefits Guidance & FAQs'), ('csr_cover', 'CSR Homepage Banner')]
    VIDEO_KINDS = ('video', 'training', 'corporate_film', 'event_video')
    COLLATERAL_KINDS = ('brochure', 'presentation', 'brand_material')
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default='policy')
    department = models.CharField(max_length=100, blank=True)
    file = models.FileField(upload_to='content/resources/', blank=True)
    external_url = models.URLField(blank=True)
    cover_image = models.ImageField(upload_to='content/resource_covers/', blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, help_text='Optional. The document is hidden from employees automatically after this date and time.')

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def access_url(self):
        return self.file.url if self.file else self.external_url

    @property
    def is_video(self):
        return self.kind in self.VIDEO_KINDS

    @property
    def youtube_id(self):
        """The video id when the link is a YouTube watch / share / embed / shorts link, else ''."""
        import re
        from urllib.parse import parse_qs, urlparse
        try:
            u = urlparse(self.external_url or '')
        except ValueError:
            return ''
        host = (u.hostname or '').lower().removeprefix('www.').removeprefix('m.')
        vid = ''
        if host == 'youtu.be':
            vid = u.path.strip('/').split('/')[0]
        elif host in ('youtube.com', 'youtube-nocookie.com', 'music.youtube.com'):
            if u.path == '/watch':
                vid = (parse_qs(u.query).get('v') or [''])[0]
            else:
                m = re.match(r'^/(?:embed|shorts|live|v)/([^/?#]+)', u.path)
                vid = m.group(1) if m else ''
        return vid if re.fullmatch(r'[A-Za-z0-9_-]{6,20}', vid or '') else ''

    @property
    def video_host(self):
        """A friendly name for where an external video lives."""
        if self.file or not self.external_url:
            return ''
        if self.youtube_id:
            return 'YouTube'
        from urllib.parse import urlparse
        try:
            host = (urlparse(self.external_url).hostname or '').lower()
        except ValueError:
            return 'Link'
        for needle, name in (('youtube.', 'YouTube'), ('youtu.be', 'YouTube'), ('vimeo.', 'Vimeo'), ('1drv.ms', 'OneDrive'), ('onedrive.', 'OneDrive'),
                             ('sharepoint.', 'SharePoint'), ('teams.', 'Teams'), ('drive.google.', 'Google Drive'), ('percipio.', 'Percipio')):
            if needle in host:
                return name
        return 'Link'

    @property
    def thumbnail_url(self):
        """Uploaded cover image first; otherwise the YouTube preview picture; otherwise nothing (the card shows a play icon)."""
        try:
            if self.cover_image:
                return self.cover_image.url
        except ValueError:
            pass
        vid = self.youtube_id
        return f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg' if vid else ''


class JobOpening(ContentBase):
    class Meta(ContentBase.Meta):
        permissions = [('approve_jobopening', 'Can approve JobOpening content')]

    department = models.CharField(max_length=100)
    location = models.CharField(max_length=120)
    employment_type = models.CharField(max_length=80, default='Full-time')
    apply_url = models.URLField(blank=True)
    deadline = models.DateField(null=True, blank=True)


class NewJoiner(ContentBase):
    class Meta(ContentBase.Meta):
        permissions = [('approve_newjoiner', 'Can approve NewJoiner content')]

    employee_name = models.CharField(max_length=150)
    designation = models.CharField(max_length=150)
    department = models.CharField(max_length=100)
    location = models.CharField(max_length=100, blank=True)
    photo = models.ImageField(upload_to='content/joiners/', blank=True)
    introduction_document = models.FileField(upload_to='content/joiner_profiles/', blank=True, help_text='Optional detailed new joiner introduction (PDF or image).')
    joining_date = models.DateField(default=timezone.localdate)


def _add_months(dt, months):
    import calendar
    month_index = dt.month - 1 + months
    year, month = dt.year + month_index // 12, month_index % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


class Event(ContentBase):
    class Meta(ContentBase.Meta):
        permissions = [('approve_event', 'Can approve Event content')]

    RECURRENCE_CHOICES = [('none', 'Does not repeat'), ('daily', 'Every working day (Mon-Sat)'), ('weekly', 'Every week'),
                          ('biweekly', 'Every 2 weeks'), ('monthly', 'Every month')]
    REMINDER_CHOICES = [(0, 'No reminder'), (15, '15 minutes before'), (30, '30 minutes before'), (60, '1 hour before'),
                        (180, '3 hours before'), (1440, '1 day before')]
    AUDIENCE_CHOICES = [('registered', 'Only people who registered'), ('everyone', 'Everyone')]
    starts_at = models.DateTimeField()
    location = models.CharField(max_length=150, blank=True)
    image = models.ImageField(upload_to='content/events/', blank=True)
    meeting_link = models.URLField(blank=True, help_text='Optional online meeting link (Teams, Meet ...).')
    recurrence = models.CharField(max_length=10, choices=RECURRENCE_CHOICES, default='none')
    recurrence_until = models.DateField(null=True, blank=True, help_text='Optional last day for a repeating event. Leave empty to repeat until you stop it.')
    remind_before_minutes = models.PositiveIntegerField(choices=REMINDER_CHOICES, default=60)
    remind_audience = models.CharField(max_length=12, choices=AUDIENCE_CHOICES, default='registered')
    requires_rsvp = models.BooleanField('Ask employees to attend or decline', default=False,
                                        help_text='Tick this only for events where you need to know who is coming. When it is off, employees just see the event and no Attend / Decline buttons.')

    def occurrences(self, start=None, end=None, limit=200):
        """Start times (timezone-aware) of this event between `start` and `end`, oldest first."""
        from datetime import timedelta
        start = start or timezone.now()
        base = timezone.localtime(self.starts_at)
        last_day = self.recurrence_until
        out, n, current = [], 0, base
        while len(out) < limit and n < 2000:
            if end is not None and current > end:
                break
            if last_day and current.date() > last_day:
                break
            if current >= start and not (self.recurrence == 'daily' and current.weekday() == 6):
                out.append(current)
            n += 1
            if self.recurrence == 'none':
                break
            if self.recurrence == 'daily':
                current = base + timedelta(days=n)
            elif self.recurrence == 'weekly':
                current = base + timedelta(days=7 * n)
            elif self.recurrence == 'biweekly':
                current = base + timedelta(days=14 * n)
            else:
                current = _add_months(base, n)
        return out


class EventRSVP(models.Model):
    """An employee's answer for one occurrence of an event."""
    STATUS_CHOICES = [('going', 'Going'), ('declined', 'Not going')]
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='event_rsvps')
    event = models.ForeignKey('contenthub.Event', on_delete=models.CASCADE, related_name='rsvps')
    occurrence = models.DateField(help_text='The day of the occurrence this answer is for.')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('occurrence', 'user_id')
        constraints = [models.UniqueConstraint(fields=['user', 'event', 'occurrence'], name='unique_rsvp_per_occurrence')]


class EventReminderDelivery(models.Model):
    """Remembers which occurrence reminders were already sent, so nobody is reminded twice."""
    event = models.ForeignKey('contenthub.Event', on_delete=models.CASCADE, related_name='reminder_deliveries')
    occurrence_start = models.DateTimeField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['event', 'occurrence_start'], name='unique_event_reminder')]


class DailyThought(ContentBase):
    """Daily engagement content: one thought per day, shown on the employee home page."""
    class Meta(ContentBase.Meta):
        ordering = ('-show_on', '-published_at')
        permissions = [('approve_dailythought', 'Can approve DailyThought content')]

    author = models.CharField(max_length=120, blank=True, help_text='Who said it (optional).')
    show_on = models.DateField(default=timezone.localdate, help_text='The day this thought is shown on the home page.')


class ResourceBookmark(models.Model):
    """A document an employee saved for quick access."""
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='resource_bookmarks')
    resource = models.ForeignKey('contenthub.Resource', on_delete=models.CASCADE, related_name='bookmarks')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)
        constraints = [models.UniqueConstraint(fields=['user', 'resource'], name='unique_user_resource_bookmark')]


class Activity(ContentBase):
    """A quiz, poll or survey. Questions live in ActivityQuestion."""
    class Meta(ContentBase.Meta):
        ordering = ('-published_at',)
        verbose_name_plural = 'activities'
        permissions = [('approve_activity', 'Can approve Activity content')]

    KIND_CHOICES = [('poll', 'Poll'), ('survey', 'Survey'), ('quiz', 'Quiz')]
    RESULTS_CHOICES = [('after_vote', 'Show results after a person has taken part'),
                       ('after_close', 'Show results after it closes'),
                       ('hidden', 'Only administrators see results')]
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='poll')
    anonymous = models.BooleanField(default=False, help_text='Answers are not linked to names. (Not available for quizzes.)')
    results_visibility = models.CharField(max_length=12, choices=RESULTS_CHOICES, default='after_vote')
    show_correct_answers = models.BooleanField(default=True, help_text='Quizzes: show employees the right answers after they submit.')
    closes_at = models.DateTimeField(null=True, blank=True, help_text='Optional. Nobody can take part after this date and time.')

    @property
    def is_closed(self):
        return bool(self.closes_at and self.closes_at <= timezone.now())

    def can_see_results(self, participated):
        if self.results_visibility == 'hidden':
            return False
        if self.results_visibility == 'after_close':
            return self.is_closed
        return participated or self.is_closed


class ActivityQuestion(models.Model):
    TYPE_CHOICES = [('choice', 'Pick one answer'), ('text', 'Free-text answer')]
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name='questions')
    text = models.CharField(max_length=300)
    qtype = models.CharField(max_length=10, choices=TYPE_CHOICES, default='choice')
    required = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('order', 'pk')

    def __str__(self):
        return self.text


class ActivityOption(models.Model):
    question = models.ForeignKey(ActivityQuestion, on_delete=models.CASCADE, related_name='options')
    text = models.CharField(max_length=200)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('order', 'pk')

    def __str__(self):
        return self.text


class ActivityParticipation(models.Model):
    """Who has taken part (one row each). Kept apart from answers so anonymous surveys stay anonymous."""
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name='participations')
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='activity_participations')
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['activity', 'user'], name='unique_activity_participation')]


class ActivityResponse(models.Model):
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name='responses')
    user = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')   # empty when anonymous
    submitted_at = models.DateTimeField(auto_now_add=True)
    score = models.PositiveIntegerField(null=True, blank=True)
    max_score = models.PositiveIntegerField(null=True, blank=True)


class ActivityAnswer(models.Model):
    response = models.ForeignKey(ActivityResponse, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(ActivityQuestion, on_delete=models.CASCADE, related_name='answers')
    option = models.ForeignKey(ActivityOption, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    text = models.TextField(blank=True)


class Birthday(models.Model):
    """A colleague's birthday (day and month only - the year of birth is never stored). Loaded from a spreadsheet."""
    person_name = models.CharField(max_length=150)
    employee_id = models.CharField(max_length=32, blank=True, db_index=True)
    department = models.CharField(max_length=100, blank=True)
    month = models.PositiveSmallIntegerField()
    day = models.PositiveSmallIntegerField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('month', 'day', 'person_name')
        constraints = [
            models.UniqueConstraint(fields=['employee_id'], condition=~Q(employee_id=''), name='unique_birthday_employee_id'),
            models.UniqueConstraint(fields=['person_name', 'month', 'day'], condition=Q(employee_id=''), name='unique_birthday_name_day'),
        ]

    def __str__(self):
        return f'{self.person_name} ({self.day}/{self.month})'

    def date_in(self, year):
        import calendar
        from datetime import date
        day = self.day
        if self.month == 2 and day == 29 and not calendar.isleap(year):
            day = 28                                    # leap-day birthdays are celebrated on 28 Feb in other years
        return date(year, self.month, day)

    def next_date(self, today):
        d = self.date_in(today.year)
        return d if d >= today else self.date_in(today.year + 1)


class BirthdayLike(models.Model):
    """A like (birthday wish) from one employee for one person's birthday in one year."""
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='birthday_likes')
    birthday = models.ForeignKey(Birthday, on_delete=models.CASCADE, related_name='likes')
    year = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'birthday', 'year'], name='unique_birthday_like')]


class ContentNotification(models.Model):
    recipient = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='content_notifications')
    actor = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    section = models.CharField(max_length=30)
    object_id = models.PositiveIntegerField()
    title = models.CharField(max_length=220)
    message = models.TextField(blank=True)
    kind = models.CharField(max_length=30)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return self.title


class ContentAuditEvent(models.Model):
    section = models.CharField(max_length=30, db_index=True)
    object_id = models.PositiveIntegerField(db_index=True)
    actor = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    actor_label = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=24)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at', '-pk')
        indexes = [models.Index(fields=['section', 'object_id', '-created_at'], name='content_audit_lookup')]

    def __str__(self):
        return f'{self.section} #{self.object_id}: {self.action}'


class ApprovalReminderDelivery(models.Model):
    """Idempotency key for a threshold notification within a submission cycle."""
    recipient = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='+')
    section = models.CharField(max_length=30)
    object_id = models.PositiveIntegerField()
    submitted_at = models.DateTimeField()
    threshold_hours = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['recipient', 'section', 'object_id', 'submitted_at', 'threshold_hours'],
            name='unique_approval_reminder_delivery',
        )]


class AnnouncementReceipt(models.Model):
    """Per-employee read state for published company announcements."""
    recipient = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='announcement_receipts')
    announcement = models.ForeignKey('contenthub.Announcement', on_delete=models.CASCADE, related_name='employee_receipts')
    seen_revision = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['recipient', 'announcement'], name='unique_employee_announcement_receipt')]


class CanteenDay(models.Model):
    """Daily lunch and snack schedule; empty values are allowed."""
    date = models.DateField(unique=True, db_index=True)
    is_holiday = models.BooleanField(default=False)
    lunch_veg_dal = models.CharField(max_length=300, blank=True, verbose_name='Veg / Dal preparation')
    lunch_roti = models.CharField(max_length=200, blank=True, verbose_name='Roti preparation')
    lunch_rice = models.CharField(max_length=250, blank=True, verbose_name='Salad / Papad / Rice')
    lunch_curd = models.CharField(max_length=250, blank=True, verbose_name='Curd / Sweet')
    SNACK_REGULAR, SNACK_SPECIAL = 'regular', 'special'
    SNACK_CHOICES = [(SNACK_REGULAR, 'Regular snacks'), (SNACK_SPECIAL, "Chef's special")]
    snack_type = models.CharField(max_length=10, choices=SNACK_CHOICES, default=SNACK_REGULAR, verbose_name='Snack type')
    snacks = models.CharField(max_length=300, blank=True, verbose_name="Chef's special dish")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey('auth.User', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ('date',)
        permissions = [('manage_canteen_menu', 'Can manage daily canteen menu')]

    @property
    def is_special_snack(self):
        return self.snack_type == self.SNACK_SPECIAL

    def __str__(self):
        return f'Canteen menu: {self.date}'


class NotificationRule(models.Model):
    """One row per kind of content: does it notify employees by Chrome push, and does it show in the bell / pop-up card."""
    key = models.CharField(max_length=30, unique=True)
    push_enabled = models.BooleanField(default=True)
    bell_enabled = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.key


class PushedContent(models.Model):
    """Remembers which published items were already announced to employees, so each is pushed only once."""
    kind = models.CharField(max_length=30)
    object_id = models.PositiveIntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('kind', 'object_id')
