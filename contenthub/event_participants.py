"""Content Manager: who registered or declined for each occurrence of an event."""
import csv

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from .exports import table_response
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
        from portal.names import display_name
        profile = getattr(r.user, 'employee_profile', None)
        emp = (profile.employee_id if profile and profile.employee_id else '') or r.user.get_username()
        name = display_name(r.user)
        return (name, '' if emp == name else emp)

    fmt = request.GET.get('format')
    if fmt in ('csv', 'xlsx'):
        body = []
        for r in rows:
            name, emp = label(r)
            body.append([event.title, r.occurrence.isoformat(), name, emp, r.get_status_display(), r.updated_at.strftime('%Y-%m-%d %H:%M')])
        return table_response(fmt, f'event_{event.pk}_participants', ['Event', 'Date', 'Employee', 'Employee ID', 'Answer', 'Updated'], body, 'Participants')
    groups = {}
    for r in rows:
        g = groups.setdefault(r.occurrence, {'date': r.occurrence, 'going': [], 'declined': []})
        g['going' if r.status == 'going' else 'declined'].append(label(r))
    data = manager_context(request)
    data.update(event=event, groups=list(groups.values()), total_going=sum(len(g['going']) for g in groups.values()))
    return render(request, 'content_manager/event_participants.html', data)
