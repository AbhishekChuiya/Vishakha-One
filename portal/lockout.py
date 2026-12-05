"""Sign-in lock-out: too many wrong passwords lock that Employee ID / username for a few minutes.

Attempts are stored in the database (not memory) so every worker process sees the same count.
The same message is shown whether or not the account exists, so nobody can use it to find valid IDs.
"""
from datetime import timedelta

from django.utils import timezone

from .models import LoginAttempt, SecuritySettings


def normalise(key):
    return (key or "").strip().lower()[:254]


def client_ip(request):
    if request is None:
        return None
    ip = (request.META.get("REMOTE_ADDR") or "").strip()
    return ip or None


def _failures(key, since):
    return LoginAttempt.objects.filter(key=key, success=False, at__gte=since)


def minutes_left(key):
    """0 when the account may try again, otherwise the minutes still to wait (rounded up)."""
    cfg = SecuritySettings.current()
    key = normalise(key)
    if not key or not cfg.max_attempts:
        return 0
    window = timedelta(minutes=cfg.lockout_minutes)
    now = timezone.now()
    recent = list(_failures(key, now - window).values_list("at", flat=True)[: cfg.max_attempts])
    if len(recent) < cfg.max_attempts:
        return 0
    wait = max(recent) + window - now          # newest failure decides when the lock ends
    return max(1, int(wait.total_seconds() // 60) + 1)


def is_locked(key):
    return minutes_left(key) > 0


def message(minutes):
    return f"Too many wrong passwords. For your security this account is locked. Please try again in {minutes} minute{'s' if minutes != 1 else ''}, or ask your administrator to unlock it."


def record_failure(key, request=None):
    key = normalise(key)
    if key:
        LoginAttempt.objects.create(key=key, ip=client_ip(request), success=False)


def record_success(key, request=None):
    key = normalise(key)
    if key:
        LoginAttempt.objects.filter(key=key, success=False).delete()      # a good sign-in clears the count
        LoginAttempt.objects.create(key=key, ip=client_ip(request), success=True)


def unlock(key):
    return LoginAttempt.objects.filter(key=normalise(key), success=False).delete()[0]


def locked_accounts():
    """[(key, failures, locked_until)] for every account that is locked right now."""
    cfg = SecuritySettings.current()
    if not cfg.max_attempts:
        return []
    window = timedelta(minutes=cfg.lockout_minutes)
    now = timezone.now()
    keys = LoginAttempt.objects.filter(success=False, at__gte=now - window).values_list("key", flat=True).distinct()
    rows = []
    for key in keys:
        times = list(_failures(key, now - window).values_list("at", flat=True))
        if len(times) >= cfg.max_attempts:
            rows.append((key, len(times), max(times) + window))
    return sorted(rows, key=lambda r: r[2], reverse=True)
