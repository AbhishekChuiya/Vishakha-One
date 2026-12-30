"""Upcoming event occurrences (single and repeating) and each employee's answers."""
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from contenthub.models import Event, EventRSVP


def upcoming(days=60, limit=None, user=None, per_event=12):
    """List of dicts {event, start, date, key, my_status, going} for visible events in the next `days` days, soonest first."""
    now = timezone.now()
    end = now + timedelta(days=days)
    today = timezone.localdate()
    events = list(Event.objects.visible().filter(
        Q(recurrence='none', starts_at__gte=now)
        | (~Q(recurrence='none') & (Q(recurrence_until__isnull=True) | Q(recurrence_until__gte=today)))))
    items = []
    for ev in events:
        for start in ev.occurrences(start=now, end=end, limit=per_event):
            items.append({'event': ev, 'start': start, 'date': start.date(), 'key': f'{ev.pk}:{start.date().isoformat()}',
                          'my_status': '', 'going': 0})
    items.sort(key=lambda i: (i['start'], i['event'].pk))
    if limit:
        items = items[:limit]
    if items:
        ids = {i['event'].pk for i in items}
        counts = {(r['event_id'], r['occurrence']): r['n'] for r in
                  EventRSVP.objects.filter(event_id__in=ids, status='going').values('event_id', 'occurrence').annotate(n=Count('id'))}
        mine = {}
        if user is not None and user.is_authenticated:
            mine = {(r.event_id, r.occurrence): r.status for r in EventRSVP.objects.filter(user=user, event_id__in=ids)}
        for i in items:
            k = (i['event'].pk, i['date'])
            i['going'] = counts.get(k, 0)
            i['my_status'] = mine.get(k, '')
    return items


def between(start, end, user=None):
    """Every occurrence of every visible event from `start` to `end` (aware datetimes), oldest first. Past days are included."""
    items = []
    for ev in Event.objects.visible():
        for s in ev.occurrences(start=start, end=end, limit=400):
            items.append({'event': ev, 'start': s, 'date': s.date(), 'key': f'{ev.pk}:{s.date().isoformat()}', 'my_status': '', 'going': 0})
    items.sort(key=lambda i: (i['start'], i['event'].pk))
    if items:
        ids = {i['event'].pk for i in items}
        counts = {(r['event_id'], r['occurrence']): r['n'] for r in
                  EventRSVP.objects.filter(event_id__in=ids, status='going').values('event_id', 'occurrence').annotate(n=Count('id'))}
        mine = {}
        if user is not None and user.is_authenticated:
            mine = {(r.event_id, r.occurrence): r.status for r in EventRSVP.objects.filter(user=user, event_id__in=ids)}
        today = timezone.localdate()
        for i in items:
            k = (i['event'].pk, i['date'])
            i['going'] = counts.get(k, 0)
            i['my_status'] = mine.get(k, '')
            i['past'] = i['date'] < today
    return items
