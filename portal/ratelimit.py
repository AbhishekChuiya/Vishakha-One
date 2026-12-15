"""Request limits for the sign-in, registration and password-reset pages (VAPT WAPT-03).

Counts live in the database so every server worker sees the same number.

About the client address: behind nginx the app sees the proxy, and some firewalls also hide the real visitor address
(the live server shows every request as one private address). A limit per address would then block EVERYONE after a few
requests, so per-address limits apply only when a real, public address is visible (the LAST X-Forwarded-For entry,
which is the one our own nginx adds; the first entries can be forged). Limits per Employee ID / e-mail and the site-wide
limits work regardless.
"""
import ipaddress
import random
from datetime import timedelta
from functools import wraps

from django.shortcuts import render
from django.utils import timezone

from .models import RateHit


def real_ip(request):
    """The visitor's public address as our proxy saw it, or None when it is private / unknown."""
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    try:
        ip = ipaddress.ip_address(remote)
    except ValueError:
        return None
    if ip.is_loopback or ip.is_private:                   # behind our own nginx: trust what it appended
        fwd = [p.strip() for p in (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",") if p.strip()]
        if not fwd:
            return None
        try:
            ip = ipaddress.ip_address(fwd[-1])
        except ValueError:
            return None
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        return None
    return str(ip)


def allow(bucket, key, limit, window):
    """Count one hit. True while the number of hits in the last `window` seconds is within `limit`."""
    key = (key or "")[:254].lower()
    now = timezone.now()
    try:
        RateHit.objects.create(bucket=bucket, key=key)
        if random.random() < 0.02:                         # tidy up now and then
            RateHit.objects.filter(at__lt=now - timedelta(days=2)).delete()
        n = RateHit.objects.filter(bucket=bucket, key=key, at__gte=now - timedelta(seconds=window)).count()
    except Exception:
        return True                                        # never lock people out because the counter failed
    return n <= limit


def too_many(request, wait_minutes=10):
    resp = render(request, "accounts/too_many.html", {"wait": wait_minutes}, status=429)
    resp["Retry-After"] = str(wait_minutes * 60)
    return resp


def limit_posts(bucket, per_ip=None, everyone=None):
    """Decorator for a view function. Only POST requests are counted. per_ip / everyone = (limit, window_seconds)."""
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method == "POST":
                ip = real_ip(request)
                if per_ip and ip and not allow(bucket + "-ip", ip, *per_ip):
                    return too_many(request, max(1, per_ip[1] // 60))
                if everyone and not allow(bucket + "-all", "all", *everyone):
                    return too_many(request, max(1, everyone[1] // 60))
            return view(request, *args, **kwargs)
        return wrapper
    return deco
