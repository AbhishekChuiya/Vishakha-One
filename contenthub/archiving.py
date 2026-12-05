"""Automatic archiving (P1-12): finished content is filed into the Archive.

Rules (``days`` after the item ended; default 7):
  announcements and documents  - the expiry date/time has passed
  job openings                 - the application deadline has passed
  events                       - one-off events that have happened; repeating events whose last day has passed
  polls, quizzes, surveys      - the closing date/time has passed
Archived items disappear from employee pages (except the Archive page), stay in Content Manager under
"Archived", and can be restored there as drafts.

``run_if_due()`` also runs this at most once an hour when Content Manager is used, so archiving keeps
working even if the daily cron job has not been set up yet.
"""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from .models import Activity, Announcement, Event, JobOpening, Resource

DEFAULT_DAYS = 7


def _due_querysets(days):
    now = timezone.now()
    cutoff = now - timedelta(days=days)
    today_cut = timezone.localdate() - timedelta(days=days)
    yield 'Announcements', Announcement.objects.filter(is_archived=False, expires_at__isnull=False, expires_at__lte=cutoff)
    yield 'Documents', Resource.objects.filter(is_archived=False, expires_at__isnull=False, expires_at__lte=cutoff)
    yield 'Jobs', JobOpening.objects.filter(is_archived=False, deadline__isnull=False, deadline__lt=today_cut)
    yield 'Activities', Activity.objects.filter(is_archived=False, closes_at__isnull=False, closes_at__lte=cutoff)
    one_off = Event.objects.filter(is_archived=False, recurrence='none', starts_at__lte=cutoff)
    ended_series = Event.objects.filter(is_archived=False).exclude(recurrence='none').filter(recurrence_until__isnull=False, recurrence_until__lt=today_cut)
    yield 'Events', one_off
    yield 'Repeating events', ended_series


def archive_due(days=DEFAULT_DAYS, dry_run=False):
    """Archive everything that finished at least ``days`` ago. Returns {label: count}."""
    result = {}
    stamp = timezone.now()
    for label, qs in _due_querysets(days):
        n = qs.count()
        result[label] = n
        if n and not dry_run:
            qs.update(is_archived=True, archived_at=stamp, is_published=False)
    return result


def run_if_due():
    """Cheap hourly guard used by Content Manager pages. Never raises."""
    try:
        if cache.add('vone-auto-archive', 1, 3600):
            return archive_due()
    except Exception:
        pass
    return {}
