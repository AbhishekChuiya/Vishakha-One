from django import forms
from django.utils import timezone
from django.core.exceptions import ValidationError
from .models import Announcement, Resource, JobOpening, NewJoiner, Event, DailyThought

MAX_UPLOAD = 10 * 1024 * 1024
VIDEO_EXTENSIONS = {'.mp4', '.webm'}
MAX_VIDEO_UPLOAD = 100 * 1024 * 1024
ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.png', '.jpg', '.jpeg', '.webp'}


class EmbedURLField(forms.URLField):
    """A link box that also accepts pasted embed code: <iframe src="https://...">...</iframe> becomes just the address."""
    def to_python(self, value):
        import html, re
        v = (value or '').strip()
        if '<' in v:
            m = re.search(r'src\s*=\s*["\']([^"\']+)["\']', v, re.I)
            v = html.unescape(m.group(1)).strip() if m else v
        return super().to_python(v)


class FriendlyForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', 'cm-input')
            if name == 'summary':
                field.widget.attrs.setdefault('rows', 3)
            if name == 'body':
                field.widget.attrs.setdefault('rows', 6)
            if name == 'published_at':
                field.widget = forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'cm-input'}, format='%Y-%m-%dT%H:%M')
                field.input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S']
                if self.instance and self.instance.pk and self.instance.published_at:
                    field.initial = timezone.localtime(self.instance.published_at).strftime('%Y-%m-%dT%H:%M')
            if name == 'expires_at':
                field.widget = forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'cm-input', 'step': '60'}, format='%Y-%m-%dT%H:%M')
                field.input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S']
                if self.instance and self.instance.pk and self.instance.expires_at:
                    field.initial = timezone.localtime(self.instance.expires_at).strftime('%Y-%m-%dT%H:%M')
                if self._meta.model is Resource:
                    field.label = 'Available until (expiry date and time)'
                    field.help_text = 'Optional. After this date and time the document is hidden from employees automatically.'
                else:
                    field.label = 'Announcement expiry date and time'
                    field.help_text = 'Optional. After this date/time, the announcement is hidden from all employees.'
            if name == 'event_at':
                field.widget = forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'cm-input', 'step': '60'}, format='%Y-%m-%dT%H:%M')
                field.input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S']
                if self.instance and self.instance.pk and self.instance.event_at:
                    field.initial = timezone.localtime(self.instance.event_at).strftime('%Y-%m-%dT%H:%M')
                field.label = 'Event date and time'
                field.help_text = 'Select the event date and time using the calendar and clock controls (IST). Optional.'
            if name == 'starts_at':
                field.widget = forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'cm-input'}, format='%Y-%m-%dT%H:%M')
                field.input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S']
                if self.instance and self.instance.pk and self.instance.starts_at:
                    field.initial = timezone.localtime(self.instance.starts_at).strftime('%Y-%m-%dT%H:%M')
            if name in ('deadline', 'joining_date', 'show_on', 'recurrence_until'):
                field.widget = forms.DateInput(attrs={'type': 'date', 'class': 'cm-input'}, format='%Y-%m-%d')
                field.input_formats = ['%Y-%m-%d']
                val = getattr(self.instance, name, None)
                if val:
                    field.initial = val.strftime('%Y-%m-%d')
        # Publishing is controlled by the three clear action buttons, not a checkbox.
        self.fields.pop('is_published', None)
        if 'display_order' in self.fields:
            self.fields['display_order'].label = 'Display priority (optional)'
            self.fields['display_order'].help_text = '0 is the default. Lower numbers appear first.'
        if 'published_at' in self.fields:
            self.fields['published_at'].label = 'Effective from / scheduled publishing date and time'
            self.fields['published_at'].required = False
            self.fields['published_at'].help_text = 'Only needed if you click Schedule. Publish now uses the current time.'
        for key in ('image', 'photo', 'file', 'cover_image', 'attachment'):
            if key in self.fields:
                if key in ('image', 'photo'):
                    self.fields[key].widget.attrs['accept'] = 'image/png,image/jpeg,image/webp,image/gif,.webp'
                self.fields[key].widget.attrs['data-upload-preview'] = '1'
                self.fields[key].help_text = 'Maximum 10 MB. Images: JPG/PNG/WebP. Documents: PDF, Word, Excel or PowerPoint.'
        self._attachment_hint()

    def _attachment_hint(self):
        if 'attachment' in self.fields:
            self.fields['attachment'].label = 'Attach a document (optional)'
            self.fields['attachment'].help_text = 'For a circular, attach the circular itself here. PDF, Word, Excel or PowerPoint, up to 10 MB. Employees can open or download it.'

    def clean(self):
        data = super().clean()
        for field_name in ('image', 'photo', 'file', 'cover_image', 'attachment'):
            uploaded = data.get(field_name)
            if uploaded and hasattr(uploaded, 'size'):
                if uploaded.size > (MAX_VIDEO_UPLOAD if field_name == 'file' and data.get('kind') in Resource.VIDEO_KINDS else MAX_UPLOAD):
                    self.add_error(field_name, 'Video files must be 100 MB or smaller; other files must be 10 MB or smaller.')
                if field_name in ('file', 'attachment'):
                    import os
                    ext = os.path.splitext(uploaded.name)[1].lower()
                    if ext not in (VIDEO_EXTENSIONS if (field_name == 'file' and data.get('kind') in Resource.VIDEO_KINDS) else ALLOWED_EXTENSIONS):
                        self.add_error(field_name, 'For videos, upload MP4 or WebM. Other resources accept PDF, Office, PNG, JPG, JPEG or WebP.')
                elif field_name in ('image', 'photo', 'cover_image'):
                    from django.core.files.images import get_image_dimensions
                    try:
                        get_image_dimensions(uploaded)
                    except Exception:
                        self.add_error(field_name, 'Please upload a valid image.')
        return data


class AnnouncementForm(FriendlyForm):
    def clean(self):
        data = super().clean()
        if (data.get('category') or self.instance.category) == 'gallery' and not (data.get('image') or getattr(self.instance, 'image', None)):
            self.add_error('image', 'Please upload a photograph for a gallery entry.')
        expiry = data.get('expires_at')
        published = data.get('published_at')
        if expiry and published and expiry <= published:
            self.add_error('expires_at', 'Expiry must be later than the scheduled publication time.')
        return data

    class Meta:
        model = Announcement
        fields = ('title', 'category', 'album', 'summary', 'body', 'image', 'attachment', 'event_at', 'event_location', 'priority', 'is_pinned', 'expires_at', 'title_hi', 'summary_hi', 'body_hi', 'is_published', 'published_at', 'display_order')


class ResourceForm(FriendlyForm):
    class Meta:
        model = Resource
        fields = ('title', 'kind', 'department', 'summary', 'version', 'version_note', 'requires_ack', 'cover_image', 'file', 'external_url', 'expires_at', 'title_hi', 'summary_hi', 'is_published', 'published_at', 'display_order')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'file' in self.fields:
            self.fields['file'].widget.attrs['accept'] = '.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.png,.jpg,.jpeg,.webp,.mp4,.webm'
            self.fields['file'].help_text = 'Upload PDF, Office document or image (max 10 MB); videos: MP4/WebM (max 100 MB).'
        if 'external_url' in self.fields:
            self.fields['external_url'] = EmbedURLField(required=False, max_length=900, label=self.fields['external_url'].label,
                help_text='For videos: paste the link, or the whole embed code (the <iframe ...> text from SharePoint / Stream / YouTube / Vimeo). It then plays right here in the portal, and the video stays on its own site, not on this server. A plain SharePoint share link opens in a new tab, so use "Embed" there.')
        if 'cover_image' in self.fields:
            self.fields['cover_image'].widget.attrs['accept'] = '.png,.jpg,.jpeg,.webp'
            self.fields['cover_image'].help_text = 'Thumbnail shown on the card: PNG, JPG, JPEG or WebP (max 10 MB). For YouTube links it is picked up automatically; for OneDrive, SharePoint and other links, upload one.'

    def clean(self):
        data = super().clean()
        if not data.get('file') and not data.get('external_url') and not getattr(self.instance, 'file', None):
            raise ValidationError('Please upload a file or provide a link.')
        expiry, effective = data.get('expires_at'), data.get('published_at')
        if expiry and effective and expiry <= effective:
            self.add_error('expires_at', 'The expiry must be later than the effective (publishing) date and time.')
        elif expiry and not effective and expiry <= timezone.now():
            self.add_error('expires_at', 'The expiry date and time must be in the future.')
        return data


class JobOpeningForm(FriendlyForm):
    class Meta:
        model = JobOpening
        fields = ('title', 'department', 'location', 'employment_type', 'apply_url', 'deadline', 'summary', 'title_hi', 'summary_hi', 'is_published', 'published_at', 'display_order')


class NewJoinerForm(FriendlyForm):
    def clean_introduction_document(self):
        uploaded = self.cleaned_data.get('introduction_document')
        if not uploaded:
            return uploaded
        from pathlib import Path
        suffix = Path(uploaded.name).suffix.lower()
        if suffix not in {'.pdf', '.png', '.jpg', '.jpeg', '.webp'}:
            raise forms.ValidationError('Upload a PDF or image (PNG, JPG, JPEG, WebP).')
        if uploaded.size > 15 * 1024 * 1024:
            raise forms.ValidationError('Introduction document must be 15 MB or smaller.')
        return uploaded

    class Meta:
        model = NewJoiner
        fields = ('employee_name', 'designation', 'department', 'location', 'joining_date', 'photo', 'introduction_document', 'title', 'summary', 'title_hi', 'summary_hi', 'is_published', 'published_at', 'display_order')


class EventForm(FriendlyForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['recurrence'].label = 'Repeats'
        self.fields['recurrence_until'].label = 'Repeat until (optional)'
        self.fields['remind_before_minutes'].label = 'Send a reminder'
        self.fields['remind_audience'].label = 'Remind'
        self.fields['remind_audience'].help_text = 'Only used when attend / decline is on. Events without it remind everyone who has notifications on.'
        self.fields['starts_at'].label = 'Starts (first date and time)'

    def clean(self):
        data = super().clean()
        start, until = data.get('starts_at'), data.get('recurrence_until')
        if until and start and until < timezone.localtime(start).date():
            self.add_error('recurrence_until', 'The last repeat day cannot be before the first event.')
        if data.get('recurrence') == 'none':
            data['recurrence_until'] = None
        return data

    class Meta:
        model = Event
        fields = ('title', 'starts_at', 'location', 'meeting_link', 'summary', 'image', 'recurrence', 'recurrence_until',
                  'requires_rsvp', 'remind_before_minutes', 'remind_audience', 'title_hi', 'summary_hi', 'is_published', 'published_at', 'display_order')


class DailyThoughtForm(FriendlyForm):
    class Meta:
        model = DailyThought
        fields = ('title', 'author', 'show_on', 'summary', 'title_hi', 'summary_hi', 'is_published', 'published_at', 'display_order')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['title'].label = 'Thought of the day'
        self.fields['title'].help_text = 'The quote or message shown to employees (up to 220 characters).'
        self.fields['summary'].label = 'Meaning / note (optional)'
