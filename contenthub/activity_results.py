"""Content Manager: participation results for polls, surveys and quizzes."""
import csv

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Avg
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from .engagement import aggregate
from .manager_views import allowed, manager_context
from .models import Activity, ActivityAnswer, ActivityParticipation, ActivityResponse


def _safe(value):
    text = str(value if value is not None else '')
    return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) else text


@never_cache
@login_required
def results(request, pk):
    if not allowed(request.user, Activity, 'view'):
        raise PermissionDenied('You do not have access to this module.')
    act = get_object_or_404(Activity, pk=pk)
    from employees.models import EmployeeProfile
    eligible = EmployeeProfile.objects.filter(is_active=True, user__is_active=True).count()
    agg = aggregate(act, include_text=True)
    people = []
    if act.kind == 'quiz':          # quizzes are always per person
        for r in ActivityResponse.objects.filter(activity=act).select_related('user', 'user__employee_profile').order_by('-score', 'submitted_at'):
            profile = getattr(r.user, 'employee_profile', None) if r.user else None
            people.append({'name': (r.user.get_full_name() or r.user.get_username()) if r.user else 'Former employee',
                           'emp': profile.employee_id if profile else '', 'score': r.score, 'max': r.max_score, 'at': r.submitted_at})
    elif not act.anonymous:
        for p in ActivityParticipation.objects.filter(activity=act).select_related('user', 'user__employee_profile').order_by('submitted_at'):
            profile = getattr(p.user, 'employee_profile', None)
            people.append({'name': p.user.get_full_name() or p.user.get_username(), 'emp': profile.employee_id if profile else '', 'at': p.submitted_at})
    average = None
    if act.kind == 'quiz':
        average = ActivityResponse.objects.filter(activity=act, max_score__gt=0).aggregate(a=Avg('score'))['a']
    if request.GET.get('format') == 'csv':
        return _csv(act, agg, people)
    data = manager_context(request)
    data.update(act=act, agg=agg, people=people, eligible=eligible, average=average,
                rate=round(100 * agg['total'] / eligible) if eligible else 0)
    return render(request, 'content_manager/activity_results.html', data)


def _csv(act, agg, people):
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{act.get_kind_display().lower()}_{act.pk}_results.csv"'
    resp.write('\ufeff')
    w = csv.writer(resp)
    questions = list(act.questions.all())
    head = ([] if act.anonymous else ['Employee', 'Employee ID']) + (['Score', 'Out of'] if act.kind == 'quiz' else []) + [q.text for q in questions]
    w.writerow([_safe(h) for h in head])
    qs = ActivityResponse.objects.filter(activity=act).select_related('user', 'user__employee_profile').order_by('id')
    for r in qs:
        given = {a.question_id: (a.option.text if a.option_id else a.text) for a in ActivityAnswer.objects.filter(response=r).select_related('option')}
        row = []
        if not act.anonymous:
            profile = getattr(r.user, 'employee_profile', None) if r.user else None
            row += [(r.user.get_full_name() or r.user.get_username()) if r.user else '', profile.employee_id if profile else '']
        if act.kind == 'quiz':
            row += [r.score, r.max_score]
        row += [given.get(q.pk, '') for q in questions]
        w.writerow([_safe(c) for c in row])
    return resp
