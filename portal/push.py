"""Browser push notifications (Web Push + VAPID).

Everything here is best-effort: a failed push must never break saving content or approving it.
"""
import json
import logging
import threading

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

logger = logging.getLogger("vone.push")

# Push services the browsers use. Subscriptions pointing anywhere else are refused (no server-side calls to arbitrary hosts).
ALLOWED_ENDPOINT_SUFFIXES = (
    ".googleapis.com", ".push.services.mozilla.com", ".push.apple.com",
    ".notify.windows.com", ".windows.com", ".mozilla.com",
)


def enabled():
    return bool(getattr(settings, "VONE_VAPID_PUBLIC_KEY", "") and getattr(settings, "VONE_VAPID_PRIVATE_KEY", ""))


def endpoint_allowed(endpoint):
    from urllib.parse import urlparse
    try:
        parts = urlparse(endpoint)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and bool(host) and any(host.endswith(s) for s in ALLOWED_ENDPOINT_SUFFIXES)


ATTEMPTS = 3                  # tries per device before giving up on a message
WORKERS = 8                   # devices contacted in parallel
RETRY_NOTICE_LIMIT = 3        # a company notice that reached nobody is re-queued this many times


def _push_once(info, data, ttl):
    """One device, with retries for the failures that are usually temporary. Returns (outcome, detail): ok / gone / mismatch / failed."""
    import time
    from pywebpush import webpush, WebPushException
    last = ""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            webpush(subscription_info=info, data=data, vapid_private_key=settings.VONE_VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": settings.VONE_VAPID_SUBJECT}, ttl=ttl, timeout=10,
                    headers={"Urgency": "high"})      # "high" = deliver now, even when the device is idle or saving battery
            return "ok", ""
        except WebPushException as exc:
            response = getattr(exc, "response", None)
            status = getattr(response, "status_code", None)
            text = ""
            try:
                text = (response.text or "").lower()
            except Exception:
                pass
            if status in (404, 410):          # the browser dropped this subscription
                return "gone", str(status)
            if status == 403 and ("correspond" in text or "vapid" in text):
                return "mismatch", text[:120]
            last = f"{status or '?'} {text[:120]}".strip()
            if status is not None and status < 500 and status not in (408, 429):
                return "failed", last           # a refusal that retrying cannot fix
            wait = 1.5 * attempt
            try:
                wait = min(10.0, float(response.headers.get("Retry-After"))) if response is not None and response.headers.get("Retry-After") else wait
            except (TypeError, ValueError):
                pass
        except Exception as exc:               # timeout, DNS, connection reset: worth another go
            last = f"{type(exc).__name__}: {str(exc)[:120]}"
            wait = 1.5 * attempt
        if attempt < ATTEMPTS:
            time.sleep(wait)
    return "failed", last


def _deliver(subscription_ids, payload):
    """Send one payload to the given subscriptions. Returns (sent, attempted). Runs in a worker thread (or inline when VONE_PUSH_SYNC)."""
    from concurrent.futures import ThreadPoolExecutor
    from .models import PushSubscription
    try:
        import pywebpush  # noqa: F401
    except ImportError:  # library not installed on this machine
        logger.warning("Push skipped: pywebpush is not installed.")
        return 0, 0
    data = json.dumps(payload, ensure_ascii=False)
    subs = list(PushSubscription.objects.filter(pk__in=subscription_ids))
    infos = [{"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}} for sub in subs]
    with ThreadPoolExecutor(max_workers=min(WORKERS, max(1, len(subs)))) as pool:
        results = list(pool.map(lambda info: _push_once(info, data, 60 * 60 * 24), infos))
    sent, failed = 0, []
    for sub, (outcome, detail) in zip(subs, results):
        if outcome == "ok":
            sub.last_success_at = timezone.now()
            sub.save(update_fields=["last_success_at"])
            sent += 1
        elif outcome == "gone":
            sub.delete()
        elif outcome == "mismatch":
            # Registered with a different push key than the server uses now. The browser registers again by itself on the next page load.
            logger.warning("Push key mismatch for subscription %s: removing it so the device can register again.", sub.pk)
            sub.delete()
        else:
            failed.append(f"{sub.pk}: {detail}")
    if failed:
        logger.warning("Push: %s of %s devices not reached (%s)", len(failed), len(subs), "; ".join(failed)[:400])
    logger.info("Push '%s': %s sent, %s devices", payload.get("title", "")[:60], sent, len(subs))
    return sent, len(subs)


def _run(subscription_ids, payload, on_done=None):
    if not subscription_ids:
        return
    if getattr(settings, "VONE_PUSH_SYNC", False):
        result = _deliver(subscription_ids, payload)
        if on_done:
            on_done(*result)
        return

    def worker():
        try:
            result = _deliver(subscription_ids, payload)
            if on_done:
                on_done(*result)
        except Exception:
            logger.exception("Push worker crashed")
        finally:
            close_old_connections()
    threading.Thread(target=worker, name="vone-push", daemon=True).start()


def send_to_users(users, title, body, url="/", tag=""):
    """Push to every device of the given users."""
    if not enabled():
        return 0
    from .models import PushSubscription
    ids = list(PushSubscription.objects.filter(user__in=list(users), user__is_active=True).values_list("pk", flat=True))
    _run(ids, {"title": title[:120], "body": body[:240], "url": url, "tag": tag})
    return len(ids)


def send_to_everyone(title, body, url="/", tag="", on_done=None):
    if not enabled():
        return 0
    from .models import PushSubscription
    ids = list(PushSubscription.objects.filter(user__is_active=True).values_list("pk", flat=True))
    _run(ids, {"title": title[:120], "body": body[:240], "url": url, "tag": tag}, on_done=on_done)
    return len(ids)


def push_company_notice(announcement):
    """Tell every employee about a newly visible company notice - once only."""
    from contenthub.models import Announcement
    now = timezone.now()
    claimed = Announcement.objects.filter(pk=announcement.pk, push_sent_at__isnull=True).update(push_sent_at=now)
    announcement.push_sent_at = now          # keep the in-memory copy in step so a later save() cannot reset it
    if not claimed:
        return 0
    prefix = {"leadership": "Leadership message", "circular": "Circular", "news": "Company news"}.get(announcement.category)
    if announcement.category == "announcement" or prefix is None:
        prefix = {"urgent": "Urgent notice", "important": "Important notice"}.get(announcement.priority, "Company notice")
    elif announcement.priority in ("urgent", "important"):
        prefix = f"{announcement.get_priority_display()}: {prefix}"
    url = f"/news/{announcement.pk}/"

    def finished(sent, attempted):
        # Nobody got it (push service down, network blip): let the one-minute check try again, a few times at most.
        if attempted and not sent:
            from django.core.cache import cache
            key = f"vone:push-retry:{announcement.pk}"
            tries = cache.get(key, 0) + 1
            cache.set(key, tries, 3600)
            if tries <= RETRY_NOTICE_LIMIT:
                Announcement.objects.filter(pk=announcement.pk).update(push_sent_at=None)
                logger.warning("Notice %s reached no device; it will be tried again (%s of %s).", announcement.pk, tries, RETRY_NOTICE_LIMIT)

    return send_to_everyone(f"{prefix}: {announcement.title}", announcement.summary or announcement.body or "Tap to read it.",
                            url=url, tag=f"notice-{announcement.pk}", on_done=finished)


def notice_is_due(a, now=None):
    now = now or timezone.now()
    """Company news, announcements, leadership messages and circulars all notify employees when published."""
    from contenthub import notification_rules
    wanted = a.category in ("news", "announcement", "leadership", "circular") and notification_rules.push_allowed(a.category)
    return (wanted and a.is_published and a.approval_status == "approved" and not a.is_archived
            and a.published_at <= now and (a.expires_at is None or a.expires_at > now) and a.push_sent_at is None)


def send_due_content():
    from contenthub import push_signals
    return push_signals.send_due_content()


def send_due_notices():
    """For scheduled notices whose time has come (run by cron through a management command)."""
    from contenthub.models import Announcement
    total = 0
    for a in Announcement.objects.filter(category__in=Announcement.PUSH_CATEGORIES, is_published=True, approval_status="approved", push_sent_at__isnull=True):
        if notice_is_due(a):
            total += 1 if push_company_notice(a) else 0
    try:
        total += send_due_content()          # scheduled joiners, events, policies, jobs ... switched on in Notification settings
    except Exception:
        logger.exception("Could not send due content")
    return total


def send_test(user):
    """Send one test to the person's own devices RIGHT NOW and say exactly what happened.

    Returns {"ok": bool, "sent": n, "error": code, "detail": text}. Used by the "Send me a test" button so a
    problem (missing library, blocked network, rejected keys) is shown instead of silently doing nothing.
    """
    from .models import PushSubscription
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return {"ok": False, "sent": 0, "error": "library", "detail": "pywebpush is not installed"}
    data = json.dumps({"title": "Vishakha One test notification", "body": "Notifications are working on this device.",
                       "url": "/profile/", "tag": "vone-test"}, ensure_ascii=False)
    sent, problems = 0, []
    for sub in PushSubscription.objects.filter(user=user):
        try:
            webpush(subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}, data=data,
                    vapid_private_key=settings.VONE_VAPID_PRIVATE_KEY, vapid_claims={"sub": settings.VONE_VAPID_SUBJECT},
                    ttl=60 * 10, timeout=10)
            sub.last_success_at = timezone.now()
            sub.save(update_fields=["last_success_at"])
            sent += 1
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):
                sub.delete()
                problems.append("expired")
            else:
                body = ""
                try:
                    body = (exc.response.text or "")[:160]
                except Exception:
                    pass
                problems.append(f"push service said {status or '?'} {body}".strip())
        except Exception as exc:          # network down, DNS, proxy, bad key format ...
            problems.append(f"{type(exc).__name__}: {str(exc)[:160]}")
    if sent:
        return {"ok": True, "sent": sent}
    kind = "expired" if problems and all(p == "expired" for p in problems) else "push_service"
    if any(("Connection" in p or "Timeout" in p or "Max retries" in p or "Name or service" in p) for p in problems):
        kind = "network"
    logger.warning("Push test failed for user %s: %s", user.pk, "; ".join(problems))
    return {"ok": False, "sent": 0, "error": kind, "detail": "; ".join(problems)[:300]}
