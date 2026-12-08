"""Employee feedback: anyone signed in can send an idea, a problem, appreciation or a question.

Reviewers (Super Admin and HR) read and answer it in Content Manager > Feedback. Anonymous feedback never stores who sent it.
"""
import logging

from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import Feedback
from .views import context

logger = logging.getLogger("vone.feedback")
MIN_LEN, MAX_LEN, PER_DAY = 10, 2000, 5
MAX_IMAGE = 3 * 1024 * 1024
MAX_PIXELS = 1800


def clean_image(upload):
    """Check the screenshot is a real picture, shrink it and re-save it WITHOUT its hidden metadata (location, device, author).

    Returns a ContentFile with a random name, or raises ValueError with a message for the employee.
    """
    import io
    import uuid

    from django.core.files.base import ContentFile
    from PIL import Image, UnidentifiedImageError
    if upload.size > MAX_IMAGE:
        raise ValueError(_("The screenshot is too big (3 MB at most)."))
    try:
        img = Image.open(upload); img.verify(); upload.seek(0); img = Image.open(upload)
        if img.format not in ("PNG", "JPEG", "WEBP", "GIF"):
            raise ValueError
        img.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValueError(_("Please attach a picture (PNG, JPG, WEBP or GIF)."))
    img.thumbnail((MAX_PIXELS, MAX_PIXELS))
    out = io.BytesIO()
    if img.mode in ("RGBA", "LA", "P"):
        img.convert("RGBA").save(out, "PNG", optimize=True); ext = "png"
    else:
        img.convert("RGB").save(out, "JPEG", quality=85, optimize=True); ext = "jpg"
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.{ext}")


def reviewers():
    """Everyone who may read feedback: Super Admins and people whose group allows it (HR)."""
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    return list(get_user_model().objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(groups__permissions__codename="view_feedback", groups__permissions__content_type__app_label="portal")).distinct())


def _notify_reviewers(fb):
    from contenthub.models import ContentNotification
    who = "Anonymous" if fb.is_anonymous else (fb.name or fb.employee_id)
    title = f"New feedback: {fb.get_category_display()}" + (f" ({fb.get_impact_display()})" if fb.impact == "blocked" else "")
    text = f"{who}: {(fb.subject or fb.message)[:110]}"
    people = reviewers()
    try:
        ContentNotification.objects.bulk_create([ContentNotification(recipient=u, section="feedback", object_id=fb.pk, title=title, message=text, kind="feedback") for u in people])
        from . import push
        push.send_to_users(people, title, text, url=reverse("content_manager:feedback"), tag=f"feedback-{fb.pk}")
    except Exception:                                                # telling reviewers must never lose the feedback itself
        logger.exception("Could not notify reviewers about feedback %s", fb.pk)


@never_cache
@require_http_methods(["GET", "POST"])
def page(request):
    user = request.user
    errors, form = {}, {"category": "idea", "message": "", "rating": "", "anonymous": ""}
    if request.method == "POST":
        form = {"category": request.POST.get("category", ""), "subject": (request.POST.get("subject") or "").strip(),
                "message": (request.POST.get("message") or "").strip(), "area": request.POST.get("area", ""), "impact": request.POST.get("impact", ""),
                "rating": request.POST.get("rating", ""), "anonymous": request.POST.get("anonymous", ""), "contact": request.POST.get("contact", "")}
        if len(form["subject"]) > 120:
            errors["subject"] = _("Please keep the title under 120 characters.")
        if form["area"] and form["area"] not in dict(Feedback.AREAS):
            errors["area"] = _("Please choose a part of the portal from the list.")
        if form["impact"] and form["impact"] not in dict(Feedback.IMPACTS):
            errors["impact"] = _("Please choose how much it affects you.")
        image = None
        if request.FILES.get("screenshot"):
            try:
                image = clean_image(request.FILES["screenshot"])
            except ValueError as exc:
                errors["screenshot"] = str(exc)
        if form["category"] not in dict(Feedback.CATEGORIES):
            errors["category"] = _("Please choose what your feedback is about.")
        if len(form["message"]) < MIN_LEN:
            errors["message"] = _("Please write a little more (at least 10 characters).")
        elif len(form["message"]) > MAX_LEN:
            errors["message"] = _("Please keep it under 2000 characters.")
        rating = None
        if form["rating"]:
            try:
                rating = int(form["rating"])
                if not 1 <= rating <= 5:
                    raise ValueError
            except ValueError:
                errors["rating"] = _("Choose 1 to 5 stars.")
        key = f"vone:feedback:{user.pk}"
        if not errors and cache.get(key, 0) >= PER_DAY:
            errors["message"] = _("You have sent a few already today. Please try again tomorrow.")
        if not errors:
            anon = bool(form["anonymous"])
            profile = getattr(user, "employee_profile", None)
            agent = request.META.get("HTTP_USER_AGENT", "").lower()
            fb = Feedback.objects.create(
                subject=form["subject"], area=form["area"], screenshot=image or "", impact=form["impact"] if form["category"] == "problem" else "",
                allow_contact=bool(form["contact"]) and not anon, device="Phone / tablet" if "mobi" in agent or "tablet" in agent else "Computer",
                user=None if anon else user, is_anonymous=anon, employee_id="" if anon else (getattr(profile, "employee_id", "") or user.get_username()),
                name="" if anon else (user.get_full_name() or user.get_username()), category=form["category"], rating=rating, message=form["message"],
                page=(request.POST.get("from") or "")[:200] if str(request.POST.get("from", "")).startswith("/") else "")
            cache.set(key, cache.get(key, 0) + 1, 86400)
            _notify_reviewers(fb)
            messages.success(request, _("Thank you! Your feedback has reached the team."))
            return redirect("portal:feedback")
    mine = Feedback.objects.filter(user=user, is_anonymous=False)[:20]
    data = context()
    data.update(section="feedback", heading=_("Feedback"), categories=Feedback.CATEGORIES, areas=Feedback.AREAS, impacts=Feedback.IMPACTS, form=form, errors=errors, mine=mine,
                from_page=request.GET.get("from", "") if request.GET.get("from", "").startswith("/") else "")
    return render(request, "portal/feedback.html", data, status=400 if errors else 200)
