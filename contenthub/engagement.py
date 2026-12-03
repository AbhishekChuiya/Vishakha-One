"""Counting and scoring for polls, surveys and quizzes."""
from django.db.models import Count

from .models import ActivityAnswer, ActivityParticipation


def aggregate(activity, include_text=False):
    """Per question: option counts and percentages (and, for admins, written answers)."""
    total = ActivityParticipation.objects.filter(activity=activity).count()
    counts = {(r['question_id'], r['option_id']): r['n'] for r in
              ActivityAnswer.objects.filter(response__activity=activity, option__isnull=False)
              .values('question_id', 'option_id').annotate(n=Count('id'))}
    out = []
    for q in activity.questions.prefetch_related('options'):
        if q.qtype == 'choice':
            answered = sum(counts.get((q.pk, o.pk), 0) for o in q.options.all())
            options = []
            for o in q.options.all():
                n = counts.get((q.pk, o.pk), 0)
                options.append({'text': o.text, 'count': n, 'percent': round(100 * n / answered) if answered else 0, 'correct': o.is_correct})
            out.append({'question': q, 'type': 'choice', 'answered': answered, 'options': options})
        else:
            texts = []
            if include_text:
                texts = list(ActivityAnswer.objects.filter(question=q).exclude(text='').order_by('-id').values_list('text', flat=True)[:200])
            out.append({'question': q, 'type': 'text', 'answered': ActivityAnswer.objects.filter(question=q).exclude(text='').count(), 'texts': texts})
    return {'total': total, 'questions': out}
