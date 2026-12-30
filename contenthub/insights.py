"""Content Manager pages that show how content is used: who has read a policy, and which content gets opened."""
import csv
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from employees.models import EmployeeProfile
from portal.models import PageView
from portal.names import display_name

from .admin_tools import admin_required
from .manager_views import manager_context
from .models import Announcement, PolicyAck, Resource


def _names(user_ids):
    return {p.user_id: (p.employee_id, display_name(p.user)) for p in EmployeeProfile.objects.filter(user_id__in=set(user_ids)).select_related('user')}


def _people():
    return EmployeeProfile.objects.filter(is_active=True, user__is_active=True).select_related('user')


def _safe(v):
    v = '' if v is None else str(v)
    return "'" + v if v[:1] in '=+-@' else v


@admin_required
@never_cache
def acknowledgements(request):
    total = _people().count()
    rows = []
    for r in Resource.objects.filter(requires_ack=True, is_archived=False).order_by('-published_at'):
        done = PolicyAck.objects.filter(resource=r, version=r.version).count()
        rows.append({'r': r, 'done': done, 'total': total, 'pct': round(done * 100 / total) if total else 0, 'left': max(total - done, 0)})
    ctx = manager_context(request)
    ctx.update(rows=rows, total_people=total)
    return render(request, 'content_manager/acknowledgements.html', ctx)


@admin_required
@never_cache
def acknowledgement_detail(request, pk):
    r = get_object_or_404(Resource, pk=pk, requires_ack=True)
    done_ids = set(PolicyAck.objects.filter(resource=r, version=r.version).values_list('user_id', flat=True))
    pending = [p for p in _people() if p.user_id not in done_ids]
    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="not_acknowledged_{r.pk}.csv"'
        resp.write('\ufeff')
        w = csv.writer(resp)
        w.writerow(['Employee ID', 'Name', 'Company email', 'Document', 'Version'])
        for p in pending:
            w.writerow([_safe(p.employee_id), _safe(display_name(p.user)), _safe(p.company_email), _safe(r.title), _safe(r.version)])
        return resp
    ctx = manager_context(request)
    ctx.update(r=r, done=len(done_ids), pending=[{'id': p.employee_id, 'name': display_name(p.user), 'email': p.company_email} for p in pending][:500],
               pending_total=len(pending))
    return render(request, 'content_manager/acknowledgement_detail.html', ctx)


@admin_required
@never_cache
def content_insights(request):
    try:
        days = int(request.GET.get('days', 30))
    except ValueError:
        days = 30
    days = days if days in (7, 30, 90) else 30
    since = timezone.now() - timedelta(days=days)
    views = PageView.objects.filter(at__gte=since).filter(ref__startswith='resource:') | PageView.objects.filter(at__gte=since, ref__startswith='news:')
    agg = list(views.values('ref').annotate(opens=Count('id'), people=Count('user', distinct=True)).order_by('-opens')[:25])
    res = {r.pk: r for r in Resource.objects.filter(pk__in=[int(a['ref'].split(':')[1]) for a in agg if a['ref'].startswith('resource:')])}
    news = {n.pk: n for n in Announcement.objects.filter(pk__in=[int(a['ref'].split(':')[1]) for a in agg if a['ref'].startswith('news:')])}
    who = {}
    for row in views.filter(ref__in=[a['ref'] for a in agg]).values('ref', 'user').annotate(n=Count('id')).order_by('-n'):
        who.setdefault(row['ref'], []).append(row['user'])
    names = _names(u for lst in who.values() for u in lst[:6])
    top = []
    peak = agg[0]['opens'] if agg else 0
    for a in agg:
        kind, pk = a['ref'].split(':')
        obj = (res if kind == 'resource' else news).get(int(pk))
        if obj:
            ids = who.get(a['ref'], [])
            top.append({'ref': a['ref'].replace(':', '-'), 'names': [names[u][1] for u in ids[:5] if u in names], 'more': max(len(ids) - 5, 0), 'title': obj.title, 'kind': obj.get_kind_display() if kind == 'resource' else obj.get_category_display(),
                        'opens': a['opens'], 'people': a['people'], 'pct': round(a['opens'] * 100 / peak) if peak else 0})
    opened = set(PageView.objects.filter(at__gte=since, ref__startswith='resource:').values_list('ref', flat=True))
    cutoff = timezone.now() - timedelta(days=14)
    unseen = [r for r in Resource.objects.visible().filter(published_at__lte=cutoff).exclude(kind__in=('canteen_menu', 'csr_cover', 'benefit_guide')).order_by('-published_at')[:300]
              if f'resource:{r.pk}' not in opened][:15]
    ctx = manager_context(request)
    ctx.update(top=top, unseen=unseen, days=days, since=since)
    return render(request, 'content_manager/content_insights.html', ctx)


@admin_required
@never_cache
def content_insights_who(request, ref):
    """Everybody who opened one item, with how many times and when last."""
    kind, _, pk = ref.partition('-')
    if kind not in ('resource', 'news') or not pk.isdigit():
        raise Http404()
    try:
        days = int(request.GET.get('days', 30))
    except ValueError:
        days = 30
    days = days if days in (7, 30, 90) else 30
    obj = get_object_or_404(Resource if kind == 'resource' else Announcement, pk=int(pk))
    rows = list(PageView.objects.filter(ref=f'{kind}:{pk}', at__gte=timezone.now() - timedelta(days=days)).values('user').annotate(n=Count('id'), last=Max('at')).order_by('-last'))
    names = _names(r['user'] for r in rows)
    people = [{'id': names.get(r['user'], ('', 'Unknown'))[0], 'name': names.get(r['user'], ('', 'Unknown'))[1], 'n': r['n'], 'last': r['last']} for r in rows]
    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="opened_{kind}_{pk}.csv"'
        resp.write('\ufeff')
        w = csv.writer(resp)
        w.writerow(['Employee ID', 'Name', 'Times opened', 'Last opened (IST)'])
        for p_ in people:
            w.writerow([_safe(p_['id']), _safe(p_['name']), p_['n'], timezone.localtime(p_['last']).strftime('%Y-%m-%d %H:%M')])
        return resp
    ctx = manager_context(request)
    ctx.update(obj=obj, people=people, days=days, ref=ref)
    return render(request, 'content_manager/content_insights_who.html', ctx)
