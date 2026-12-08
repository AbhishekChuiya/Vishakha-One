"""Content Manager > Feedback: read what employees sent, set a status and reply. Super Admin and HR (portal.view_feedback)."""
import csv

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from portal.models import Feedback
from .admin_tools import perm_required
from .manager_views import manager_context


@perm_required('portal.view_feedback')
def feedback_list(request):
    status = request.GET.get('status', 'open')
    category = request.GET.get('category', '')
    q = (request.GET.get('q') or '').strip()[:80]
    qs = Feedback.objects.select_related('handled_by')
    if status == 'open':
        qs = qs.exclude(status='done')
    elif status in dict(Feedback.STATUSES):
        qs = qs.filter(status=status)
    else:
        status = 'all'
    if category in dict(Feedback.CATEGORIES):
        qs = qs.filter(category=category)
    else:
        category = ''
    area = request.GET.get('area', '')
    if area in dict(Feedback.AREAS):
        qs = qs.filter(area=area)
    else:
        area = ''
    if request.GET.get('with') == 'screenshot':
        qs = qs.exclude(screenshot='')
    if q:
        qs = qs.filter(Q(message__icontains=q) | Q(subject__icontains=q) | Q(name__icontains=q) | Q(employee_id__icontains=q) | Q(reply__icontains=q))
    if request.GET.get('export') == 'csv' and request.user.has_perm('portal.view_feedback'):
        resp = HttpResponse(content_type='text/csv; charset=utf-8-sig')
        resp['Content-Disposition'] = 'attachment; filename="vishakha_feedback.csv"'
        w = csv.writer(resp); w.writerow(['Date', 'From', 'Employee ID', 'Category', 'Part of portal', 'Impact', 'Rating', 'Title', 'Message', 'Device', 'OK to contact', 'Has screenshot', 'Status', 'Reply'])
        for f in qs[:5000]:
            clean = lambda v: ("'" + v) if str(v)[:1] in '=+-@' else v           # keep spreadsheet formulas from running
            w.writerow([f.created_at.strftime('%Y-%m-%d %H:%M'), clean('Anonymous' if f.is_anonymous else f.name), clean(f.employee_id),
                        f.get_category_display(), f.get_area_display() if f.area else '', f.get_impact_display() if f.impact else '', f.rating or '', clean(f.subject), clean(f.message),
                        f.device, 'Yes' if f.allow_contact else 'No', 'Yes' if f.screenshot else 'No', f.get_status_display(), clean(f.reply)])
        return resp
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    data = manager_context(request)
    data.update(page='feedback', rows=page, status=status, category=category, area=area, areas=Feedback.AREAS, with_shot=request.GET.get('with') == 'screenshot', q=q, categories=Feedback.CATEGORIES, statuses=Feedback.STATUSES,
                counts={s: Feedback.objects.filter(status=s).count() for s, _ in Feedback.STATUSES},
                can_reply=request.user.is_superuser or request.user.has_perm('portal.change_feedback'))
    return render(request, 'content_manager/feedback.html', data)


@perm_required('portal.change_feedback')
@require_POST
def feedback_update(request, pk):
    fb = get_object_or_404(Feedback, pk=pk)
    status = request.POST.get('status', fb.status)
    reply = (request.POST.get('reply') or '').strip()[:1000]
    if status not in dict(Feedback.STATUSES):
        status = fb.status
    changed = (status != fb.status) or (reply != fb.reply)
    new_reply = bool(reply) and reply != fb.reply
    fb.status, fb.reply = status, reply
    if changed:
        fb.handled_by, fb.handled_at = request.user, timezone.now()
    fb.save()
    if new_reply and fb.user_id and fb.user.is_active:                       # tell the employee their feedback was answered
        try:
            from portal import push
            push.send_to_users([fb.user], 'Reply to your feedback', reply[:200], url=reverse('portal:feedback'), tag=f'feedback-reply-{fb.pk}')
        except Exception:
            pass
    messages.success(request, 'Feedback updated.')
    return redirect(request.POST.get('back') if (request.POST.get('back') or '').startswith('/content-manager/') else 'content_manager:feedback')


@perm_required('portal.view_feedback')
def feedback_image(request, pk):
    """The screenshot is private: only people who may read feedback can open it (it is never linked from the public media folder)."""
    fb = get_object_or_404(Feedback, pk=pk)
    if not fb.screenshot:
        raise Http404('No screenshot')
    try:
        resp = FileResponse(fb.screenshot.open('rb'), content_type='image/png' if fb.screenshot.name.endswith('.png') else 'image/jpeg')
    except FileNotFoundError:
        raise Http404('Screenshot file is missing')
    resp['Cache-Control'] = 'private, no-store'
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Content-Disposition'] = 'inline'
    return resp
