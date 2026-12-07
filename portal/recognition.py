"""Rewards & Recognition: a wall of recognition cards that administrators add in the Content Manager.
Employees can only look and like."""
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .models import Award, AwardLike
from .views import context

PAGE = 12


def decorate(items, user):
    """Add like count and 'liked by me' without a query per card."""
    items = list(items)
    mine = set(AwardLike.objects.filter(user=user, award__in=items).values_list("award_id", flat=True)) if user.is_authenticated else set()
    for a in items:
        a.like_count = getattr(a, "likes_n", None)
        if a.like_count is None:
            a.like_count = a.likes.count()
        a.liked = a.pk in mine
    return items


def published():
    return Award.objects.filter(is_published=True).annotate(likes_n=Count("likes"))


@never_cache
def wall(request):
    base = Award.objects.filter(is_published=True)
    category = (request.GET.get("category") or "").strip()
    categories = list(base.exclude(category="").order_by("category").values_list("category", flat=True).distinct())
    if category not in categories:
        category = ""
    qs = published()
    if category:
        qs = qs.filter(category=category)
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except ValueError:
        page = 1
    items = list(qs[(page - 1) * PAGE: page * PAGE + 1])
    data = context()
    data.update(section="recognition", heading="Rewards & Recognition", awards=decorate(items[:PAGE], request.user), categories=categories,
                category=category, page=page, more=len(items) > PAGE, total=base.count())
    return render(request, "portal/recognition.html", data)


@require_POST
def like(request, pk):
    a = get_object_or_404(Award, pk=pk, is_published=True)
    obj, created = AwardLike.objects.get_or_create(user=request.user, award=a)
    if not created:
        obj.delete()
    return JsonResponse({"ok": True, "liked": created, "count": AwardLike.objects.filter(award=a).count()})
