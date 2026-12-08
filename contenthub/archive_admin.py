"""Content Manager: one place for archived and expired content, across every section."""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .manager_views import SECTIONS, allowed, can_approve, manager_context, scoped_queryset


def _expired_filter(model, now):
    names = {f.name for f in model._meta.fields}
    q = Q(pk__in=[])
    if 'expires_at' in names:
        q |= Q(expires_at__lte=now)
    if 'closes_at' in names:
        q |= Q(closes_at__lte=now)
    if 'deadline' in names:
        q |= Q(deadline__lt=timezone.localdate())
    if 'starts_at' in names:
        q |= Q(recurrence='none', starts_at__lt=now)
    return q


@never_cache
@login_required
def archive(request):
    now = timezone.now()
    query = (request.GET.get('q') or '').strip()[:100]
    show = request.GET.get('show', 'all')
    show = show if show in ('all', 'expired', 'archived') else 'all'
    rows = []
    for slug, config in SECTIONS.items():
        model = config['model']
        if not allowed(request.user, model, 'view') and not allowed(request.user, model, 'change'):
            continue
        qs = scoped_queryset(request.user, model)
        if show == 'archived':
            qs = qs.filter(is_archived=True)
        elif show == 'expired':
            qs = qs.filter(is_archived=False).filter(_expired_filter(model, now))
        else:
            qs = qs.filter(Q(is_archived=True) | _expired_filter(model, now))
        if query:
            title = 'employee_name' if slug == 'joiners' else 'title'
            qs = qs.filter(**{f'{title}__icontains': query})
        can_restore = allowed(request.user, model, 'change') and can_approve(request.user, model)
        for rec in qs.order_by('-updated_at')[:200]:
            rows.append(dict(slug=slug, section=config['title'], icon=config.get('icon', ''), record=rec, archived=rec.is_archived,
                             name=getattr(rec, 'employee_name', '') or rec.title, can_restore=can_restore,
                             can_edit=allowed(request.user, model, 'change')))
    rows.sort(key=lambda r: r['record'].updated_at, reverse=True)
    data = manager_context(request)
    data.update(page='archive', rows=rows[:300], query=query, show=show, can_bulk=any(r['can_restore'] for r in rows), can_bulk_delete=any(allowed(request.user, SECTIONS[r['slug']]['model'], 'delete') for r in rows))
    return render(request, 'content_manager/archive.html', data)
