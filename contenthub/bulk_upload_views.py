"""Content Manager: the Bulk upload page (one screen for every section)."""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import bulk_upload as bu
from .manager_views import manager_context


def _available(user):
    return [s for s in bu.specs().values() if bu.can_add(user, s)]


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def bulk_upload(request):
    options = _available(request.user)
    order = ['life_videos', 'announcements', 'resources', 'events', 'joiners', 'recognition', 'jobs', 'thoughts']
    options.sort(key=lambda o: order.index(o.key) if o.key in order else 99)
    if not options:
        raise PermissionDenied('You do not have permission to add content.')
    by_key = {s.key: s for s in options}
    photos_ok = 'announcements' in by_key
    wanted = request.POST.get('type') or request.GET.get('type') or ''
    is_photos = photos_ok and wanted == 'photos'
    chosen = by_key.get(wanted) or (by_key['announcements'] if is_photos else options[0])
    report, problem = None, ''
    if request.method == 'POST' and is_photos:
        try:
            report = bu.run_photos(request.user, request.FILES.getlist('photos'), request.POST.get('caption', ''),
                                   mode=request.POST.get('mode') or 'draft', check_only=bool(request.POST.get('check_only')))
        except bu.UploadProblem as exc:
            problem = str(exc)
    elif request.method == 'POST':
        sheet = request.FILES.get('file')
        if sheet is None:
            problem = 'Please choose the Excel or CSV file to upload.'
        else:
            try:
                report = bu.run(request.user, chosen, sheet.name, sheet.read(), request.FILES.get('files_zip'),
                                mode=request.POST.get('mode') or 'draft', check_only=bool(request.POST.get('check_only')))
            except bu.UploadProblem as exc:
                problem = str(exc)
    data = manager_context(request)
    where, portal = (bu.PHOTOS_WHERE, '/life/') if is_photos else (chosen.where, chosen.portal)
    review = ('?area=life' if is_photos or chosen.key == 'life_videos' else '')
    data.update(where=where, portal=portal, review_query=review, kind_where=bu.KIND_WHERE, options=options, chosen=chosen, is_photos=is_photos, photos_ok=photos_ok, max_photos=bu.MAX_PHOTOS, report=report, problem=problem, page='bulk_upload',
                can_publish=bu.can_publish(request.user, chosen), has_approval=chosen.key != 'recognition',
                max_rows=bu.MAX_ROWS, excel_ready=bu.openpyxl is not None,
                mode=request.POST.get('mode') or 'draft', n_created=len(report.created) if report else 0,
                n_skipped=len(report.skipped) if report else 0, n_duplicates=len(report.duplicates) if report else 0,
                has_files=any(c.kind == 'file' for c in chosen.cols), columns=chosen.cols)
    return render(request, 'content_manager/bulk_upload.html', data)


@never_cache
@login_required
def sample(request, key):
    spec = bu.specs().get(key)
    if spec is None or not bu.can_add(request.user, spec):
        raise Http404('No such upload type')
    content, name, ctype = bu.sample_file(spec, 'csv' if request.GET.get('format') == 'csv' else 'xlsx')
    r = HttpResponse(content, content_type=ctype)
    r['Content-Disposition'] = f'attachment; filename="{name}"'
    return r
