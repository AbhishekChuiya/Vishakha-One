"""Content Manager: who registered or declined for each occurrence of an event."""
import csv

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from .manager_views import allowed, manager_context
from .models import Event, EventRSVP


@never_cache
@login_required
def participants(request, pk):
    if not allowed(request.user, Event, 'view'):
        raise PermissionDenied('You do not have access to events.')
    event = get_object_or_404(Event, pk=pk)
    rows = list(EventRSVP.objects.filter(event=event).select_related('user', 'user__employee_profile').order_by('occurrence', 'status', 'user__first_name'))

    def label(r):
        profile = getattr(r.user, 'employee_profile', None)
        return (r.user.get_full_name() or r.user.get_username(), profile.employee_id if profile else r.user.get_username())

    if request.GET.get('format') == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="event_{event.pk}_participants.csv"'
        resp.write('\ufeff')
        w = csv.writer(resp)
        w.writerow(['Event', 'Date', 'Employee', 'Employee ID', 'Answer', 'Updated'])
        for r in rows:
            name, emp = label(r)
            safe = lambda s: ("'" + s) if str(s).lstrip().startswith(('=', '+', '-', '@')) else s
            w.writerow([safe(event.title), r.occurrence.isoformat(), safe(name), emp, r.get_status_display(), r.updated_at.strftime('%Y-%m-%d %H:%M')])
        return resp
    groups = {}
    for r in rows:
        g = groups.setdefault(r.occurrence, {'date': r.occurrence, 'going': [], 'declined': []})
        g['going' if r.status == 'going' else 'declined'].append(label(r))
    data = manager_context(request)
    data.update(event=event, groups=list(groups.values()), total_going=sum(len(g['going']) for g in groups.values()))
    return render(request, 'content_manager/event_participants.html', data)
