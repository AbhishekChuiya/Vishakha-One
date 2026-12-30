"""Which shelves the employee home page shows. Staff (Super Admin, Administration, HR, Reception) can hide any of them."""
from django.core.cache import cache

CACHE_KEY = 'vone-home-hidden'
SECTIONS = [
    ('birthdays', 'Birthdays'), ('polls', 'Polls and quizzes waiting'), ('thought', 'Thought of the day'), ('apps', 'Your applications'),
    ('canteen', 'Canteen menu (this week)'), ('news', 'Latest news and announcements'), ('policies', 'Featured policies'),
    ('policy_videos', 'Policy and training videos'), ('joiners', 'New joiners'), ('events', 'Upcoming events'), ('photos', 'Life at Vishakha photos'),
    ('csr', 'Corporate Social Responsibility banner'), ('insider', 'Vishakha Insider'), ('bank', 'Bank benefits'), ('awards', 'Awards'),
    ('recognition', 'Recognition wall'), ('videos', 'Corporate films and event videos'), ('brochures', 'Brochures'), ('jobs', 'Internal careers'),
]
KEYS = [k for k, _ in SECTIONS]


def hidden():
    keys = cache.get(CACHE_KEY)
    if keys is None:
        from .models import HomeLayout
        row = HomeLayout.objects.first()
        keys = [k for k in (row.hidden if row else []) if k in KEYS]
        cache.set(CACHE_KEY, keys, 60)
    return keys


def save(hidden_keys):
    from .models import HomeLayout
    row = HomeLayout.objects.first() or HomeLayout()
    row.hidden = [k for k in KEYS if k in set(hidden_keys)]
    row.save()
    cache.delete(CACHE_KEY)
