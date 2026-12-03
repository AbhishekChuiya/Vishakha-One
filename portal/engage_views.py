"""Employee side of polls, surveys and quizzes."""
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from contenthub.engagement import aggregate
from contenthub.models import Activity, ActivityAnswer, ActivityParticipation, ActivityResponse
from .views import context


def open_for(user, limit=None):
    """Open activities this person has not taken part in yet."""
    done = set(ActivityParticipation.objects.filter(user=user).values_list('activity_id', flat=True))
    items = [a for a in Activity.objects.visible().order_by('-published_at') if a.pk not in done and not a.is_closed]
    return items[:limit] if limit else items


@never_cache
def engage_list(request):
    acts = list(Activity.objects.visible().order_by('-published_at'))
    done = set(ActivityParticipation.objects.filter(user=request.user, activity__in=acts).values_list('activity_id', flat=True))
    data = context()
    data.update(section='engage', heading='Polls, Quizzes & Surveys',
                open_items=[a for a in acts if a.pk not in done and not a.is_closed],
                done_items=[a for a in acts if a.pk in done],
                closed_items=[a for a in acts if a.pk not in done and a.is_closed])
    return render(request, 'portal/engage.html', data)


@never_cache
@require_http_methods(['GET', 'POST'])
def engage_detail(request, pk):
    act = get_object_or_404(Activity.objects.visible(), pk=pk)
    questions = list(act.questions.prefetch_related('options'))
    participated = ActivityParticipation.objects.filter(activity=act, user=request.user).exists()
    errors, posted = {}, {}
    if request.method == 'POST':
        if participated:
            messages.info(request, 'You have already taken part.')
            return redirect('portal:engage_detail', pk=act.pk)
        if act.is_closed:
            messages.error(request, 'This has closed.')
            return redirect('portal:engage_detail', pk=act.pk)
        answers = []
        for q in questions:
            key = f'q{q.pk}'
            posted[q.pk] = request.POST.get(key, '')
            if q.qtype == 'choice':
                opt = next((o for o in q.options.all() if str(o.pk) == posted[q.pk]), None)
                if opt is None:
                    errors[q.pk] = 'Please choose an answer.'
                else:
                    answers.append((q, opt, ''))
            else:
                text = posted[q.pk].strip()[:1000]
                if text:
                    answers.append((q, None, text))
        if not errors and questions:
            try:
                with transaction.atomic():
                    ActivityParticipation.objects.create(activity=act, user=request.user)
                    scored = [q for q in questions if q.qtype == 'choice' and any(o.is_correct for o in q.options.all())]
                    score = sum(1 for q, o, _ in answers if o is not None and o.is_correct)
                    resp = ActivityResponse.objects.create(
                        activity=act, user=None if act.anonymous else request.user,
                        score=score if act.kind == 'quiz' else None, max_score=len(scored) if act.kind == 'quiz' else None)
                    ActivityAnswer.objects.bulk_create([ActivityAnswer(response=resp, question=q, option=o, text=t) for q, o, t in answers])
            except IntegrityError:
                messages.info(request, 'You have already taken part.')
                return redirect('portal:engage_detail', pk=act.pk)
            messages.success(request, 'Thank you! Your answers were recorded.')
            return redirect('portal:engage_detail', pk=act.pk)
    mine = None
    if participated and act.kind == 'quiz':
        mine = ActivityResponse.objects.filter(activity=act, user=request.user).first()
    review = []
    if mine and act.show_correct_answers:
        given = {a.question_id: a for a in ActivityAnswer.objects.filter(response=mine).select_related('option')}
        for q in questions:
            a = given.get(q.pk)
            right = next((o for o in q.options.all() if o.is_correct), None)
            review.append({'question': q, 'chosen': a.option if a else None, 'right': right,
                           'ok': bool(a and a.option and a.option.is_correct)})
    results = aggregate(act) if act.can_see_results(participated) and act.kind != 'quiz' else None
    data = context()
    data.update(section='engage', heading=act.title, act=act, questions=questions, participated=participated,
                errors=errors, posted=posted, mine=mine, review=review, results=results, closed=act.is_closed)
    return render(request, 'portal/engage_detail.html', data)
