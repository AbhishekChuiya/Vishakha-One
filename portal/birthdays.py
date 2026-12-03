"""Who has a birthday today / soon, with likes."""
from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from contenthub.models import Birthday, BirthdayLike
from employees.models import EmployeeProfile


def _my_employee_id(user):
    p = getattr(user, 'employee_profile', None) if user is not None and user.is_authenticated else None
    return (p.employee_id or '').upper() if p else ''


def window(user, days=7):
    """{'today': [...], 'upcoming': [...]} with each item: person, date, days, is_today, likes, liked, photo, is_me."""
    today = timezone.localdate()
    mine = _my_employee_id(user)
    people = list(Birthday.objects.filter(is_active=True))
    picked = []
    for p in people:
        d = p.next_date(today)
        delta = (d - today).days
        if delta <= days:
            picked.append((d, delta, p))
    picked.sort(key=lambda t: (t[0], t[2].person_name.lower()))
    ids = [p.pk for _, _, p in picked]
    emp_ids = [p.employee_id for _, _, p in picked if p.employee_id]
    photos = {}
    if emp_ids:
        for prof in EmployeeProfile.objects.filter(employee_id__in=emp_ids).exclude(photo=''):
            try:
                photos[prof.employee_id.upper()] = prof.photo.url
            except ValueError:
                pass
    counts = {(r['birthday_id'], r['year']): r['n'] for r in
              BirthdayLike.objects.filter(birthday_id__in=ids).values('birthday_id', 'year').annotate(n=Count('id'))}
    liked = set()
    if user is not None and user.is_authenticated and ids:
        liked = set(BirthdayLike.objects.filter(user=user, birthday_id__in=ids).values_list('birthday_id', 'year'))
    out = {'today': [], 'upcoming': []}
    for d, delta, p in picked:
        item = {'person': p, 'date': d, 'days': delta, 'is_today': delta == 0, 'likes': counts.get((p.pk, d.year), 0),
                'liked': (p.pk, d.year) in liked, 'photo': photos.get((p.employee_id or '').upper(), ''),
                'is_me': bool(mine and p.employee_id and p.employee_id.upper() == mine)}
        out['today' if delta == 0 else 'upcoming'].append(item)
    return out


def month_groups(user):
    """For the birthdays page: today, the next 7 days, the rest of this month and next month."""
    today = timezone.localdate()
    data = window(user, days=62)
    groups = {'today': data['today'], 'week': [], 'month': [], 'next_month': []}
    nm = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    for it in data['upcoming']:
        if it['days'] <= 7:
            groups['week'].append(it)
        elif it['date'].month == today.month and it['date'].year == today.year:
            groups['month'].append(it)
        elif it['date'].month == nm.month and it['date'].year == nm.year:
            groups['next_month'].append(it)
    return groups
