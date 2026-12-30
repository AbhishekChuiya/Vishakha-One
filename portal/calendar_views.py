"""Events calendar (month view) and "Add to my calendar" (.ics file) for the employee portal."""
import calendar
import hashlib
import hmac
from datetime import date, datetime, time, timedelta, timezone as dt_timezone

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from contenthub.models import Event

from . import events as event_helpers


def _month(text):
    try:
        y, m = (int(p) for p in (text or '').split('-'))
        return date(y, m, 1) if 2000 <= y <= 2100 and 1 <= m <= 12 else None
    except (ValueError, TypeError):
        return None


@never_cache
def events_calendar(request):
    today = timezone.localdate()
    first = _month(request.GET.get('m')) or today.replace(day=1)
    last = date(first.year + (first.month == 12), first.month % 12 + 1, 1) - timedelta(days=1)
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(first, time.min), tz)
    end = timezone.make_aware(datetime.combine(last, time.max), tz)
    items = event_helpers.between(start, end, user=request.user)
    by_day = {}
    for i in items:
        by_day.setdefault(i['date'], []).append(i)
    try:
        chosen = date.fromisoformat(request.GET.get('d', ''))
    except ValueError:
        chosen = None
    if chosen is None or not (first <= chosen <= last):
        chosen = today if first <= today <= last else (min(by_day) if by_day else first)
    weeks = []
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month):
        weeks.append([{'date': d, 'in_month': d.month == first.month, 'today': d == today, 'chosen': d == chosen,
                       'events': by_day.get(d, []) if d.month == first.month else []} for d in week])
    prev_m, next_m = (first - timedelta(days=1)).replace(day=1), last + timedelta(days=1)
    feed_url = request.build_absolute_uri(reverse('portal:calendar_feed', args=[feed_token(request.user)]))
    return render(request, 'portal/events_calendar.html', {
        'weeks': weeks, 'first': first, 'chosen': chosen, 'day_items': by_day.get(chosen, []), 'today': today,
        'prev': prev_m.strftime('%Y-%m'), 'next': next_m.strftime('%Y-%m'), 'this_month': today.strftime('%Y-%m'),
        'feed_url': feed_url, 'webcal_url': feed_url.replace('https://', 'webcal://', 1).replace('http://', 'webcal://', 1),
        'weekdays': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], 'total': len(items)})


def _esc(text):
    return (text or '').replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\r', '').replace('\n', '\\n')


def _fold(line):
    out, raw = [], line.encode('utf-8')
    while len(raw) > 74:
        cut = 74
        while cut > 0 and (raw[cut] & 0xC0) == 0x80:      # never split a multi-byte character
            cut -= 1
        out.append(raw[:cut].decode('utf-8'))
        raw = b' ' + raw[cut:]
    out.append(raw.decode('utf-8'))
    return '\r\n'.join(out)


def _utc(d):
    return d.astimezone(dt_timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def _vevent(event, s, now):
    desc = (event.summary or '') + (f'\nJoin: {event.meeting_link}' if event.meeting_link else '')
    lines = ['BEGIN:VEVENT', f'UID:event-{event.pk}-{s.date().isoformat()}@one.vishakha.live', f'DTSTAMP:{_utc(now)}',
             f'DTSTART:{_utc(s)}', f'DTEND:{_utc(s + timedelta(hours=1))}', f'SUMMARY:{_esc(event.title)}']
    if event.location:
        lines.append(f'LOCATION:{_esc(event.location)}')
    if desc.strip():
        lines.append(f'DESCRIPTION:{_esc(desc.strip())}')
    if event.meeting_link:
        lines.append(f'URL:{event.meeting_link}')
    if event.remind_before_minutes:
        lines += ['BEGIN:VALARM', 'ACTION:DISPLAY', f'DESCRIPTION:{_esc(event.title)}', f'TRIGGER:-PT{int(event.remind_before_minutes)}M', 'END:VALARM']
    lines.append('END:VEVENT')
    return lines


def feed_token(user):
    """A private, unguessable link for one person. Changing the password (or the secret key) makes the old link stop working."""
    mac = hmac.new(settings.SECRET_KEY.encode(), f'cal|{user.pk}|{user.password}'.encode(), hashlib.sha256).hexdigest()[:32]
    return f'{user.pk}-{mac}'


def _user_for(token):
    try:
        pk, mac = token.split('-', 1)
        user = get_user_model().objects.filter(pk=int(pk), is_active=True).first()
    except (ValueError, TypeError):
        return None
    return user if user and hmac.compare_digest(feed_token(user), f'{pk}-{mac}') else None


@never_cache
def calendar_feed(request, token):
    """The calendar a person subscribes to once: every upcoming event stays in Outlook / iPhone / Google Calendar and updates by itself."""
    from contenthub.models import EventRSVP
    from employees.models import EmployeeProfile
    user = _user_for(token)
    if user is None or not EmployeeProfile.objects.filter(user_id=user.pk, is_active=True).exists():
        raise Http404('Not found')
    now = timezone.now()
    declined = set(EventRSVP.objects.filter(user=user, status='declined').values_list('event_id', 'occurrence'))
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Vishakha One//Events//EN', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
             'X-WR-CALNAME:Vishakha One events', 'X-WR-CALDESC:Company events and meetings from Vishakha One',
             'REFRESH-INTERVAL;VALUE=DURATION:PT1H', 'X-PUBLISHED-TTL:PT1H']
    for ev in Event.objects.visible():
        for s in ev.occurrences(start=now - timedelta(days=7), end=now + timedelta(days=150), limit=200):
            if (ev.pk, s.date()) not in declined:
                lines += _vevent(ev, s, now)
    lines.append('END:VCALENDAR')
    r = HttpResponse('\r\n'.join(_fold(l) for l in lines) + '\r\n', content_type='text/calendar; charset=utf-8')
    r['Cache-Control'] = 'private, max-age=600'
    return r


@never_cache
def event_ics(request, pk):
    """One occurrence of an event as a calendar file that opens in Outlook, Google Calendar or the phone calendar."""
    event = get_object_or_404(Event.objects.visible(), pk=pk)
    try:
        day = date.fromisoformat(request.GET.get('d', ''))
    except ValueError:
        day = None
    now = timezone.now()
    starts = event.occurrences(start=now - timedelta(days=1), end=now + timedelta(days=400), limit=500)
    match = [s for s in starts if day is None or s.date() == day]
    if not match:
        raise Http404('That date is not available any more.')
    s = match[0]
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Vishakha One//Events//EN', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH']
    lines += _vevent(event, s, now) + ['END:VCALENDAR']
    r = HttpResponse('\r\n'.join(_fold(l) for l in lines) + '\r\n', content_type='text/calendar; charset=utf-8')
    r['Content-Disposition'] = f'attachment; filename="event-{event.pk}-{s.date().isoformat()}.ics"'
    return r
