"""Content Manager: upload and maintain the birthday list."""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import birthday_import as bi
from .manager_views import allowed, manager_context
from .models import Birthday


class PersonForm(forms.ModelForm):
    class Meta:
        model = Birthday
        fields = ['person_name', 'employee_id', 'department', 'month', 'day']

    def clean(self):
        data = super().clean()
        import calendar
        m, d = data.get('month'), data.get('day')
        if m and d and (not 1 <= m <= 12 or d < 1 or d > calendar.monthrange(2000, m)[1]):
            raise forms.ValidationError('That day does not exist in that month.')
        data['employee_id'] = (data.get('employee_id') or '').strip().upper()
        return data


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def birthdays(request):
    if not allowed(request.user, Birthday, 'view'):
        raise PermissionDenied('You do not have access to birthdays.')
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'upload':
            if not allowed(request.user, Birthday, 'add'):
                raise PermissionDenied('You may not upload birthdays.')
            f = request.FILES.get('file')
            if f is None:
                messages.error(request, 'Please choose a file to upload.')
            else:
                try:
                    parsed = bi.parse_upload(f.name, f.read())
                except bi.ImportProblem as exc:
                    messages.error(request, str(exc))
                else:
                    replace = bool(request.POST.get('replace_all')) and allowed(request.user, Birthday, 'delete')
                    created, updated, removed = bi.apply_rows(parsed.rows, replace_all=replace)
                    messages.success(request, f'Birthday list saved: {created} added, {updated} updated' + (f', {removed} removed' if replace else '') + '.')
                    for w in parsed.warnings[:15]:
                        messages.warning(request, w)
                    if len(parsed.warnings) > 15:
                        messages.warning(request, f'... and {len(parsed.warnings) - 15} more rows were skipped.')
        elif action == 'add':
            if not allowed(request.user, Birthday, 'add'):
                raise PermissionDenied('You may not add birthdays.')
            form = PersonForm(request.POST)
            if form.is_valid():
                try:
                    form.save()
                    messages.success(request, 'Added.')
                except Exception:
                    messages.error(request, 'That person is already in the list.')
            else:
                messages.error(request, ' '.join(e for errs in form.errors.values() for e in errs))
        elif action == 'delete':
            if not allowed(request.user, Birthday, 'delete'):
                raise PermissionDenied('You may not delete birthdays.')
            Birthday.objects.filter(pk=request.POST.get('pk') or 0).delete()
            messages.success(request, 'Removed.')
        return redirect('content_manager:birthdays')
    q = (request.GET.get('q') or '').strip()[:100]
    qs = Birthday.objects.all()
    if q:
        qs = qs.filter(person_name__icontains=q) | qs.filter(employee_id__icontains=q) | qs.filter(department__icontains=q)
    page = Paginator(qs.order_by('month', 'day', 'person_name'), 50).get_page(request.GET.get('page'))
    data = manager_context(request)
    data.update(people=page, query=q, total=Birthday.objects.count(), can_add=allowed(request.user, Birthday, 'add'),
                can_delete=allowed(request.user, Birthday, 'delete'), excel_ready=bi.excel_available())
    return render(request, 'content_manager/birthdays.html', data)


@never_cache
@login_required
def sample(request):
    if not allowed(request.user, Birthday, 'view'):
        raise PermissionDenied('You do not have access to birthdays.')
    content, name, ctype = bi.build_sample()
    r = HttpResponse(content, content_type=ctype)
    r['Content-Disposition'] = f'attachment; filename="{name}"'
    return r
