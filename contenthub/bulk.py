"""Content Manager: act on many items at once (publish, move to drafts, approve, archive, restore, delete).
Every item goes through the same permission and scoping rules as its single-item action; anything not allowed is skipped and counted."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .manager_views import SECTIONS, allowed, audit, can_approve, notify, scoped_queryset, section_or_404

MAX_ITEMS = 200
ACTIONS = ('publish', 'draft', 'approve', 'archive', 'restore', 'delete')
DONE = {'publish': 'published', 'draft': 'moved to drafts', 'approve': 'approved', 'archive': 'archived', 'restore': 'restored as drafts', 'delete': 'deleted'}


def _check_permission(user, model, action):
    if action == 'delete':
        return allowed(user, model, 'delete')
    return allowed(user, model, 'change') and can_approve(user, model)


def _apply(user, slug, model, record, action):
    """Do one action on one record. Returns True if something changed."""
    now = timezone.now()
    if action == 'delete':
        audit(user, slug, record, 'deleted')
        record.delete()
        return True
    if action == 'publish':
        if record.is_archived or record.is_published:
            return False
        record.is_published, record.approval_status = True, 'approved'
        record.reviewed_by, record.reviewed_at, record.published_at = user, now, now
        fields, log = ['is_published', 'approval_status', 'reviewed_by', 'reviewed_at', 'published_at', 'updated_at'], 'published'
    elif action == 'draft':
        if record.is_archived or not (record.is_published or record.approval_status == 'pending'):
            return False
        record.is_published, record.approval_status = False, 'draft'
        fields, log = ['is_published', 'approval_status', 'updated_at'], 'unpublished'
    elif action == 'approve':
        if record.approval_status != 'pending' or record.is_archived:
            return False
        record.approval_status, record.is_published = 'approved', True
        record.reviewed_by, record.reviewed_at = user, now
        if record.published_at <= now:
            record.published_at = now
        fields, log = ['approval_status', 'is_published', 'reviewed_by', 'reviewed_at', 'published_at', 'updated_at'], 'approved'
    elif action == 'archive':
        if record.is_archived:
            return False
        record.is_archived, record.archived_at, record.is_published, record.approval_status = True, now, False, 'draft'
        fields, log = ['is_archived', 'archived_at', 'is_published', 'approval_status', 'updated_at'], 'archived'
    else:  # restore
        if not record.is_archived:
            return False
        record.is_archived, record.archived_at, record.is_published, record.approval_status = False, None, False, 'draft'
        fields, log = ['is_archived', 'archived_at', 'is_published', 'approval_status', 'updated_at'], 'restored'
    record.save(update_fields=fields)
    audit(user, slug, record, log)
    if action == 'approve':
        notify(record.submitted_by, user, slug, record, 'approved', 'Your content was approved.')
    return True


def _run(request, targets):
    """targets: list of (slug, pk). Returns (changed, skipped)."""
    action = request.POST.get('action')
    if action not in ACTIONS:
        raise PermissionDenied('Unknown action.')
    changed = skipped = 0
    with transaction.atomic():
        for slug, pk in targets[:MAX_ITEMS]:
            config = SECTIONS.get(slug)
            if not config:
                skipped += 1
                continue
            model = config['model']
            if not _check_permission(request.user, model, action):
                skipped += 1
                continue
            record = scoped_queryset(request.user, model).filter(pk=pk).first()
            if record is None or not _apply(request.user, slug, model, record, action):
                skipped += 1
                continue
            changed += 1
    if changed:
        msg = '%d item%s %s.' % (changed, '' if changed == 1 else 's', DONE[action])
        if skipped:
            msg += ' %d skipped (not allowed or not applicable).' % skipped
        messages.success(request, msg)
    else:
        messages.error(request, 'Nothing was changed: the selected items cannot be %s.' % DONE[action])
    return changed, skipped


def _ids(request):
    out = []
    for value in request.POST.getlist('ids'):
        if value.isdigit():
            out.append(int(value))
    return out


@never_cache
@login_required
@require_POST
def bulk(request, slug):
    section_or_404(slug)
    ids = _ids(request)
    if not ids:
        messages.error(request, 'Tick at least one item first.')
    else:
        _run(request, [(slug, pk) for pk in ids])
    back = request.POST.get('back') or ''
    if back.startswith('/content-manager/') and not back.startswith('//'):
        return redirect(back)
    return redirect('content_manager:list', slug=slug)


@never_cache
@login_required
@require_POST
def archive_bulk(request):
    targets = []
    for value in request.POST.getlist('items'):
        slug, _, pk = value.partition(':')
        if pk.isdigit():
            targets.append((slug, int(pk)))
    if not targets:
        messages.error(request, 'Tick at least one item first.')
    else:
        _run(request, targets)
    return redirect('content_manager:archive_page')
