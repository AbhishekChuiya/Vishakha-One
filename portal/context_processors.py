"""Values every employee page needs in its header/sidebar. Lazy: queries run only if the template uses them."""
from django.conf import settings
from django.utils import timezone
from django.utils.functional import SimpleLazyObject

from contenthub.models import Announcement, AnnouncementReceipt
from portal.models import HelpfulLink


def _unread_count(user):
    return _unread_notices(user) + _unread_work(user)


def _unread_work(user):
    """Approval requests, approvals and change requests waiting for this person (Content Manager notifications)."""
    from contenthub.models import ContentNotification
    return ContentNotification.objects.filter(recipient=user, is_read=False).count()


def _bell_categories():
    from contenthub import notification_rules
    return notification_rules.bell_categories()


def _unread_notices(user):
    notices = list(Announcement.objects.visible().filter(category__in=_bell_categories()).order_by("-published_at")[:30])
    if not notices:
        return 0
    seen = dict(AnnouncementReceipt.objects.filter(recipient=user, announcement__in=notices)
                .values_list("announcement_id", "seen_revision"))
    return sum(seen.get(n.pk) != n.updated_at for n in notices)


def _employee_id(user):
    profile = getattr(user, "employee_profile", None)
    return profile.employee_id if profile else ""


def _photo_url(user):
    profile = getattr(user, "employee_profile", None)
    try:
        return profile.photo.url if profile and profile.photo else ""
    except ValueError:
        return ""


def _bookmarked_ids(user):
    from contenthub.models import ResourceBookmark
    return set(ResourceBookmark.objects.filter(user=user).values_list("resource_id", flat=True))


def shell(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    can_manage = user.is_superuser or any(user.has_perm(p) for p in (
        "contenthub.add_announcement", "contenthub.add_resource", "contenthub.approve_announcement",
        "contenthub.approve_resource", "contenthub.manage_canteen_menu",
        "portal.change_companyapplication", "portal.change_helpfullink", "contenthub.add_birthday"))
    return {
        "shell_unread": SimpleLazyObject(lambda: _unread_count(user)),
        "shell_employee_id": SimpleLazyObject(lambda: _employee_id(user)),
        "shell_can_manage": can_manage,
        "shell_photo": SimpleLazyObject(lambda: _photo_url(user)),
        "shell_today": timezone.localdate(),
        "regular_snack_list": getattr(settings, "VONE_REGULAR_SNACKS", ""),
        "shell_bookmarks": SimpleLazyObject(lambda: _bookmarked_ids(user)),
        "shell_links": SimpleLazyObject(lambda: list(HelpfulLink.objects.filter(is_active=True))),
    }


def festival(request):
    """The festival animation that is running today (set by the Super Admin in the Content Manager), if any."""
    from django.core.cache import cache
    from django.utils import timezone
    try:
        rows = cache.get("vone_festivals")
        if rows is None:
            from contenthub.models import Festival, FestivalSettings
            rows = {"on": FestivalSettings.master_on(), "items": list(Festival.objects.filter(enabled=True))}
            cache.set("vone_festivals", rows, 60)
        if not rows["on"]:
            return {"festival": None}
        today = timezone.localdate()
        for f in rows["items"]:
            if f.runs_on(today):
                return {"festival": f}
    except Exception:           # a missing table must never break a page
        pass
    return {"festival": None}


def theme_policy(request):
    """The theme the Super Admin chose for everyone (default theme, plus a version that changes when it is pushed to all)."""
    from django.core.cache import cache
    try:
        pol = cache.get("vone_theme_policy")
        if pol is None:
            from contenthub.models import ThemePolicy
            row = ThemePolicy.current()
            pol = {"d": row.default_theme, "t": row.pushed_theme, "v": row.version} if row else {"d": "light", "t": "light", "v": 0}
            cache.set("vone_theme_policy", pol, 60)
        return {"theme_policy": pol}
    except Exception:
        return {"theme_policy": {"d": "light", "t": "light", "v": 0}}
