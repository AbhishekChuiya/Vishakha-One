from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from datetime import timedelta
from statistics import mean
from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import Http404, HttpResponseNotAllowed, HttpResponse, JsonResponse
from django.core.paginator import Paginator
import csv
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from .roles import role_label
from .models import Announcement, Resource, JobOpening, NewJoiner, Event, DailyThought, Activity, ContentNotification, ContentAuditEvent
from .manager_forms import AnnouncementForm, ResourceForm, JobOpeningForm, NewJoinerForm, EventForm, DailyThoughtForm
from .engagement_forms import ActivityForm, make_formset as activity_formset, cross_validate as activity_cross_validate

SECTIONS = {
    'announcements': {'model': Announcement, 'form': AnnouncementForm, 'title': 'News & Announcements', 'icon': '📣', 'description': 'Share company news and employee recognition'},
    'resources': {'model': Resource, 'form': ResourceForm, 'title': 'Documents', 'icon': '📄', 'description': 'Publish policies, forms, brochures and brand material'},
    'jobs': {'model': JobOpening, 'form': JobOpeningForm, 'title': 'Job Openings', 'icon': '💼', 'description': 'Post internal vacancies'},
    'joiners': {'model': NewJoiner, 'form': NewJoinerForm, 'title': 'New Joiners', 'icon': '👋', 'description': 'Welcome new colleagues'},
    'events': {'model': Event, 'form': EventForm, 'title': 'Events & Activities', 'icon': '📅', 'description': 'Share events and activities'},
    'activities': {'model': Activity, 'form': ActivityForm, 'title': 'Polls, Quizzes & Surveys', 'icon': '🗳️', 'description': 'Engage employees with polls, surveys and quizzes',
                   'formset': activity_formset, 'cross_validate': activity_cross_validate},
    'thoughts': {'model': DailyThought, 'form': DailyThoughtForm, 'title': 'Thought of the Day', 'icon': '💡', 'description': 'Daily engagement: one thought for each day'},
}


def is_policy_editor(user):
    # A dedicated role. Never grant this group full Resource access by accident.
    return (not user.is_superuser and user.groups.filter(name='Policy Editors').exists()
            and not user.groups.filter(name='Administration').exists())


def scoped_queryset(user, model):
    qs = model.objects.all()
    if model is Resource and is_policy_editor(user):
        qs = qs.filter(kind='policy')
    return qs


def get_scoped_object(user, model, pk):
    return get_object_or_404(scoped_queryset(user, model), pk=pk)


def can_approve(user, model):
    return (user.is_active and (user.is_superuser or
            user.has_perm(f'contenthub.approve_{model._meta.model_name}')))


def may_publish(user, model):
    # Only approvers can bypass the approval queue.
    return allowed(user, model, 'change') and can_approve(user, model)


def section_or_404(slug):
    config = SECTIONS.get(slug)
    if config is None:
        raise Http404('Unknown content section')
    return config


def allowed(user, model, action='view'):
    return user.is_active and (user.is_superuser or user.has_perm(f'{model._meta.app_label}.{action}_{model._meta.model_name}'))


def require(user, model, action):
    if not allowed(user, model, action):
        raise PermissionDenied('You do not have permission to perform this action.')


def audit(actor, slug, record, action, note=''):
    ContentAuditEvent.objects.create(section=slug, object_id=record.pk, actor=actor,
        actor_label=actor.get_username() if actor else '', action=action, note=note[:4000])


PUSH_LABELS = {'pending': 'Approval requested', 'resubmitted': 'Resubmitted for approval', 'approved': 'Content approved', 'changes': 'Changes requested'}


def notify(recipient, actor, slug, record, kind, message):
    if recipient and recipient.is_active:
        note = ContentNotification.objects.create(
            recipient=recipient, actor=actor, section=slug, object_id=record.pk,
            title=record.title, kind=kind, message=message,
        )
        try:  # also pop up on the person's browser/phone; never let this break the workflow
            from portal import push
            push.send_to_users([recipient], f"{PUSH_LABELS.get(kind, 'Content update')}: {record.title}", message,
                               url=reverse('content_manager:notification_go', args=[note.pk]), tag=f'cm-{slug}-{record.pk}-{kind}')
        except Exception:
            pass


def notify_approvers(actor, slug, model, record, kind='pending'):
    perm = f'contenthub.approve_{model._meta.model_name}'
    User = get_user_model()
    # Django's has_perm supports group and direct user permissions.
    for user in User.objects.filter(is_active=True).exclude(pk=actor.pk):
        if can_approve(user, model) and (model is not Resource or scoped_queryset(user, model).filter(pk=record.pk).exists()):
            notify(user, actor, slug, record, kind, f'{actor.get_username()} submitted this item for your review.')


def _is_admin(user):
    from .admin_tools import is_admin
    return is_admin(user)


def _feedback_new(user):
    if not (user.is_superuser or user.has_perm('portal.view_feedback')):
        return 0
    from portal.models import Feedback
    return Feedback.objects.filter(status='new').count()


def _can_bulk_upload(user):
    from . import bulk_upload
    return any(bulk_upload.can_add(user, spec) for spec in bulk_upload.specs().values())


def manager_context(request):
    from .archiving import run_if_due
    run_if_due()          # keeps finished content filed away even without the daily cron job
    return {
        'notifications': ContentNotification.objects.filter(recipient=request.user, is_read=False)[:8],
        'unread_count': ContentNotification.objects.filter(recipient=request.user, is_read=False).count(),
        'sections': [{**config, 'slug': slug, 'can_view': any(allowed(request.user, config['model'], a) for a in ('view', 'add', 'change'))} for slug, config in SECTIONS.items()],
        'employee_portal_url': reverse('portal:home'),
        'cm_role': role_label(request.user),
        'cm_is_admin': _is_admin(request.user),
        'cm_can_home': __import__('contenthub.admin_tools', fromlist=['can_edit_home']).can_edit_home(request.user),
        'feedback_new': _feedback_new(request.user),
        'cm_can_bulk_upload': _can_bulk_upload(request.user),
    }


@never_cache
@login_required
def dashboard(request):
    cards = []
    for slug, config in SECTIONS.items():
        model = config['model']
        if any(allowed(request.user, model, a) for a in ('view', 'add', 'change')):
            cards.append({**config, 'slug': slug, 'total': scoped_queryset(request.user, model).count(), 'drafts': scoped_queryset(request.user, model).filter(is_published=False).count(), 'can_add': allowed(request.user, model, 'add'), 'pending_reviews': scoped_queryset(request.user, model).filter(approval_status='pending').count() if can_approve(request.user, model) else 0, 'overdue_reviews': scoped_queryset(request.user, model).filter(approval_status='pending', submitted_at__lte=timezone.now()-timedelta(hours=48)).count() if can_approve(request.user, model) else 0})
    if not cards:
        raise PermissionDenied('Your account has not been given Content Manager access. Please contact IT.')
    data = manager_context(request)
    data['cards'] = cards
    data['approval_queue_access'] = any(can_approve(request.user, cfg['model']) and allowed(request.user, cfg['model'], 'change') for cfg in SECTIONS.values())
    return render(request, 'content_manager/dashboard.html', data)


# which field splits a section into kinds, and friendlier names for the tabs
TYPE_FIELD = {'announcements': 'category', 'resources': 'kind', 'activities': 'kind'}
TYPE_LABELS = {'news': 'News', 'announcement': 'Announcements', 'leadership': 'Leadership messages', 'circular': 'Circulars',
               'recognition': 'Recognition posts', 'gallery': 'Photos', 'policy': 'Policies', 'document': 'Forms & documents', 'brochure': 'Brochures',
               'insider': 'Vishakha Insider', 'video': 'Policy videos', 'training': 'Training videos', 'corporate_film': 'Corporate films',
               'event_video': 'Event videos', 'presentation': 'Presentations', 'brand_material': 'Brand material', 'bank_benefit': 'Bank benefits',
               'benefit': 'Employee benefits', 'holiday_calendar': 'Holiday calendars', 'benefit_guide': 'Benefit guides', 'canteen_menu': 'Canteen menu', 'csr_cover': 'CSR banner',
               'poll': 'Polls', 'survey': 'Surveys', 'quiz': 'Quizzes'}
TYPE_ORDER = {'announcements': ['news', 'announcement', 'leadership', 'circular', 'recognition'],
              'resources': ['insider', 'policy', 'brochure', 'presentation', 'brand_material', 'document', 'video', 'training', 'holiday_calendar', 'bank_benefit', 'benefit', 'csr_cover']}
# kinds that no longer have a place in the menus (the canteen has its own page; guidance and FAQs were retired)
HIDDEN_KINDS = ('canteen_menu', 'benefit_guide')


def _area(request, record=None):
    from .navmenu import area_of
    return area_of(request, record)


def area_scope(model, records, area):
    """Life at Vishakha (gallery photos, videos) is kept apart from news and from documents."""
    if model is Announcement:
        return records.filter(category='gallery') if area == 'life' else records.exclude(category='gallery')
    if model is Resource:
        if area == 'life':
            return records.filter(kind__in=Resource.LIFE_VIDEO_KINDS)
        return records.exclude(kind__in=tuple(Resource.LIFE_VIDEO_KINDS) + HIDDEN_KINDS)
    return records


def page_info(slug, area):
    """(title, description, sub-navigation tabs) for the list page."""
    if area == 'life' and slug in ('announcements', 'resources'):
        return ('Life at Vishakha', 'Photos and videos shown on the Life at Vishakha page.',
                [('Photos', reverse('content_manager:list', args=['announcements']) + '?area=life', slug == 'announcements'),
                 ('Videos', reverse('content_manager:list', args=['resources']) + '?area=life', slug == 'resources')])
    if slug in ('events', 'activities'):
        return ('Events & Activities', 'Events, activities, polls, quizzes and surveys.',
                [('Events', reverse('content_manager:list', args=['events']), slug == 'events'),
                 ('Polls, quizzes & surveys', reverse('content_manager:list', args=['activities']), slug == 'activities')])
    if slug == 'announcements':
        return ('News & Announcements', 'Company news, announcements, leadership messages and circulars.', [])
    return (None, None, [])


@never_cache
@login_required
def listing(request, slug):
    config = section_or_404(slug)
    model = config['model']
    if not any(allowed(request.user, model, a) for a in ('view', 'add', 'change')):
        raise PermissionDenied('You do not have access to this module.')
    query = request.GET.get('q', '').strip()[:100]
    status = request.GET.get('status', 'all')
    area = _area(request) if slug in ('announcements', 'resources') else ''
    base_qs = area_scope(model, scoped_queryset(request.user, model), area)
    records = base_qs.order_by('-updated_at')
    type_field = TYPE_FIELD.get(slug)
    chosen_type = request.GET.get('type', '') if type_field else ''
    type_tabs = []
    type_total = 0
    if type_field:
        from django.db.models import Count
        counts = dict(base_qs.filter(is_archived=False).values_list(type_field).annotate(n=Count('pk')))
        order = TYPE_ORDER.get(slug) or [c for c, _ in model._meta.get_field(type_field).choices]
        if area == 'life' and slug == 'resources':
            order = list(Resource.LIFE_VIDEO_KINDS)
        if area == 'life' and slug == 'announcements':
            order = []
        for key in order:
            if counts.get(key):
                type_tabs.append({'key': key, 'label': TYPE_LABELS.get(key, key), 'n': counts[key]})
        for key, n in counts.items():                      # anything not in the list still gets a tab
            if key not in order and n:
                type_tabs.append({'key': key, 'label': TYPE_LABELS.get(key, key), 'n': n})
        if area == 'life' and slug == 'announcements':
            type_tabs = []              # everything here is a photo; one tab row is enough
        type_total = sum(counts.values())
        if chosen_type and any(t['key'] == chosen_type for t in type_tabs):
            records = records.filter(**{type_field: chosen_type})
        else:
            chosen_type = ''
    if query:
        filters = Q(title__icontains=query) | Q(summary__icontains=query)
        if slug == 'joiners':
            filters |= Q(employee_name__icontains=query)
        records = records.filter(filters)
    has_expiry = any(f.name == 'expires_at' for f in model._meta.fields)
    now = timezone.now()
    if status == 'archived':
        records = records.filter(is_archived=True)
    else:
        records = records.filter(is_archived=False)       # archived items only appear under "Archived"
        if status == 'published':
            records = records.filter(is_published=True, approval_status='approved', published_at__lte=now)
            if has_expiry:
                records = records.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        elif status == 'draft':
            records = records.filter(approval_status='draft')
        elif status == 'scheduled':
            records = records.filter(is_published=True, approval_status='approved', published_at__gt=now)
        elif status == 'expired' and has_expiry:
            records = records.filter(expires_at__lte=now)
        elif status == 'pending':
            records = records.filter(approval_status='pending')
        elif status == 'rejected':
            records = records.filter(approval_status='rejected')
    data = manager_context(request)
    data.update(config=config, slug=slug, can_approve=can_approve(request.user, model), records=records[:150], query=query, status=status,
                type_tabs=type_tabs, chosen_type=chosen_type, type_total=type_total if type_field else 0, has_types=bool(type_field),
                can_add=allowed(request.user, model, 'add'), can_change=allowed(request.user, model, 'change'),
                can_delete=allowed(request.user, model, 'delete'), now=timezone.now(), has_expiry=has_expiry,
                archived_count=base_qs.filter(is_archived=True).count(), area=area,
                page_title=page_info(slug, area)[0] or config['title'], page_desc=page_info(slug, area)[1] or config['description'], subnav=page_info(slug, area)[2],
                can_bulk=(can_approve(request.user, model) and allowed(request.user, model, 'change')) or allowed(request.user, model, 'delete'))
    return render(request, 'content_manager/list.html', data)


@never_cache
@login_required
def edit(request, slug, pk=None):
    config = section_or_404(slug)
    model = config['model']
    action = 'change' if pk else 'add'
    require(request.user, model, action)
    obj = get_scoped_object(request.user, model, pk) if pk else None
    form = config['form'](request.POST or None, request.FILES or None, instance=obj)
    formset_factory = config.get('formset')
    questions_locked = bool(formset_factory and obj and getattr(obj, 'responses', None) is not None and obj.responses.exists())
    formset = formset_factory(request.POST or None, instance=obj or model()) if formset_factory and not questions_locked else None
    area = _area(request, obj)
    if model is Announcement and 'category' in form.fields:
        if area == 'life':
            form.fields.pop('category', None)       # Life at Vishakha items are always photos; the person picks an album instead
            form.instance.category = 'gallery'
            form.fields['album'].label = 'Category'
            form.fields['album'].required = False
            form.fields['album'].choices = [('', 'Choose a category (optional)')] + list(Announcement.ALBUM_CHOICES)
        else:
            form.fields['category'].choices = [c for c in form.fields['category'].choices if c[0] != 'gallery']
            form.fields.pop('album', None)
    if model is Resource and 'kind' in form.fields and not is_policy_editor(request.user):
        keep = tuple(Resource.LIFE_VIDEO_KINDS) if area == 'life' else None
        form.fields['kind'].choices = [c for c in form.fields['kind'].choices if (
            (c[0] in keep) if keep else (c[0] not in tuple(Resource.LIFE_VIDEO_KINDS) + HIDDEN_KINDS or (obj and obj.kind == c[0])))]
        if not obj and area == 'life':
            form.initial['kind'] = 'corporate_film'
    if model is Resource and is_policy_editor(request.user):
        form.fields['kind'].choices = [('policy', 'Policy')]
        form.fields['kind'].initial = 'policy'
    forms_ok = False
    if request.method == 'POST':
        forms_ok = form.is_valid() and (formset is None or formset.is_valid())
        if forms_ok and config.get('cross_validate'):
            config['cross_validate'](form, formset)
            forms_ok = not form.errors and (formset is None or all(not f.errors for f in formset.forms))
    if request.method == 'POST' and forms_ok:
        intent = request.POST.get('save_action', 'draft')
        if intent not in ('draft', 'submit', 'publish', 'schedule'):
            raise PermissionDenied('Invalid content action.')
        if intent == 'submit' and can_approve(request.user, model):
            raise PermissionDenied('Approvers cannot submit content for approval. Use the approval review actions instead.')
        if intent in ('publish', 'schedule') and not may_publish(request.user, model):
            raise PermissionDenied('Only an authorized approver may publish content.')
        previous_status = obj.approval_status if obj else None
        record = form.save(commit=False)
        if model is Resource and is_policy_editor(request.user):
            record.kind = 'policy'
        # Edits must never leave an unreviewed version publicly visible.
        record.is_published = False
        record.reviewed_by = None
        record.reviewed_at = None
        record.review_note = ''
        if intent == 'draft':
            record.approval_status = 'draft'
        elif intent == 'submit':
            record.approval_status = 'pending'
            record.submitted_by = request.user
            record.submitted_at = timezone.now()
        elif intent == 'publish':
            record.approval_status = 'approved'
            record.is_published = True
            record.published_at = timezone.now()
            record.reviewed_by = request.user
            record.reviewed_at = timezone.now()
        else:
            scheduled = form.cleaned_data.get('published_at')
            if not scheduled or scheduled <= timezone.now():
                form.add_error('published_at', 'To schedule, choose a future date and time (IST) in Advanced options.')
            else:
                record.approval_status = 'approved'
                record.is_published = True
                record.published_at = scheduled
                record.reviewed_by = request.user
                record.reviewed_at = timezone.now()
        if not form.errors:
            with transaction.atomic():
                record.save()
                form.save_m2m()
                if formset is not None:
                    formset.instance = record
                    formset.save()
                audit(request.user, slug, record, {'draft':'draft_saved', 'submit':'submitted', 'publish':'published', 'schedule':'scheduled'}[intent])
                if intent == 'submit':
                    notify_approvers(request.user, slug, model, record, 'resubmitted' if previous_status == 'rejected' else 'pending')
            messages.success(request, {
                'draft': 'Saved as draft.',
                'submit': 'Submitted for approval. It is not visible to employees yet.',
                'publish': 'Published to the employee portal.',
                'schedule': 'Approved and scheduled for the selected IST date and time.',
            }[intent])
            return redirect(reverse('content_manager:list', args=[slug]) + ('?area=life' if area == 'life' else ''))
    data = manager_context(request)
    data.update(area=area, audit_events=ContentAuditEvent.objects.filter(section=slug, object_id=obj.pk).select_related('actor')[:100] if obj else [], config=config, slug=slug, form=form, editing=bool(pk), record=obj, can_publish=may_publish(request.user, model), can_submit=allowed(request.user, model, 'change') and not can_approve(request.user, model),
                formset=formset, questions_locked=questions_locked)
    return render(request, 'content_manager/form.html', data)


@never_cache
@login_required
def delete(request, slug, pk):
    config = section_or_404(slug)
    model = config['model']
    require(request.user, model, 'delete')
    record = get_scoped_object(request.user, model, pk)
    if request.method == 'POST':
        with transaction.atomic():
            audit(request.user, slug, record, 'deleted')
            record.delete()
        messages.success(request, 'Content deleted.')
        return _after_action(request, slug)
    data = manager_context(request)
    data.update(config=config, slug=slug, record=record, from_queue=request.GET.get('next') == 'queue',
                back_url=_queue_url(request) if request.GET.get('next') == 'queue' else reverse('content_manager:list', args=[slug]) + ('?area=life' if _area(request, record) == 'life' else ''))
    return render(request, 'content_manager/delete.html', data)


@never_cache
@login_required
@require_POST
def toggle_publish(request, slug, pk):
    config = section_or_404(slug)
    model = config['model']
    require(request.user, model, 'change')
    if not can_approve(request.user, model):
        raise PermissionDenied('Submit this item for approval instead.')
    record = get_scoped_object(request.user, model, pk)
    record.is_published = not record.is_published
    if record.is_published:
        record.approval_status = 'approved'
        record.reviewed_by = request.user
        record.reviewed_at = timezone.now()
        record.published_at = timezone.now()
    else:
        record.approval_status = 'draft'
    with transaction.atomic():
        record.save(update_fields=['is_published', 'approval_status', 'reviewed_by', 'reviewed_at', 'published_at', 'updated_at'])
        audit(request.user, slug, record, 'published' if record.is_published else 'unpublished')
    messages.success(request, 'Published on the employee portal.' if record.is_published else 'Moved back to drafts.')
    return redirect('content_manager:list', slug=slug)


@never_cache
@login_required
@require_POST
def archive(request, slug, pk):
    """Archive (hide and tidy away) or restore an item. Restored items come back as drafts."""
    config = section_or_404(slug)
    model = config['model']
    require(request.user, model, 'change')
    if not can_approve(request.user, model):
        raise PermissionDenied('Only an approver can archive or restore content.')
    record = get_scoped_object(request.user, model, pk)
    record.is_archived = not record.is_archived
    record.archived_at = timezone.now() if record.is_archived else None
    record.is_published = False
    record.approval_status = 'draft'
    with transaction.atomic():
        record.save(update_fields=['is_archived', 'archived_at', 'is_published', 'approval_status', 'updated_at'])
        audit(request.user, slug, record, 'archived' if record.is_archived else 'restored')
    messages.success(request, 'Archived. Employees no longer see it.' if record.is_archived else 'Restored as a draft. Publish it again when ready.')
    if request.POST.get('next') == 'archive':
        return redirect('content_manager:archive_page')
    return redirect('content_manager:list', slug=slug)


def _queue_url(request):
    """The approval queue with the filters the reviewer had (only known, short values are carried over)."""
    params = {k: (request.POST.get(k) or request.GET.get(k) or '')[:100] for k in ('section', 'status', 'q', 'page')}
    params = {k: v for k, v in params.items() if v}
    return reverse('content_manager:approval_queue') + ('?' + urlencode(params) if params else '')


def _after_action(request, slug):
    if (request.POST.get('next') or request.GET.get('next')) == 'queue':
        return redirect(_queue_url(request))
    return redirect('content_manager:list', slug=slug)


@never_cache
@login_required
@require_POST
def review(request, slug, pk):
    config = section_or_404(slug)
    model = config['model']
    if not can_approve(request.user, model):
        raise PermissionDenied('Only designated approvers can review submissions.')
    record = get_scoped_object(request.user, model, pk)
    if record.approval_status != 'pending':
        messages.error(request, 'This item is not awaiting approval.')
        return _after_action(request, slug)
    action = request.POST.get('decision')
    if action not in ('approve', 'reject'):
        raise PermissionDenied('Invalid review decision.')
    note = request.POST.get('review_note', '').strip()[:2000]
    if action == 'reject' and not note:
        messages.error(request, 'Please explain what needs to be changed.')
        return _after_action(request, slug)
    record.approval_status = 'approved' if action == 'approve' else 'rejected'
    record.is_published = action == 'approve'
    if action == 'approve' and record.published_at <= timezone.now():
        record.published_at = timezone.now()
    record.reviewed_by = request.user
    record.reviewed_at = timezone.now()
    record.review_note = note
    with transaction.atomic():
        record.save()
        audit(request.user, slug, record, 'approved' if action == 'approve' else 'changes_requested', note)
        notify(record.submitted_by, request.user, slug, record, 'approved' if action == 'approve' else 'changes',
               'Your content was approved.' if action == 'approve' else note)
    messages.success(request, 'Approved for publication.' if action == 'approve' else 'Returned to creator with feedback.')
    return _after_action(request, slug)


@never_cache
@login_required
@require_POST
def dismiss_notification(request, pk):
    """The X in the bell: mark one of my notifications as read so it leaves the pop-up (it stays in the notification center)."""
    notification = get_object_or_404(ContentNotification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])
    unread = ContentNotification.objects.filter(recipient=request.user, is_read=False).count()
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'unread': unread})
    return redirect('content_manager:dashboard')


def notification_destination(request, notification):
    """Where a notification should take its reader: the exact item, never just the overview."""
    user = request.user
    if notification.section == 'feedback' and (user.is_superuser or user.has_perm('portal.view_feedback')):
        return reverse('content_manager:feedback')
    config = SECTIONS.get(notification.section)
    if not config or not (any(allowed(user, config['model'], a) for a in ('view', 'add', 'change')) or can_approve(user, config['model'])):
        return reverse('content_manager:notification_center')
    slug, model = notification.section, config['model']
    record = scoped_queryset(user, model).filter(pk=notification.object_id).first()
    if record is None:
        messages.info(request, 'That item was removed or is no longer available.')
        return reverse('content_manager:list', args=[slug])
    can_change = allowed(user, model, 'change')
    if notification.kind in ('pending', 'resubmitted') and can_change and can_approve(user, model) and record.approval_status == 'pending':
        return reverse('content_manager:approval_queue') + '?' + urlencode({'section': slug, 'status': 'pending', 'q': record.title[:100]})
    if can_change:
        return reverse('content_manager:edit', args=[slug, record.pk])
    return reverse('content_manager:list', args=[slug])


def _open_notification(request, pk):
    notification = get_object_or_404(ContentNotification, pk=pk, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=['is_read'])
    return redirect(notification_destination(request, notification))


@never_cache
@login_required
@require_POST
def mark_notification_read(request, pk):
    return _open_notification(request, pk)


@never_cache
@login_required
def notification_go(request, pk):
    """Same as opening from the list, but a plain link: used by the phone/browser pop-up and the bell on the employee pages."""
    return _open_notification(request, pk)


@never_cache
@login_required
def notification_center(request):
    # Recipient-filtered: employees cannot read another employee's notifications.
    data = manager_context(request)
    status = request.GET.get('status', 'all')
    notifications = ContentNotification.objects.filter(recipient=request.user).select_related('actor')
    if status == 'unread':
        notifications = notifications.filter(is_read=False)
    elif status not in ('all', 'unread'):
        status = 'all'
    data.update(notification_records=notifications[:100], notification_status=status)
    return render(request, 'content_manager/notifications.html', data)


@never_cache
@login_required
@require_POST
def mark_all_notifications_read(request):
    updated = ContentNotification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    messages.success(request, f'{updated} notification(s) marked as read.')
    return redirect('content_manager:notification_center')


@never_cache
@login_required
def approval_history(request, slug, pk):
    config = section_or_404(slug)
    model = config['model']
    if not any(allowed(request.user, model, action) for action in ('view', 'add', 'change')) and not can_approve(request.user, model):
        raise PermissionDenied('You cannot view this content.')
    record = get_scoped_object(request.user, model, pk)
    data = manager_context(request)
    data.update(config=config, slug=slug, record=record,
        audit_events=ContentAuditEvent.objects.filter(section=slug, object_id=pk).select_related('actor')[:200])
    return render(request, 'content_manager/approval_history.html', data)


@never_cache
@login_required
def approval_queue(request):
    """Cross-module queue, scoped to modules this reviewer may approve."""
    permitted = [(slug, config) for slug, config in SECTIONS.items()
                 if can_approve(request.user, config['model']) and allowed(request.user, config['model'], 'change')]
    if not permitted:
        raise PermissionDenied('You do not have approval permissions.')
    section = request.GET.get('section', 'all')
    if section not in ('all', *(slug for slug, _ in permitted)):
        raise Http404('Unknown or unauthorized approval section')
    status = request.GET.get('status', 'pending')
    if status not in ('pending', 'approved', 'rejected', 'all'):
        status = 'pending'
    query = request.GET.get('q', '').strip()[:100]
    rows = []
    counts = {'pending': 0, 'approved': 0, 'rejected': 0}
    for slug, config in permitted:
        model = config['model']
        base = scoped_queryset(request.user, model)
        for key in counts:
            counts[key] += base.filter(approval_status=key).count()
        if section != 'all' and section != slug:
            continue
        items = base.select_related('submitted_by', 'reviewed_by')
        if status != 'all':
            items = items.filter(approval_status=status)
        if query:
            items = items.filter(Q(title__icontains=query) | Q(summary__icontains=query))
        for obj in items.order_by('-updated_at')[:250]:
            rows.append({'slug': slug, 'section_title': config['title'], 'record': obj,
                         'submitted_by': obj.submitted_by, 'updated_at': obj.updated_at,
                         'can_delete': allowed(request.user, model, 'delete')})
    rows.sort(key=lambda row: (row['updated_at'], row['record'].pk), reverse=True)
    page = Paginator(rows, 25).get_page(request.GET.get('page'))
    data = manager_context(request)
    data.update(queue_rows=page, queue_sections=permitted, selected_section=section,
                selected_status=status, query=query, queue_counts=counts)
    return render(request, 'content_manager/approval_queue.html', data)


@never_cache
@login_required
def approval_queue_export(request):
    """CSV export uses the same permission and policy-only scoping as the queue."""
    permitted = [(slug, config) for slug, config in SECTIONS.items()
                 if can_approve(request.user, config['model']) and allowed(request.user, config['model'], 'change')]
    if not permitted:
        raise PermissionDenied('You do not have approval permissions.')
    section = request.GET.get('section', 'all')
    if section not in ('all', *(slug for slug, _ in permitted)):
        raise Http404('Unknown or unauthorized approval section')
    status = request.GET.get('status', 'pending')
    if status not in ('pending', 'approved', 'rejected', 'all'):
        status = 'pending'
    query = request.GET.get('q', '').strip()[:100]
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="vishakha_approval_queue.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(['Module', 'ID', 'Title', 'Status', 'Submitted By', 'Submitted At (IST)', 'Reviewed By', 'Reviewed At (IST)', 'Last Updated (IST)'])
    def safe(value):
        text = str(value or '')
        return "'" + text if text.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else text
    def local(value):
        return timezone.localtime(value).strftime('%Y-%m-%d %H:%M') if value else ''
    for slug, config in permitted:
        if section != 'all' and section != slug:
            continue
        qs = scoped_queryset(request.user, config['model']).select_related('submitted_by', 'reviewed_by')
        if status != 'all':
            qs = qs.filter(approval_status=status)
        if query:
            qs = qs.filter(Q(title__icontains=query) | Q(summary__icontains=query))
        for obj in qs.order_by('-updated_at')[:1000]:
            writer.writerow([config['title'], obj.pk, safe(obj.title), obj.get_approval_status_display(),
                             safe(obj.submitted_by.get_username() if obj.submitted_by else ''), local(obj.submitted_at),
                             safe(obj.reviewed_by.get_username() if obj.reviewed_by else ''), local(obj.reviewed_at), local(obj.updated_at)])
    return response


# Step 14: approver-only operational analytics. All queries use existing role-scoped
# models; no personal or cross-department data is exposed to unauthorized users.
def _analytics_data(request):
    permitted = [(slug, cfg) for slug, cfg in SECTIONS.items()
                 if can_approve(request.user, cfg['model'])]
    if not permitted:
        raise PermissionDenied('Only department approvers may view approval analytics.')
    section = request.GET.get('section', 'all')
    if section not in ('all', *(slug for slug, _ in permitted)):
        raise Http404('Unknown or unauthorized module')
    try:
        overdue_hours = int(request.GET.get('hours', '48'))
    except (TypeError, ValueError):
        overdue_hours = 48
    if overdue_hours not in (24, 48, 72):
        overdue_hours = 48
    now = timezone.now()
    cutoff = now - timedelta(hours=overdue_hours)
    rows = []
    overdue_rows = []
    total_pending = total_approved = total_rejected = total_draft = 0
    durations = []
    for slug, cfg in permitted:
        if section != 'all' and section != slug:
            continue
        qs = scoped_queryset(request.user, cfg['model'])
        counts = {key: qs.filter(approval_status=key).count()
                  for key in ('pending', 'approved', 'rejected', 'draft')}
        pending = qs.filter(approval_status='pending')
        overdue = pending.filter(submitted_at__isnull=False, submitted_at__lt=cutoff)
        # Records lacking a submission timestamp cannot be classified as overdue.
        overdue_count = overdue.count()
        module_durations = []
        for item in qs.filter(approval_status='approved', submitted_at__isnull=False,
                              reviewed_at__isnull=False).values('submitted_at','reviewed_at').iterator():
            seconds = (item['reviewed_at'] - item['submitted_at']).total_seconds()
            if seconds >= 0:
                module_durations.append(seconds / 3600)
        durations.extend(module_durations)
        rows.append({'slug':slug, 'name':cfg['title'], 'pending':counts['pending'],
                     'approved':counts['approved'], 'rejected':counts['rejected'],
                     'draft':counts['draft'], 'overdue':overdue_count,
                     'average_hours':round(mean(module_durations), 1) if module_durations else None,
                     'measured':len(module_durations)})
        for record in overdue.order_by('submitted_at')[:100]:
            overdue_rows.append({'slug':slug, 'module':cfg['title'], 'record':record,
                                 'hours_waiting':round((now-record.submitted_at).total_seconds()/3600,1)})
        total_pending += counts['pending']; total_approved += counts['approved']
        total_rejected += counts['rejected']; total_draft += counts['draft']
    overdue_rows.sort(key=lambda x:x['hours_waiting'], reverse=True)
    return {'analytics_modules':rows, 'overdue_rows':overdue_rows[:100],
            'selected_section':section, 'analytics_sections':permitted,
            'overdue_hours':overdue_hours,
            'analytics_totals':{'pending':total_pending, 'approved':total_approved,
                                'rejected':total_rejected, 'draft':total_draft,
                                'overdue':sum(r['overdue'] for r in rows),
                                'average_hours':round(mean(durations),1) if durations else None,
                                'measured':len(durations)}}


@never_cache
@login_required
def approval_analytics(request):
    data = manager_context(request)
    data.update(_analytics_data(request))
    return render(request, 'content_manager/approval_analytics.html', data)


@never_cache
@login_required
def approval_analytics_export(request):
    data = _analytics_data(request)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="vishakha_approval_analytics.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(['Module','Pending','Approved','Changes Requested','Drafts',
                     f'Overdue (>{data["overdue_hours"]}h)', 'Average Review Hours', 'Measured Approvals'])
    def safe(value):
        value = str(value or '')
        return "'" + value if value.lstrip().startswith(('=','+','-','@','\t','\r')) else value
    for row in data['analytics_modules']:
        writer.writerow([safe(row['name']), row['pending'], row['approved'], row['rejected'],
                         row['draft'], row['overdue'], row['average_hours'] if row['average_hours'] is not None else '', row['measured']])
    return response
