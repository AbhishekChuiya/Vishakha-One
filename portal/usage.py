"""Usage tracking, idle sign-out and the "send scheduled notices" tick.  One middleware, all fail-safe:
nothing here may ever break a page, so every database step is wrapped."""
import logging
import re
import time

from django.contrib import messages
from django.contrib.auth import logout
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.http import urlencode

logger = logging.getLogger("vone.usage")

# Pages that are background calls or not employee pages: never counted, never extend a session.
QUIET_PREFIXES = ("/static/", "/media/", "/push/", "/csrf/", "/healthz", "/i18n/", "/pwa-check", "/offline/", "/service-worker.js", "/favicon",
                  "/notifications/feed", "/search/suggest", "/presence/", "/saml/", "/sso/")
NOT_EMPLOYEE_PREFIXES = ("/content-manager/", "/admin/", "/accounts/")

SECTION_LABELS = {
    "": "Home", "apps": "My Apps", "news": "News & Announcements", "events": "Events & Activities", "policies": "Policies",
    "documents": "Documents", "videos": "Video Library", "collateral": "Brochures & Brand", "bookmarks": "My Bookmarks",
    "careers": "Careers", "birthdays": "Birthdays", "joiners": "New Joiners", "canteen-menu": "Canteen Menu", "services": "Employee Services",
    "benefits": "Benefits & Offers", "help": "Help & support", "profile": "My profile", "notifications": "Notifications",
    "engage": "Polls, Quizzes & Surveys", "recognition": "Rewards & Recognition", "privacy": "Privacy notice", "search": "Search",
}
DETAIL = re.compile(r"^/(news|engage)/(\d+)/?$")


def section_for(path):
    parts = [p for p in path.split("/") if p]
    first = parts[0] if parts else ""
    return SECTION_LABELS.get(first, first.replace("-", " ").title() or "Home")[:40]


def ref_for(path):
    m = DETAIL.match(path)
    return f"{m.group(1)}:{m.group(2)}" if m else ""


class UsageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    # ---- idle sign-out ----
    def _idle_limit(self):
        from .models import SecuritySettings
        return max(0, int(SecuritySettings.current().idle_timeout_minutes or 0)) * 60

    def _check_idle(self, request):
        """Return a response when the person has been idle too long (and sign them out), else None."""
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return None
        limit = self._idle_limit()
        if not limit:
            return None
        now = int(time.time())
        last = request.session.get("vone_last")
        if last and now - int(last) > limit:
            logout(request)
            if request.path.startswith(("/push/", "/csrf/", "/notifications/feed", "/search/suggest")) or request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "error": "idle"}, status=401)
            messages.info(request, "You were signed out because you were away for a while. Please sign in again.")
            return redirect(f"/accounts/login/?{urlencode({'next': request.get_full_path()})}")
        if not last or now - int(last) > 60:       # write the session at most once a minute
            request.session["vone_last"] = now
        return None

    def __call__(self, request):
        path = request.path
        quiet = path.startswith(QUIET_PREFIXES)
        if not quiet:
            try:
                early = self._check_idle(request)
            except Exception:
                logger.exception("idle check failed")
                early = None
            if early is not None:
                return early
        response = self.get_response(request)
        if quiet:
            return response
        try:
            self._count(request, response)
            self._presence(request, response)
            self._tick()
        except Exception:
            logger.exception("usage tracking failed")
        return response

    # ---- usage ----
    def _count(self, request, response):
        if request.method != "GET" or response.status_code != 200 or path_blocked(request.path):
            return
        if "text/html" not in (response.get("Content-Type") or ""):
            return
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or request.headers.get("x-requested-with") == "XMLHttpRequest":
            return
        from .models import PageView
        profile = getattr(user, "employee_profile", None)
        eid = getattr(profile, "employee_id", "") or user.get_username()
        PageView.objects.create(user=user, employee_id=str(eid)[:32], path=request.path[:200], section=section_for(request.path),
                                ref=ref_for(request.path), mobile="mobi" in (request.META.get("HTTP_USER_AGENT", "").lower()))

    def _presence(self, request, response=None):
        user = getattr(request, "user", None)
        if user and user.is_authenticated and request.method == "GET":
            # Only a real page view says where someone is. Background calls (search suggestions, the bell feed, the live list itself) must not.
            if request.headers.get("x-requested-with") == "XMLHttpRequest" or request.GET.get("partial") or request.path.startswith(QUIET_PREFIXES):
                return
            if response is not None and (response.status_code != 200 or "text/html" not in (response.get("Content-Type") or "")):
                return
            from . import presence
            presence.record(user, request.path, mobile="mobi" in request.META.get("HTTP_USER_AGENT", "").lower())

    # ---- scheduled notifications: send any that have come due, at most once a minute ----
    def _tick(self):
        if not cache.add("vone:due-tick", 1, 60):
            return
        from . import push
        if push.enabled():
            push.send_due_notices()


def path_blocked(path):
    return path.startswith(NOT_EMPLOYEE_PREFIXES)
