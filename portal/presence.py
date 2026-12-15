"""Who is online right now: a person counts as online when they were seen in the last ONLINE_SECONDS.

They are "seen" whenever they load a page and, while a tab is open and visible, from a small ping every minute
(`/presence/ping/`). The ping never keeps an idle session alive: it is refused once the idle sign-out time has passed.
"""
import time
from datetime import timedelta

from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

ONLINE_SECONDS = 150          # two missed pings (a minute apart) and they are offline
NEW_VISIT_CREDIT = 30         # seconds counted when a visit begins
WRITE_EVERY = 40              # at most one database write per person per 40 seconds (per worker)

CM_PAGES = {"online": "Who is online", "team-access": "Team access", "feedback": "Employee feedback", "reports": "Usage reports", "security": "Sign-in security",
            "send-notification": "Send notification", "privacy-notice": "Privacy & consent", "translations": "Hindi translation", "notifications": "Notifications",
            "approval-queue": "Approval queue", "announcement-overview": "Announcement status", "recognition": "Rewards & recognition", "canteen-menu": "Canteen menu"}
CM_LABELS = {"": "Content Manager", "login": "Content Manager"}


def where_for(path):
    from .usage import section_for
    if path.startswith("/content-manager/"):
        rest = [p for p in path[len("/content-manager/"):].split("/") if p]
        if not rest:
            return "Content Manager"
        name = CM_PAGES.get(rest[0]) or rest[0].replace("-", " ").title()
        return ("Content Manager · " + name)[:60]
    return section_for(path)


def record(user, path="", mobile=False, force=False):
    """Note that this person is here now. Cheap: skipped when we wrote for them a few seconds ago."""
    if not getattr(user, "is_authenticated", False):
        return
    key = f"vone:presence:{user.pk}"
    if not force and not cache.add(key, 1, WRITE_EVERY):
        return
    from django.db.models import F
    from .models import ActiveTime, UserPresence
    path = (path or "")[:200]
    now = timezone.now()
    prev = UserPresence.objects.filter(user=user).first()
    continuing = bool(prev and not prev.signed_out and (now - prev.last_seen).total_seconds() <= ONLINE_SECONDS)
    # Time used: the gap since the last sign of life counts when it is a continuing visit; a new visit counts a token 30 seconds.
    credit = int((now - prev.last_seen).total_seconds()) if continuing else NEW_VISIT_CREDIT
    day = timezone.localdate(now)
    row, made = ActiveTime.objects.get_or_create(user=user, day=day, defaults={"seconds": max(0, credit)})
    if not made and credit > 0:
        ActiveTime.objects.filter(pk=row.pk).update(seconds=F("seconds") + credit)
    UserPresence.objects.update_or_create(user=user, defaults={"last_seen": now, "path": path, "where": where_for(path), "mobile": bool(mobile), "signed_out": False,
                                                               "session_start": prev.session_start if continuing and prev.session_start else now})


def duration_text(seconds):
    """'45 sec', '12 min', '1 h 05 min'."""
    seconds = int(seconds or 0)
    if seconds < 60:
        return f"{seconds} sec" if seconds else "0 min"
    if seconds < 3600:
        return f"{seconds // 60} min"
    h, m = divmod(seconds // 60, 60)
    return f"{h} h {m:02d} min"


def online_since():
    return timezone.now() - timedelta(seconds=ONLINE_SECONDS)


def is_online(presence):
    """Online = seen in the last ONLINE_SECONDS and has not signed out since."""
    return bool(presence and not presence.signed_out and presence.last_seen >= online_since())


def online_now():
    from .models import UserPresence
    return UserPresence.objects.filter(last_seen__gte=online_since(), signed_out=False, user__is_active=True).select_related("user", "user__employee_profile")


def humanize(when, now=None):
    """Friendly 'last active' text: '3 min ago', 'Today, 10:53 AM', 'Yesterday, 4:10 PM', '07 Dec 2026, 4:10 PM'."""
    if when is None:
        return "Not seen yet"
    now = now or timezone.now()
    local, today = timezone.localtime(when), timezone.localtime(now)
    secs = int((now - when).total_seconds())
    if secs < 20:
        return "just now"
    if secs < 3600:
        return f"{max(1, secs // 60)} min ago" if secs >= 90 else f"{secs} seconds ago"
    clock = local.strftime("%I:%M %p").lstrip("0")
    if local.date() == today.date():
        return f"Today, {clock}"
    if (today.date() - local.date()).days == 1:
        return f"Yesterday, {clock}"
    return f"{local:%d %b %Y}, {clock}"


def _idle_expired(request):
    from .models import SecuritySettings
    limit = max(0, int(SecuritySettings.current().idle_timeout_minutes or 0)) * 60
    last = request.session.get("vone_last")
    return bool(limit and last and int(time.time()) - int(last) > limit)


def _on_login(sender, request, user, **kwargs):
    try:
        record(user, getattr(request, "path", ""), force=True)
    except Exception:
        pass


def _on_logout(sender, request, user, **kwargs):
    """Signing out (or being signed out for being idle) shows them offline at once; their 'last active' time stays."""
    if user is None:
        return
    try:
        from .models import UserPresence
        cache.delete(f"vone:presence:{user.pk}")
        UserPresence.objects.filter(user=user).update(signed_out=True)
    except Exception:
        pass


def connect_signals():
    from django.contrib.auth.signals import user_logged_in, user_logged_out
    user_logged_in.connect(_on_login, dispatch_uid="vone_presence_login")
    user_logged_out.connect(_on_logout, dispatch_uid="vone_presence_logout")


@never_cache
@require_POST
def ping(request):
    if not request.user.is_authenticated or _idle_expired(request):
        return JsonResponse({"ok": False}, status=401)
    path = (request.POST.get("p") or "")[:200]
    if not path.startswith("/") or path.startswith("//"):
        path = ""
    record(request.user, path, mobile="mobi" in request.META.get("HTTP_USER_AGENT", "").lower())
    return JsonResponse({"ok": True})
