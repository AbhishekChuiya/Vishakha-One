"""Which kinds of content notify employees (Chrome push, the bell and the pop-up card) - chosen by the administrator."""
from django.core.cache import cache

# key, label, description, push on by default, bell + pop-up on by default (None = not applicable)
RULES = [
    ('news', 'Company news', 'News stories published for everyone.', True, False),
    ('announcement', 'Announcements', 'Company notices, including urgent and important ones.', True, True),
    ('leadership', 'Leadership messages', 'Messages from the leadership team.', True, True),
    ('circular', 'Circulars', 'Official circulars.', True, True),
    ('recognition', 'Rewards & Recognition', 'A new recognition card is added.', False, None),
    ('joiner', 'New joiners', 'A new colleague is welcomed.', False, None),
    ('event', 'Events', 'A new event is published.', False, None),
    ('policy', 'Company policies', 'A new policy is published.', False, None),
    ('document', 'Documents, brochures and videos', 'A new document, brochure or video is added.', False, None),
    ('job', 'Job openings', 'A new internal job opening.', False, None),
    ('activity', 'Polls, quizzes and surveys', 'A new poll, quiz or survey opens.', False, None),
    ('thought', 'Thought of the day', 'A new thought of the day.', False, None),
]
_CACHE_KEY = 'vone:notification-rules'


def current():
    got = cache.get(_CACHE_KEY)
    if got is not None:
        return got
    saved = {}
    try:
        from .models import NotificationRule
        saved = {r.key: r for r in NotificationRule.objects.all()}
    except Exception:          # table not created yet (before migrate)
        pass
    out = {}
    for key, label, desc, push, bell in RULES:
        row = saved.get(key)
        out[key] = {'push': row.push_enabled if row else push,
                    'bell': (row.bell_enabled if row else bell) if bell is not None else False}
    cache.set(_CACHE_KEY, out, 30)
    return out


def clear_cache():
    cache.delete(_CACHE_KEY)


def push_allowed(key):
    return bool(current().get(key, {}).get('push', True))


def bell_categories():
    """Announcement categories that show in the bell, the notifications page and the pop-up card."""
    rules = current()
    return tuple(k for k in ('announcement', 'leadership', 'circular', 'news') if rules.get(k, {}).get('bell'))
