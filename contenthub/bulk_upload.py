"""Content Manager: add many items at once from an Excel (.xlsx) or CSV file.

One generic engine serves every section (Rewards & Recognition, New Joiners, News, Policies & Documents, Jobs, Events,
Thought of the Day). Each row goes through the SAME form and the SAME rules as the "Add new" screen, so file types,
sizes, required fields and the approval workflow cannot be bypassed:

* people without publish rights can only save drafts or send them for approval;
* anything already in the portal (same title, date ...) is skipped, so uploading the same file twice adds nothing;
* a bad row never blocks the good ones. Every skipped row is reported with its row number and the reason.

Pictures and documents cannot live inside Excel, so the sheet holds the FILE NAME and an optional ZIP holds the files.
"""
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import PurePosixPath

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

MAX_BYTES = 5 * 1024 * 1024
MAX_UNZIPPED_SHEET = 30 * 1024 * 1024
MAX_ZIP_BYTES = 150 * 1024 * 1024
MAX_ZIP_FILES = 600
MAX_ROWS = 200
PUBLISH_LIMIT_NEWS = 10            # publishing more notices at once would flood everybody's phone with pop-ups
EXAMPLE_MARK = 'example:'          # sample rows start with this and are ignored on upload


class UploadProblem(Exception):
    """The file cannot be used at all; the message is written for the administrator."""


@dataclass
class Col:
    name: str                      # form field name
    header: str                    # heading in the sample file
    required: bool = False
    kind: str = 'text'             # text | date | datetime | datetime_time | bool | choice | file | int
    note: str = ''
    example: str = ''
    choices: list = field(default_factory=list)     # [(value, label)]
    aliases: tuple = ()


@dataclass
class Spec:
    key: str
    label: str
    slug: str                      # content-manager section slug (also used for the audit trail); '' for recognition
    cols: list
    lead: str = ''
    natural_key: tuple = ()        # form fields that identify "the same item"
    title_from: str = ''           # fill `title` from this column when the sheet has no title (New Joiners)
    where: str = ''                # plain words: which portal page the items appear on
    portal: str = ''               # that page's address on the employee portal


def _choices(model, name):
    return list(model._meta.get_field(name).choices)


def _specs():
    from portal.models import Award
    from .models import Announcement, Event, JobOpening, NewJoiner, Resource
    return {
        'recognition': Spec('recognition', 'Rewards & Recognition', '', [
            Col('person_name', 'Name', True, example='Example: Asha Verma', aliases=('employeename', 'person', 'employee', 'awardee')),
            Col('designation', 'Designation', example='Senior Executive'),
            Col('department', 'Department', example='Finance'),
            Col('category', 'Award category', note='For example Spot Reward or Kaizen Star.', example='Spot Reward', aliases=('award', 'awardname', 'reward')),
            Col('description', 'What they did', note='Optional.', example='Closed the month-end books two days early.', aliases=('description', 'reason', 'citation', 'details')),
            Col('image', 'Photo file name', kind='file', note='Optional. The name of the picture inside the ZIP, e.g. asha.jpg.', example='asha.jpg', aliases=('photo', 'image', 'picture')),
        ], 'Adds recognition cards to the Rewards & Recognition wall.', ('person_name', 'category', 'description'), where='Rewards & Recognition page', portal='/recognition/'),

        'joiners': Spec('joiners', 'New Joiners', 'joiners', [
            Col('employee_name', 'Name', True, example='Example: Rohan Mehta', aliases=('employeename', 'fullname')),
            Col('designation', 'Designation', True, example='Sales Executive'),
            Col('department', 'Department', True, example='Sales'),
            Col('location', 'Location', example='Mumbai'),
            Col('joining_date', 'Joining date', True, 'date', 'For example 15-Jan-2026 or 15/01/2026.', '15-Jan-2026', aliases=('dateofjoining', 'doj', 'joinedon')),
            Col('summary', 'Short introduction', note='Optional.', example='Joins the Mumbai sales team.', aliases=('introduction', 'about', 'bio')),
            Col('photo', 'Photo file name', kind='file', note='Optional. Picture inside the ZIP.', example='rohan.jpg', aliases=('image', 'picture')),
            Col('introduction_document', 'Introduction document file name', kind='file', note='Optional. PDF or picture inside the ZIP.', example='rohan_profile.pdf', aliases=('document', 'profile', 'introductiondoc')),
        ], 'Welcomes new colleagues on the New Joiners page.', ('employee_name', 'joining_date'), title_from='employee_name', where='New Joiners page', portal='/joiners/'),

        'announcements': Spec('announcements', 'News & Announcements', 'announcements', [
            Col('title', 'Title', True, example='Example: Office closed on Diwali', aliases=('heading', 'headline')),
            Col('category', 'Category', kind='choice', choices=[c for c in _choices(Announcement, 'category') if c[0] != 'gallery'], note='News, Announcement, Leadership Message, Circular or Recognition. Empty = Company News. (Photos for Life at Vishakha are NOT uploaded here: use the "Life at Vishakha - Photos" upload.)', example='Announcement', aliases=('type',)),
            Col('summary', 'Short summary', example='The office will be closed on 12 November.'),
            Col('body', 'Full text', note='Optional.', aliases=('text', 'content', 'message')),
            Col('priority', 'Priority', kind='choice', choices=_choices(Announcement, 'priority'), note='Normal, Important or Urgent. Empty = Normal.'),
            Col('is_pinned', 'Pin to the top', kind='bool', note='Yes or No.'),
            Col('event_at', 'Event date and time', kind='datetime', note='Optional, e.g. 12-Nov-2026 10:30.'),
            Col('event_location', 'Event location'),
            Col('expires_at', 'Hide after', kind='datetime', note='Optional. It disappears automatically after this date and time.', aliases=('expiry', 'expires', 'expiresat')),
            Col('image', 'Picture file name', kind='file', note='Optional. Picture inside the ZIP.', aliases=('photo', 'picture')),
            Col('attachment', 'Attachment file name', kind='file', note='Optional. PDF or Office file inside the ZIP.', aliases=('document', 'file')),
        ], 'Company news, notices and circulars.', ('title', 'category'), where='News & Announcements page', portal='/news/'),

        'resources': Spec('resources', 'Policies & Documents', 'resources', [
            Col('title', 'Title', True, example='Example: Leave Policy 2026', aliases=('name', 'heading')),
            Col('kind', 'Type', True, 'choice', choices=[c for c in _choices(Resource, 'kind') if c[0] not in Resource.LIFE_VIDEO_KINDS], note='Policy, Document, Brochure, Policy Videos, Training Content ... (the full list is in the Instructions sheet). Corporate films and event videos are NOT uploaded here: use the "Life at Vishakha - Videos" upload.', example='Policy', aliases=('category',)),
            Col('department', 'Department', example='HR'),
            Col('summary', 'Short description', example='Rules for taking leave.', aliases=('description',)),
            Col('file', 'File name', kind='file', note='The PDF / Office file / video inside the ZIP. Give this OR a link.', example='leave_policy.pdf', aliases=('document', 'attachment')),
            Col('external_url', 'Link', note='A web link (YouTube, OneDrive, SharePoint ...). Give this OR a file.', aliases=('url', 'weblink', 'externallink')),
            Col('cover_image', 'Cover picture file name', kind='file', note='Optional picture inside the ZIP.', aliases=('cover', 'thumbnail')),
            Col('expires_at', 'Available until', kind='datetime', note='Optional. Hidden automatically after this date and time.', aliases=('expiry', 'expires')),
        ], 'Policies, forms, brochures, policy videos, training and other documents.', ('title', 'kind'), where='Documents page (depends on the Type)', portal='/documents/'),

        'life_videos': Spec('life_videos', 'Life at Vishakha - Videos', 'resources', [
            Col('title', 'Title', True, example='Example: Annual Day 2026 highlights', aliases=('name', 'heading')),
            Col('kind', 'Type', True, 'choice', choices=[c for c in _choices(Resource, 'kind') if c[0] in Resource.LIFE_VIDEO_KINDS], note='Corporate Films or Event Videos.', example='Event Videos', aliases=('category',)),
            Col('summary', 'Short description', example='Highlights of our Annual Day.', aliases=('description',)),
            Col('file', 'File name', kind='file', note='The video file inside the ZIP. Give this OR a link.', example='annual_day.mp4', aliases=('document', 'attachment')),
            Col('external_url', 'Link', note='A web link (YouTube, OneDrive, SharePoint ...). Give this OR a file. Plays inside Vishakha One.', aliases=('url', 'weblink', 'externallink')),
            Col('cover_image', 'Cover picture file name', kind='file', note='Optional picture inside the ZIP.', aliases=('cover', 'thumbnail')),
        ], 'Corporate films and event videos for the Life at Vishakha page.', ('title', 'kind'), where='Life at Vishakha page, under Videos', portal='/life/'),

        'jobs': Spec('jobs', 'Job Openings', 'jobs', [
            Col('title', 'Job title', True, example='Example: Accounts Executive', aliases=('position', 'role')),
            Col('department', 'Department', True, example='Finance'),
            Col('location', 'Location', True, example='Ahmedabad'),
            Col('employment_type', 'Employment type', note='Full-time, Part-time, Contract ... Empty = Full-time.', example='Full-time', aliases=('type',)),
            Col('apply_url', 'Apply link', note='Optional web link.', aliases=('applylink', 'url')),
            Col('deadline', 'Last date to apply', kind='date', note='Optional.', example='30-Jun-2026', aliases=('lastdate', 'closingdate')),
            Col('summary', 'Short description', aliases=('description',)),
        ], 'Internal vacancies on the Careers page.', ('title', 'department'), where='Careers page', portal='/careers/'),

        'events': Spec('events', 'Events', 'events', [
            Col('title', 'Event name', True, example='Example: Town Hall', aliases=('title', 'name', 'event')),
            Col('starts_at', 'Starts on', True, 'datetime_time', 'Date and time, e.g. 20-Mar-2026 16:00.', '20-Mar-2026 16:00', aliases=('start', 'date', 'datetime', 'startsat')),
            Col('location', 'Location', example='Auditorium'),
            Col('meeting_link', 'Online meeting link', note='Optional (Teams, Meet ...).'),
            Col('summary', 'Short description', aliases=('description',)),
            Col('recurrence', 'Repeats', kind='choice', choices=_choices(Event, 'recurrence'), note='Does not repeat, Every working day, Every week, Every 2 weeks, Every month. Empty = does not repeat.'),
            Col('recurrence_until', 'Repeat until', kind='date', note='Optional last day for a repeating event.'),
            Col('requires_rsvp', 'Ask employees to attend or decline', kind='bool', note='Yes only if you need to know who is coming. Empty = No.', example='No', aliases=('rsvp', 'attend', 'registration')),
            Col('remind_before_minutes', 'Reminder (minutes before)', kind='int', note='0 = no reminder; 15, 30, 60, 180 or 1440. Empty = 60.', aliases=('reminder',)),
            Col('image', 'Picture file name', kind='file', note='Optional picture inside the ZIP.', aliases=('photo', 'picture')),
        ], 'Events, meetings and activities. Attend / Decline buttons appear only where you say Yes.', ('title', 'starts_at'), where='Events & Activities page', portal='/events/'),

        'thoughts': Spec('thoughts', 'Thought of the Day', 'thoughts', [
            Col('title', 'Thought', True, example='Example: Well begun is half done.', aliases=('quote', 'thought', 'message')),
            Col('author', 'Said by', example='Aristotle'),
            Col('show_on', 'Show on (date)', True, 'date', 'The day it appears on the home page.', '01-Apr-2026', aliases=('date', 'day', 'showon')),
            Col('summary', 'Meaning / note', note='Optional.', aliases=('note', 'meaning')),
        ], 'One thought for each day on the employee home page.', ('title', 'show_on'), where='Home page, Thought of the Day', portal='/'),
    }


PHOTOS_WHERE = 'Life at Vishakha page, under Photos'

# Where each document "Type" appears on the employee portal (shown to the content manager)
KIND_WHERE = [
    ('Policy, Document', 'Documents page (policies and forms)'),
    ('Brochure, Presentations, Approved Brand Material', 'Documents page, brochures and brand material'),
    ('Policy Videos, Training Content', 'Documents page, videos shelf (also on the home page)'),
    ('Vishakha Insider', 'Vishakha Insider on the home page'),
    ('Bank Benefits', 'Bank benefits on the home page'),
    ('Employee Benefit, Benefits Guidance & FAQs', 'Benefits & Offers page'),
    ('Canteen Menu', 'Canteen Menu page'),
    ('Holiday Calendar', 'Holiday Calendar page'),
    ('CSR Homepage Banner', 'CSR banner on the home page'),
    ('Corporate Films, Event Videos', 'Life at Vishakha page, Videos (use the Life at Vishakha - Videos upload)'),
]

_SPECS = None


def specs():
    global _SPECS
    if _SPECS is None:
        _SPECS = _specs()
    return _SPECS


# ------------------------------------------------------------------ permissions
def _model(spec):
    from portal.models import Award
    from .manager_views import SECTIONS
    return Award if spec.key == 'recognition' else SECTIONS[spec.slug]['model']


def can_add(user, spec):
    from .manager_views import allowed
    return bool(user.is_active and allowed(user, _model(spec), 'add'))


def can_publish(user, spec):
    from .manager_views import may_publish
    if spec.key == 'recognition':
        return bool(user.is_active and (user.is_superuser or user.has_perm('portal.change_award')))
    return may_publish(user, _model(spec))


# ------------------------------------------------------------------ reading the sheet
def _clean(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r'[ \t]+', ' ', str(v)).strip()


def _key(v):
    return re.sub(r'[^a-z0-9]', '', str(v or '').lower())


def _read_xlsx(data):
    if openpyxl is None:
        raise UploadProblem('Excel files are not enabled on this server yet. Please save the file as CSV and upload that.')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_SHEET:
                raise UploadProblem('This Excel file is unexpectedly large. Please use the sample file.')
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except UploadProblem:
        raise
    except Exception:
        raise UploadProblem('This does not look like a valid Excel (.xlsx) file. Please use the sample file.')
    try:
        sheets = list(wb.worksheets)
        pick = next((s for s in sheets if _key(s.title) in ('upload', 'data', 'sheet1')), None) or sheets[-1 if len(sheets) > 1 and _key(sheets[0].title).startswith('instruction') else 0]
        return [list(r) for r in pick.iter_rows(values_only=True, max_row=MAX_ROWS * 3 + 20)]
    finally:
        wb.close()


def _read_csv(data):
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('cp1252', errors='replace')
    first = text.splitlines()[0] if text.strip() else ''
    delim = max((',', ';', '\t'), key=first.count)
    return [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)][:MAX_ROWS * 3 + 20]


def read_table(filename, data):
    name = (filename or '').lower()
    if len(data) > MAX_BYTES:
        raise UploadProblem('The file is larger than 5 MB. Pictures and documents go in the ZIP, not in the sheet.')
    if name.endswith('.xlsx'):
        return _read_xlsx(data)
    if name.endswith('.csv'):
        return _read_csv(data)
    raise UploadProblem('Please upload an Excel (.xlsx) or CSV (.csv) file. Download the sample file to see the format.')


def _header(spec, rows):
    """(index of the heading row, {column number: Col}) for the first rows that contain every required heading."""
    lookup = {}
    for col in spec.cols:
        for k in {_key(col.header), _key(col.name), *map(_key, col.aliases)}:
            lookup.setdefault(k, col)
    for i, row in enumerate(rows[:15]):
        mapping, seen = {}, set()
        for c, cell in enumerate(row):
            col = lookup.get(_key(cell))
            if col and col.name not in seen:
                mapping[c] = col
                seen.add(col.name)
        if all(col.name in seen for col in spec.cols if col.required):
            return i, mapping
    missing = ', '.join(c.header for c in spec.cols if c.required)
    raise UploadProblem(f'Could not find the table. Row 1 must have the headings; the required ones are: {missing}. Download the sample file.')


# ------------------------------------------------------------------ cell parsing
_DATE_FORMATS = ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%d.%m.%Y', '%d-%b-%Y', '%d %b %Y', '%d-%B-%Y', '%d %B %Y', '%d-%b-%y', '%d/%m/%y',
                 '%d %b, %Y', '%d %B, %Y', '%b %d, %Y', '%B %d, %Y')
_TIME_FORMATS = ('%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M%p', '%I %p', '%I%p')


def _serial(v):
    return datetime(1899, 12, 30) + timedelta(days=float(v))


def parse_date(value):
    """date or None."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and 20000 < value < 80000:
        return _serial(value).date()
    text = _clean(value)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def parse_datetime(value):
    """(datetime, has_time) or (None, False)."""
    if isinstance(value, datetime):
        return value, bool(value.hour or value.minute or value.second)
    if isinstance(value, date):
        return datetime.combine(value, time(0, 0)), False
    if isinstance(value, (int, float)) and 20000 < value < 80000:
        d = _serial(value)
        return d.replace(microsecond=0), bool(value % 1)
    text = _clean(value)
    if not text:
        return None, False
    d = parse_date(text)
    if d:
        return datetime.combine(d, time(0, 0)), False
    m = re.match(r'^(.*?)[ T]+(\d{1,2}(?::\d{2}){0,2}\s*(?:[AaPp][Mm])?)$', text)
    if m:
        d = parse_date(m.group(1))
        t = re.sub(r'\s+', ' ', m.group(2).upper()).replace('AM', ' AM').replace('PM', ' PM').replace('  ', ' ').strip()
        for fmt in _TIME_FORMATS:
            try:
                return datetime.combine(d, datetime.strptime(t, fmt).time()), True
            except (ValueError, TypeError):
                pass
    return None, False


_TRUE = {'yes', 'y', 'true', '1', 'on', 'x', 'haan', 'ha'}
_FALSE = {'no', 'n', 'false', '0', 'off', ''}


def parse_bool(value):
    k = _clean(value).lower()
    if k in _TRUE:
        return True
    if k in _FALSE:
        return False
    return None


def match_choice(value, choices):
    k = _key(value)
    for stored, label in choices:
        if k in (_key(stored), _key(label)):
            return stored
    return None


# ------------------------------------------------------------------ the ZIP of files
class Files:
    def __init__(self, zip_file=None):
        self.items = {}
        if zip_file is None:
            return
        data = zip_file.read()
        if len(data) > MAX_ZIP_BYTES:
            raise UploadProblem('The ZIP is larger than 150 MB. Upload fewer files at a time.')
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise UploadProblem('The files upload is not a valid ZIP. Put the pictures and documents in one .zip file.')
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_ZIP_FILES or sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise UploadProblem('The ZIP holds too many or too large files. Upload them in smaller batches.')
        for info in infos:
            base = PurePosixPath(info.filename.replace('\\', '/')).name
            if not base or base.startswith('.') or '__MACOSX' in info.filename:
                continue
            self.items.setdefault(base.lower(), (base, info, z))

    def get(self, name):
        entry = self.items.get(PurePosixPath(_clean(name).replace('\\', '/')).name.lower())
        if entry is None:
            return None
        base, info, z = entry
        return SimpleUploadedFile(base, z.read(info))


# ------------------------------------------------------------------ one row -> form data
@dataclass
class Report:
    created: list = field(default_factory=list)        # labels
    skipped: list = field(default_factory=list)        # (row number, label, reason)
    duplicates: list = field(default_factory=list)
    checked_only: bool = False
    warnings: list = field(default_factory=list)


def _row_data(spec, mapping, row, files):
    """-> (data, file_dict, problems). Raises nothing; every problem becomes text."""
    data, uploads, problems = {}, {}, []
    bad = set()
    for c, col in mapping.items():
        before = len(problems)
        raw = row[c] if c < len(row) else None
        text = _clean(raw)
        if not text:
            if col.required:
                problems.append(f'"{col.header}" is empty.')
                bad.add(col.name)
            continue
        if col.kind == 'date':
            d = parse_date(raw)
            if d is None:
                problems.append(f'"{col.header}": the date "{text}" was not understood (use e.g. 15-Jan-2026).')
            else:
                data[col.name] = d.isoformat()
        elif col.kind in ('datetime', 'datetime_time'):
            dt, has_time = parse_datetime(raw)
            if dt is None:
                problems.append(f'"{col.header}": the date and time "{text}" was not understood (use e.g. 20-Mar-2026 16:00).')
            elif col.kind == 'datetime_time' and not has_time:
                problems.append(f'"{col.header}": add the time too, e.g. {dt:%d-%b-%Y} 16:00.')
            else:
                data[col.name] = dt.strftime('%Y-%m-%d %H:%M:%S')
        elif col.kind == 'bool':
            b = parse_bool(raw)
            if b is None:
                problems.append(f'"{col.header}": write Yes or No.')
            elif b:
                data[col.name] = 'on'
        elif col.kind == 'choice':
            stored = match_choice(text, col.choices)
            if stored is None:
                problems.append(f'"{col.header}": "{text}" is not one of: ' + ', '.join(str(label) for _, label in col.choices[:20]) + '.')
            else:
                data[col.name] = stored
        elif col.kind == 'int':
            if not re.fullmatch(r'\d{1,6}', text.split('.')[0]):
                problems.append(f'"{col.header}": write a whole number.')
            else:
                data[col.name] = text.split('.')[0]
        elif col.kind == 'file':
            f = files.get(text)
            if f is None:
                problems.append(f'"{col.header}": the file "{text}" was not found in the ZIP.' if files.items else f'"{col.header}": "{text}" needs the ZIP of files (upload it together with the sheet).')
            else:
                uploads[col.name] = f
        else:
            data[col.name] = text
        if len(problems) > before:
            bad.add(col.name)
    return data, uploads, problems, bad


def _fill_defaults(form_class, model, data):
    """Cells left empty get the same starting value the "Add new" screen shows (Display priority 0, Full-time, Company News ...).
    Dates are never guessed."""
    for name in form_class.base_fields:
        if name in data:
            continue
        try:
            mf = model._meta.get_field(name)
        except Exception:
            continue
        if mf.has_default() and mf.get_internal_type() in ('CharField', 'PositiveIntegerField', 'IntegerField'):
            data[name] = str(mf.get_default())


def _already_exists(spec, model, cleaned):
    """True when an item with the same identifying values is already in the portal."""
    if not spec.natural_key:
        return False
    lookup = {}
    for k in spec.natural_key:
        v = cleaned.get(k)
        if v in (None, ''):
            lookup[k] = v if isinstance(v, bool) else ''
        else:
            lookup[k] = v
    if 'starts_at' in lookup:
        lookup['starts_at'] = cleaned.get('starts_at')
    return model.objects.filter(**lookup).exists()


def _form_class(spec):
    from .admin_tools import AwardForm
    from .manager_views import SECTIONS
    return AwardForm if spec.key == 'recognition' else SECTIONS[spec.slug]['form']


def _save_new(user, spec, model, form, mode, now):
    """Save one validated row as draft / pending / published, with the same audit and notification as the Add screen."""
    from .manager_views import audit, notify_approvers
    with transaction.atomic():
        record = form.save(commit=False)
        if spec.key == 'recognition':
            record.created_by = user
            record.is_published = (mode == 'publish')
            record.save()
        else:
            record.is_published = False
            record.reviewed_by = None
            record.reviewed_at = None
            if mode == 'publish':
                record.approval_status, record.is_published = 'approved', True
                record.published_at, record.reviewed_by, record.reviewed_at = now, user, now
            elif mode == 'submit':
                record.approval_status, record.submitted_by, record.submitted_at = 'pending', user, now
            else:
                record.approval_status = 'draft'
            record.save()
            form.save_m2m()
            audit(user, spec.slug, record, {'draft': 'draft_saved', 'submit': 'submitted', 'publish': 'published'}[mode], 'Added by bulk upload')
            if mode == 'submit':
                notify_approvers(user, spec.slug, model, record, 'pending')


MAX_PHOTOS = 60
PHOTO_TYPES = ('.jpg', '.jpeg', '.png', '.webp', '.gif')


def run_photos(user, uploads, caption='', mode='draft', check_only=False):
    """Add each picture as a Gallery post ("Life at Vishakha"). No Excel needed. The title is the caption, or the file name."""
    spec = specs()['announcements']
    model = _model(spec)
    if not can_add(user, spec):
        raise UploadProblem('You do not have permission to add this kind of content.')
    if mode not in ('draft', 'submit', 'publish'):
        mode = 'draft'
    if mode == 'publish' and not can_publish(user, spec):
        raise UploadProblem('Only an approver can publish straight away. Choose "Save as drafts" or "Send for approval".')
    if mode == 'submit' and can_publish(user, spec):
        mode = 'draft'
    uploads = [u for u in uploads if u.name]
    if not uploads:
        raise UploadProblem('Please choose at least one picture.')
    if len(uploads) > MAX_PHOTOS:
        raise UploadProblem(f'You chose {len(uploads)} pictures. Please upload at most {MAX_PHOTOS} at a time.')
    form_class = _form_class(spec)
    report = Report(checked_only=check_only)
    now = timezone.now()
    caption = _clean(caption)[:150]
    for n, up in enumerate(uploads, start=1):
        stem = PurePosixPath(up.name.replace('\\', '/')).stem
        nice = re.sub(r'[_\-]+', ' ', stem).strip() or f'Photo {n}'
        title = (f'{caption} {n}' if caption and len(uploads) > 1 else caption) or nice[:150]
        if not up.name.lower().endswith(PHOTO_TYPES):
            report.skipped.append((n, up.name, 'This is not a picture (use JPG, PNG, WebP or GIF).'))
            continue
        data = {'title': title, 'category': 'gallery', 'summary': '', 'priority': 'normal'}
        _fill_defaults(form_class, model, data)
        form = form_class(data, {'image': SimpleUploadedFile(up.name, up.read())})
        if not form.is_valid():
            report.skipped.append((n, up.name, ' '.join(dict.fromkeys(f'{e}' for errs in form.errors.values() for e in errs))))
            continue
        if _already_exists(spec, model, form.cleaned_data):
            report.duplicates.append((n, title))
            continue
        if not check_only:
            _save_new(user, spec, model, form, mode, now)
        report.created.append(title)
    return report


def run(user, spec, filename, sheet_bytes, zip_file=None, mode='draft', check_only=False):
    """Read the sheet and add (or, for check_only, just check) its rows. Returns a Report."""
    from .manager_views import SECTIONS, audit, is_policy_editor, notify_approvers
    model = _model(spec)
    if not can_add(user, spec):
        raise UploadProblem('You do not have permission to add this kind of content.')
    if mode not in ('draft', 'submit', 'publish'):
        mode = 'draft'
    if mode == 'publish' and not can_publish(user, spec):
        raise UploadProblem('Only an approver can publish straight away. Choose "Save as drafts" or "Send for approval".')
    if mode == 'submit' and (spec.key == 'recognition' or can_publish(user, spec)):
        mode = 'draft'      # no approval step exists for this section / approvers do not submit to themselves

    rows = read_table(filename, sheet_bytes)
    start, mapping = _header(spec, rows)
    files = Files(zip_file)
    form_class = _form_class(spec)
    report = Report(checked_only=check_only)
    policy_only = spec.slug == 'resources' and is_policy_editor(user)
    now = timezone.now()

    body = []
    for n, row in enumerate(rows[start + 1:], start=start + 2):
        cells = [_clean(row[c]) if c < len(row) else '' for c in mapping]
        if not any(cells):
            continue
        first = next((x for x in cells if x), '')
        if first.lower().startswith(EXAMPLE_MARK):
            continue
        body.append((n, row))
    if not body:
        raise UploadProblem('The sheet has no rows to upload. (Rows starting with "Example:" are ignored.)')
    if len(body) > MAX_ROWS:
        raise UploadProblem(f'The sheet has {len(body)} rows. Please upload at most {MAX_ROWS} at a time.')
    if spec.key == 'announcements' and mode == 'publish' and len(body) > PUBLISH_LIMIT_NEWS:
        raise UploadProblem(f'Each published notice sends a pop-up to every employee, so no more than {PUBLISH_LIMIT_NEWS} can be published at once. '
                            'Save them as drafts (or send for approval) and publish them one by one.')

    seen = set()
    for n, row in body:
        data, uploads, problems, bad = _row_data(spec, mapping, row, files)
        label = next((data.get(k) for k in ('person_name', 'employee_name', 'title') if data.get(k)), f'Row {n}')
        if spec.title_from and not data.get('title') and data.get(spec.title_from):
            data['title'] = f'Welcome {data[spec.title_from]}'
        if policy_only and data.get('kind') and data['kind'] != 'policy':
            problems.append('Your role can add policies only.')
        if spec.key == 'recognition':
            data['is_published'] = 'on' if mode == 'publish' else ''
        _fill_defaults(form_class, model, data)
        form = form_class(data, uploads)
        if not problems and form.is_valid():
            ident = tuple(str(form.cleaned_data.get(k)) for k in spec.natural_key)
            if ident in seen or _already_exists(spec, model, form.cleaned_data):
                report.duplicates.append((n, label))
                continue
            seen.add(ident)
            if check_only:
                report.created.append(label)
                continue
            _save_new(user, spec, model, form, mode, now)
            report.created.append(label)
        else:
            for field_name, errs in form.errors.items():
                if field_name in bad:
                    continue            # already explained in plain words above
                head = next((c.header for c in spec.cols if c.name == field_name), field_name.replace('_', ' ').capitalize())
                problems.extend(f'{head}: {e}' if field_name != '__all__' else e for e in errs)
            report.skipped.append((n, label, ' '.join(dict.fromkeys(problems))))
    return report


# ------------------------------------------------------------------ the sample file
def sample_rows(spec):
    row = [c.example for c in spec.cols]
    return [c.header for c in spec.cols], [row]


def instructions(spec):
    lines = [f'Bulk upload: {spec.label}', '', spec.lead, '',
             'How to use this file',
             '1. Go to the "Upload" sheet. Row 1 holds the headings. Do not rename the headings or delete the required ones.',
             '2. Replace the example row with your own rows (one item per row). Rows starting with "Example:" are ignored.',
             f'3. You can upload up to {MAX_ROWS} rows at a time.',
             '4. Pictures and documents: put them all in ONE .zip file and write each file\'s name in the sheet (for example asha.jpg). Upload the ZIP together with the sheet.',
             '5. On the upload page choose whether to save as drafts, send for approval, or publish (approvers only). Drafts are the safest choice.',
             '6. Uploading the same sheet twice does not create duplicates: items that already exist are skipped.',
             '', 'Columns']
    for c in spec.cols:
        extra = ' (required)' if c.required else ''
        lines.append(f'- {c.header}{extra}: {c.note or "Free text."}')
        if c.kind == 'choice':
            lines.append('    Allowed: ' + ', '.join(str(label) for _, label in c.choices))
    return lines


def sample_file(spec, fmt='xlsx'):
    head, rows = sample_rows(spec)
    if fmt == 'xlsx' and openpyxl is not None:
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Instructions'
        for line in instructions(spec):
            ws.append([line])
        ws['A1'].font = Font(bold=True, size=14)
        ws.column_dimensions['A'].width = 110
        up = wb.create_sheet('Upload')
        up.append(head)
        for r in rows:
            up.append(r)
        for i, c in enumerate(spec.cols, start=1):
            cell = up.cell(row=1, column=i)
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='C0392B' if c.required else '5B6770')
            up.column_dimensions[cell.column_letter].width = max(18, len(c.header) + 6)
        up.freeze_panes = 'A2'
        wb.active = 1
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue(), f'bulk_upload_{spec.key}_sample.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(head)
    w.writerows(rows)
    return ('﻿' + out.getvalue()).encode('utf-8'), f'bulk_upload_{spec.key}_sample.csv', 'text/csv; charset=utf-8'
