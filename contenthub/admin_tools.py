"""Administrator-only Content Manager pages: usage reports, sign-in security and "send a notification"."""
import csv
import io
from datetime import datetime, timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from portal import lockout
from portal.models import LoginAttempt, PageView, SecuritySettings
from .exports import table_response
from .manager_views import manager_context
from .models import Announcement

EXPORT_LIMIT = 50000


def is_admin(user):
    return bool(user.is_authenticated and user.is_active and user.is_superuser)       # Super Admin only


def perm_required(*perms):
    """For tools a department (not only the Super Admin) may use: needs every listed permission."""
    def deco(view):
        @login_required
        def wrapper(request, *args, **kwargs):
            u = request.user
            if not (u.is_active and (u.is_superuser or all(u.has_perm(p) for p in perms))):
                raise PermissionDenied('You do not have access to this page.')
            return view(request, *args, **kwargs)
        wrapper.__name__ = view.__name__
        return never_cache(wrapper)
    return deco


def admin_required(view):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('This page is for the Super Admin.')
        return view(request, *args, **kwargs)
    wrapper.__name__ = view.__name__
    return never_cache(wrapper)


def _safe(value):
    """Stop spreadsheet programs from running text that starts with = + - @ as a formula."""
    value = '' if value is None else str(value)
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else value


# ------------------------------------------------------------------ usage report
def _range(request):
    today = timezone.localdate()
    try:
        days = int(request.GET.get('days', 30))
    except ValueError:
        days = 30
    start_raw, end_raw = request.GET.get('from', ''), request.GET.get('to', '')
    try:
        start = datetime.strptime(start_raw, '%Y-%m-%d').date() if start_raw else None
        end = datetime.strptime(end_raw, '%Y-%m-%d').date() if end_raw else None
    except ValueError:
        start = end = None
    if start and end and start <= end:
        return start, end, 'custom'
    days = days if days in (1, 7, 30, 90, 365) else 30
    return today - timedelta(days=days - 1), today, str(days)


def _aware(day, end=False):
    t = datetime.combine(day + timedelta(days=1) if end else day, datetime.min.time())
    return timezone.make_aware(t)


def _usage(request):
    start, end, mode = _range(request)
    qs = PageView.objects.filter(at__gte=_aware(start), at__lt=_aware(end, end=True))
    total = qs.count()
    users = qs.values('employee_id').distinct().count()
    mobile = qs.filter(mobile=True).count()
    by_section = list(qs.values('section').annotate(views=Count('id'), people=Count('employee_id', distinct=True)).order_by('-views'))
    daily = list(qs.annotate(d=TruncDate('at')).values('d').annotate(views=Count('id'), people=Count('employee_id', distinct=True)).order_by('d'))
    top_refs = list(qs.exclude(ref='').values('ref').annotate(views=Count('id'), people=Count('employee_id', distinct=True)).order_by('-views')[:15])
    ids = {'news': set(), 'resource': set(), 'engage': set()}
    for row in top_refs:
        kind, _, pk = row['ref'].partition(':')
        if kind in ids and pk.isdigit():
            ids[kind].add(int(pk))
    from .models import Activity, Resource
    names = {'news': dict(Announcement.objects.filter(pk__in=ids['news']).values_list('pk', 'title')),
             'resource': {r.pk: (r.title, r.get_kind_display()) for r in Resource.objects.filter(pk__in=ids['resource'])},
             'engage': dict(Activity.objects.filter(pk__in=ids['engage']).values_list('pk', 'title'))}
    labels = {'news': 'News', 'engage': 'Poll / quiz / survey'}
    for row in top_refs:
        kind, _, pk = row['ref'].partition(':')
        pk = int(pk) if pk.isdigit() else None
        hit = names.get(kind, {}).get(pk)
        if kind == 'resource' and hit:
            row['title'], row['kind'] = hit
        else:
            row['title'], row['kind'] = (hit or row['ref']), labels.get(kind, '')
    top_users = list(qs.values('employee_id').annotate(views=Count('id'), last=Max('at')).order_by('-views')[:15])
    from employees.models import EmployeeProfile
    from portal.names import display_name
    from portal.presence import duration_text
    from portal.models import ActiveTime
    spent = ActiveTime.objects.filter(day__gte=start, day__lte=end)
    secs_by_emp = {}
    for p in EmployeeProfile.objects.filter(employee_id__in=[u['employee_id'] for u in top_users]).select_related('user'):
        secs = spent.filter(user=p.user).aggregate(t=Sum('seconds'))['t'] or 0
        secs_by_emp[p.employee_id] = (display_name(p.user), secs)
    for u in top_users:
        nm, secs = secs_by_emp.get(u['employee_id'], ('', 0))
        u['name'], u['time'] = nm, (duration_text(secs) if secs else '')
    total_secs = spent.aggregate(t=Sum('seconds'))['t'] or 0
    time_people = spent.filter(seconds__gt=0).values('user').distinct().count()
    peak = max([d['views'] for d in daily], default=0)
    for d in daily:
        d['pct'] = round(d['views'] * 100 / peak) if peak else 0
    return {'start': start, 'end': end, 'mode': mode, 'qs': qs, 'total': total, 'users': users, 'mobile': mobile,
            'mobile_pct': round(mobile * 100 / total) if total else 0, 'by_section': by_section, 'daily': daily,
            'top_refs': top_refs, 'top_users': top_users, 'time_total': duration_text(total_secs) if total_secs else '0 min',
            'time_avg': duration_text(total_secs // time_people) if time_people else '', 'time_people': time_people,
            'time_since': ActiveTime.objects.order_by('day').values_list('day', flat=True).first()}


@admin_required
def usage_report(request):
    data = _usage(request)
    fmt = request.GET.get('export')
    if fmt in ('csv', 'xlsx'):
        return _export_usage(data, fmt)
    ctx = manager_context(request)
    ctx.update({k: v for k, v in data.items() if k != 'qs'})
    ctx['tracked_since'] = PageView.objects.order_by('at').values_list('at', flat=True).first()
    return render(request, 'content_manager/usage_report.html', ctx)


def _name_map(ids):
    from employees.models import EmployeeProfile
    from portal.names import display_name
    return {p.employee_id: display_name(p.user) for p in EmployeeProfile.objects.filter(employee_id__in=set(ids)).select_related('user')}


def _export_usage(data, fmt):
    rows = list(data['qs'].order_by('-at').values_list('at', 'employee_id', 'section', 'path', 'mobile')[:EXPORT_LIMIT])
    names = _name_map(r[1] for r in rows)
    stamp = f"{data['start']:%Y%m%d}-{data['end']:%Y%m%d}"
    raw_head = ['Date and time (IST)', 'Employee ID', 'Name', 'Section', 'Page', 'Device']
    raw = [[timezone.localtime(r[0]).strftime('%Y-%m-%d %H:%M'), _safe(r[1]), _safe(names.get(r[1], '')), _safe(r[2]), _safe(r[3]), 'Mobile' if r[4] else 'Desktop'] for r in rows]
    if fmt == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="vishakha_one_usage_{stamp}.csv"'
        resp.write('﻿')
        w = csv.writer(resp)
        w.writerow(raw_head)
        w.writerows(raw)
        return resp
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = 'Summary'
    ws.append(['Vishakha One usage report'])
    ws.append(['Period', f"{data['start']:%d %b %Y} to {data['end']:%d %b %Y}"])
    ws.append(['Page views', data['total']])
    ws.append(['Unique people', data['users']])
    ws.append(['Mobile share (%)', data['mobile_pct']])
    ws.append(['Total time used', data['time_total']])
    ws['A1'].font = Font(bold=True, size=14)

    def sheet(title, head, body):
        s = wb.create_sheet(title)
        s.append(head)
        for c in s[1]:
            c.font = Font(bold=True)
        for r in body:
            s.append(r)
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width = min(48, max(12, max(len(str(c.value or '')) for c in col) + 2))
    sheet('By section', ['Section', 'Page views', 'People'], [[_safe(r['section']), r['views'], r['people']] for r in data['by_section']])
    sheet('By day', ['Date', 'Page views', 'People'], [[r['d'].strftime('%Y-%m-%d'), r['views'], r['people']] for r in data['daily']])
    sheet('Most opened content', ['Item', 'Type', 'Views', 'People'], [[_safe(r['title']), r['kind'], r['views'], r['people']] for r in data['top_refs']])
    from portal.models import ActiveTime
    from portal.names import display_name
    from portal.presence import duration_text
    people = ActiveTime.objects.filter(day__gte=data['start'], day__lte=data['end']).values('user').annotate(t=Sum('seconds')).order_by('-t')
    from django.contrib.auth import get_user_model
    umap = {u.pk: u for u in get_user_model().objects.filter(pk__in=[r['user'] for r in people]).select_related('employee_profile')}
    sheet('Time used by person', ['Employee ID', 'Name', 'Minutes', 'Time'],
          [[_safe(getattr(getattr(umap[r['user']], 'employee_profile', None), 'employee_id', '') or umap[r['user']].get_username()), _safe(display_name(umap[r['user']])), round(r['t'] / 60, 1), duration_text(r['t'])]
           for r in people if r['user'] in umap])
    sheet('Page views', raw_head, raw)
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resp['Content-Disposition'] = f'attachment; filename="vishakha_one_usage_{stamp}.xlsx"'
    return resp


# ------------------------------------------------------------------ sign-in security
class SecurityForm(forms.ModelForm):
    class Meta:
        model = SecuritySettings
        fields = ['max_attempts', 'lockout_minutes', 'idle_timeout_minutes']
        labels = {'max_attempts': 'Wrong passwords allowed', 'lockout_minutes': 'Lock time (minutes)', 'idle_timeout_minutes': 'Sign out after being idle (minutes)'}

    def clean_lockout_minutes(self):
        v = self.cleaned_data['lockout_minutes']
        if v < 1 or v > 1440:
            raise forms.ValidationError('Choose between 1 and 1440 minutes.')
        return v

    def clean_max_attempts(self):
        v = self.cleaned_data['max_attempts']
        if v > 50:
            raise forms.ValidationError('Choose 50 or fewer, or 0 to switch the lock off.')
        return v

    def clean_idle_timeout_minutes(self):
        v = self.cleaned_data['idle_timeout_minutes']
        if v > 1440:
            raise forms.ValidationError('Choose 1440 minutes (one day) or fewer, or 0 to switch it off.')
        return v



def _named_attempts(attempts):
    """Attach the employee's name to each wrong-password row when the typed ID/email matches someone."""
    from django.contrib.auth import get_user_model
    from portal.names import display_name
    attempts = list(attempts)
    keys = {(a.key or '').strip() for a in attempts if a.key}
    found = {}
    User = get_user_model()
    for k in keys:
        u = (User.objects.filter(username__iexact=k).first() or User.objects.filter(email__iexact=k).first()
             or User.objects.filter(employee_profile__employee_id__iexact=k).first()
             or User.objects.filter(employee_profile__company_email__iexact=k).first())
        if u:
            found[k] = display_name(u)
    for a in attempts:
        a.person = found.get((a.key or '').strip(), '')
    return attempts


@admin_required
def security(request):
    cfg = SecuritySettings.current()
    if request.method == 'POST':
        form = SecurityForm(request.POST, instance=SecuritySettings.objects.first() or SecuritySettings())
        if form.is_valid():
            form.save()
            messages.success(request, 'Sign-in security settings saved.')
            return redirect('content_manager:security')
    else:
        form = SecurityForm(instance=cfg if cfg.pk else None)
    ctx = manager_context(request)
    from django.contrib.auth import get_user_model
    from portal import sessions as session_tools
    n_sessions, n_people = session_tools.count_sessions()
    ctx.update({'form': form, 'locked': lockout.locked_accounts(),
                'recent': _named_attempts(LoginAttempt.objects.filter(success=False)[:25]),
                'n_sessions': n_sessions, 'n_people': n_people})
    return render(request, 'content_manager/security.html', ctx)


@admin_required
@require_POST
def security_signout_all(request):
    from portal import sessions as session_tools
    if request.POST.get('confirm') != 'yes':
        messages.error(request, 'Nothing was done. Please confirm first.')
        return redirect('content_manager:security')
    sessions, people = session_tools.sign_out_everyone(keep_key=request.session.session_key)
    messages.success(request, f'{people} {"person was" if people == 1 else "people were"} signed out on {sessions} device{"" if sessions == 1 else "s"}. You stayed signed in.')
    return redirect('content_manager:security')


@admin_required
@require_POST
def signout_person(request):
    from django.contrib.auth import get_user_model
    from portal import sessions as session_tools
    from portal.names import display_name
    user = get_user_model().objects.filter(pk=request.POST.get('user_id') or 0).first()
    if user is None:
        messages.error(request, 'That person was not found.')
    else:
        n = session_tools.sign_out_user(user.pk, keep_key=request.session.session_key if user.pk == request.user.pk else None)
        messages.success(request, f'{display_name(user)} was signed out on {n} device{"" if n == 1 else "s"}.' if n else f'{display_name(user)} was not signed in anywhere.')
    return redirect(request.POST.get('back') if (request.POST.get('back') or '').startswith('/content-manager/') else 'content_manager:security')


@admin_required
@require_POST
def security_unlock(request):
    key = request.POST.get('key', '')
    n = lockout.unlock(key)
    messages.success(request, f'{key} can sign in again.' if n else f'{key} was not locked.')
    return redirect('content_manager:security')


# ------------------------------------------------------------------ send / schedule a notification
class NotificationForm(forms.Form):
    title = forms.CharField(max_length=120, label='Title', widget=forms.TextInput(attrs={'placeholder': 'For example: Office closed on Friday'}))
    message = forms.CharField(max_length=600, label='Message', widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'What should everyone know?'}))
    priority = forms.ChoiceField(choices=Announcement.PRIORITY_CHOICES, initial='normal', label='Importance')
    when = forms.ChoiceField(choices=[('now', 'Send now'), ('later', 'Schedule for later')], initial='now', widget=forms.RadioSelect, label='When')
    send_at = forms.DateTimeField(required=False, label='Date and time (IST)', input_formats=['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M'],
                                  widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'))

    def clean(self):
        data = super().clean()
        if data.get('when') == 'later':
            at = data.get('send_at')
            if not at:
                self.add_error('send_at', 'Choose the date and time to send it.')
            else:
                at = timezone.make_aware(at) if timezone.is_naive(at) else at
                if at <= timezone.now():
                    self.add_error('send_at', 'Choose a future date and time.')
                data['send_at'] = at
        return data


@admin_required
def send_notification(request):
    if request.method == 'POST':
        form = NotificationForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            later = d['when'] == 'later'
            now = timezone.now()
            Announcement.objects.create(
                title=d['title'], summary=d['message'][:240], body=d['message'], category='announcement', priority=d['priority'],
                is_published=True, approval_status='approved', published_at=d['send_at'] if later else now,
                submitted_by=request.user, reviewed_by=request.user, reviewed_at=now, submitted_at=now)
            messages.success(request, (f"Scheduled for {timezone.localtime(d['send_at']):%d %b %Y, %I:%M %p}. It will go out automatically." if later
                                       else 'Sent. Employees see it under Notifications, and a pop-up goes to everyone who allowed notifications.'))
            return redirect('content_manager:send_notification')
    else:
        form = NotificationForm()
    ctx = manager_context(request)
    now = timezone.now()
    recent = list(Announcement.objects.filter(category='announcement', submitted_by__isnull=False).order_by('-published_at')[:15])
    for a in recent:
        a.is_scheduled = a.published_at > now
    ctx.update({'form': form, 'recent': recent})
    return render(request, 'content_manager/send_notification.html', ctx)


# ------------------------------------------------------------------ rewards & recognition (admin only)
MAX_AWARD_IMAGE = 5 * 1024 * 1024


class AwardForm(forms.ModelForm):
    class Meta:
        from portal.models import Award as _A
        model = _A
        fields = ['person_name', 'designation', 'department', 'category', 'description', 'image', 'is_published']
        widgets = {'description': forms.Textarea(attrs={'rows': 5, 'maxlength': 1200}),
                   'image': forms.ClearableFileInput(attrs={'accept': 'image/png,image/jpeg,image/webp,image/gif,.webp'})}

    def clean_image(self):
        img = self.cleaned_data.get('image')
        if img and hasattr(img, 'size') and img.size > MAX_AWARD_IMAGE:
            raise forms.ValidationError('This image is larger than 5 MB. Please choose a smaller one.')
        return img


@perm_required('portal.view_award')
def recognition_admin(request):
    from portal.models import Award
    qs = Award.objects.all()
    q = (request.GET.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(person_name__icontains=q) | Q(department__icontains=q) | Q(category__icontains=q) | Q(description__icontains=q))
    fmt = request.GET.get('export')
    if fmt in ('csv', 'xlsx'):
        from django.db.models import Count as _C
        body = [[timezone.localtime(a.created_at).strftime('%Y-%m-%d'), a.person_name, a.designation, a.department, a.category, a.description, a.likes_n, 'Yes' if a.is_published else 'No']
                for a in qs.annotate(likes_n=_C('likes'))[:EXPORT_LIMIT]]
        return table_response(fmt, 'vishakha_one_recognitions', ['Date added', 'Name', 'Designation', 'Department', 'Award category', 'Description', 'Likes', 'Visible to employees'], body, 'Recognitions')
    ctx = manager_context(request)
    ctx.update({'rows': qs.annotate(likes_n=Count('likes'))[:200], 'query': q, 'total': Award.objects.count(), 'hidden_count': Award.objects.filter(is_published=False).count(), 'page': 'recognition_admin'})
    return render(request, 'content_manager/recognition_admin.html', ctx)


@perm_required('portal.view_award')
def recognition_likes(request, pk):
    """Who liked a recognition card (name, employee ID, when)."""
    from portal.models import Award, AwardLike
    from portal.names import display_name
    award = get_object_or_404(Award, pk=pk)
    likes = AwardLike.objects.filter(award=award).select_related('user', 'user__employee_profile').order_by('-created_at')
    rows = []
    for lk in likes:
        prof = getattr(lk.user, 'employee_profile', None)
        emp = (prof.employee_id if prof and prof.employee_id else '') or lk.user.get_username()
        rows.append({'name': display_name(lk.user), 'emp': emp, 'at': timezone.localtime(lk.created_at)})
    fmt = request.GET.get('export')
    if fmt in ('csv', 'xlsx'):
        body = [[r['name'], r['emp'], r['at'].strftime('%Y-%m-%d %H:%M')] for r in rows]
        return table_response(fmt, 'vishakha_one_recognition_likes', ['Name', 'Employee ID', 'Liked on'], body, 'Likes')
    ctx = manager_context(request)
    ctx.update({'award': award, 'rows': rows, 'page': 'recognition_admin'})
    return render(request, 'content_manager/recognition_likes.html', ctx)


@perm_required('portal.change_award')
def recognition_edit(request, pk=None):
    from portal.models import Award
    obj = get_object_or_404(Award, pk=pk) if pk else None
    form = AwardForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        saved = form.save(commit=False)
        if obj is None:
            saved.created_by = request.user
        saved.save()
        messages.success(request, 'Recognition saved.' if obj else 'Recognition added. Employees can see it now.' if saved.is_published else 'Recognition saved as hidden.')
        return redirect('content_manager:recognition_admin')
    ctx = manager_context(request)
    ctx.update({'form': form, 'obj': obj, 'page': 'recognition_admin'})
    return render(request, 'content_manager/recognition_form.html', ctx)


@perm_required('portal.change_award')
@require_POST
def recognition_toggle(request, pk):
    from portal.models import Award
    a = Award.objects.filter(pk=pk).first()
    if a:
        a.is_published = not a.is_published
        a.save(update_fields=['is_published', 'updated_at'])
        messages.success(request, 'Visible to employees again.' if a.is_published else 'Hidden from employees.')
    return redirect('content_manager:recognition_admin')


@perm_required('portal.delete_award')
@require_POST
def recognition_delete(request, pk):
    from portal.models import Award
    a = Award.objects.filter(pk=pk).first()
    if a:
        a.delete()
        messages.success(request, 'Recognition deleted.')
    return redirect('content_manager:recognition_admin')


# ------------------------------------------------------------------ privacy notice and consent (admin only)
class PrivacyForm(forms.ModelForm):
    ask_again = forms.BooleanField(required=False, label='Ask everyone to accept again', help_text='Tick this after a real change to the notice. Everyone is shown it again at their next visit.')

    class Meta:
        from portal.models import PrivacyNotice as _P
        model = _P
        fields = ['title', 'body', 'body_hi']
        labels = {'title': 'Heading', 'body': 'Notice (English)', 'body_hi': 'Notice (Hindi, optional)'}
        widgets = {'body': forms.Textarea(attrs={'rows': 16}), 'body_hi': forms.Textarea(attrs={'rows': 12})}


@admin_required
def privacy_admin(request):
    from employees.models import EmployeeProfile
    from portal.models import ConsentRecord, PrivacyNotice
    notice = PrivacyNotice.current()
    fmt = request.GET.get('export')
    if fmt in ('csv', 'xlsx'):
        recs = ConsentRecord.objects.select_related('user', 'user__employee_profile').order_by('-accepted_at')[:EXPORT_LIMIT]
        body = [[getattr(getattr(r.user, 'employee_profile', None), 'employee_id', '') or r.user.get_username(), r.user.get_full_name() or r.user.get_username(),
                 r.version, timezone.localtime(r.accepted_at).strftime('%Y-%m-%d %H:%M'), r.language] for r in recs]
        return table_response(fmt, 'vishakha_one_consent', ['Employee ID', 'Name', 'Notice version', 'Accepted on (IST)', 'Language'], body, 'Consent')
    form = PrivacyForm(request.POST or None, instance=notice)
    if request.method == 'POST' and form.is_valid():
        saved = form.save(commit=False)
        if form.cleaned_data.get('ask_again'):
            saved.version = notice.version + 1
        saved.updated_by = request.user
        saved.save()
        messages.success(request, 'Privacy notice saved. Everyone will be asked to accept it again.' if form.cleaned_data.get('ask_again') else 'Privacy notice saved.')
        return redirect('content_manager:privacy_admin')
    total = EmployeeProfile.objects.filter(is_active=True, user__is_active=True).count()
    accepted = ConsentRecord.objects.filter(version=notice.version, user__employee_profile__is_active=True, user__is_active=True).count()
    ctx = manager_context(request)
    ctx.update({'form': form, 'notice': notice, 'total': total, 'accepted': accepted, 'pending': max(total - accepted, 0), 'page': 'privacy_admin'})
    return render(request, 'content_manager/privacy_admin.html', ctx)


# ---------------------------------------------------------------- Hindi translation (same model as Project Shiksha)
@admin_required
def translations(request):
    """Status, the Translate button and how much content already has Hindi."""
    from . import translation
    ctx = manager_context(request)
    ctx.update({'engine': translation.auto_engine(), 'status': translation.get_status(), 'rows': translation.coverage(), 'page': 'translations'})
    return render(request, 'content_manager/translations.html', ctx)


@admin_required
@require_POST
def translation_run(request):
    """Start translating every empty Hindi field in the background."""
    from . import translation
    name = translation.auto_engine()
    if not name:
        messages.error(request, "Translation is switched off. Add AUTO_TRANSLATE=local to the .env file and restart (see the steps on this page).")
        return redirect('content_manager:translations')
    try:
        cls = translation.ENGINES[name]
        if hasattr(cls, 'check'):
            cls.check()                       # quick: is it installed? (the model itself loads in the background)
        else:
            cls()                             # cloud engines: fails fast when the key is missing
    except translation.TranslationError as exc:
        messages.error(request, str(exc))
        return redirect('content_manager:translations')
    except Exception as exc:
        messages.error(request, 'The translator could not start: %s' % str(exc)[:200])
        return redirect('content_manager:translations')
    if translation.start_background():
        messages.success(request, 'Translation started in the background. The status box below updates by itself; the percentages go up as it finishes.')
    else:
        messages.info(request, 'The translator is already working - see the status box below.')
    return redirect('content_manager:translations')


# ---------------------------------------------------------------- Who is online (Super Admin only) ----------------------
def _people_page(request):
    """Everyone with an account, newest activity first, with online / offline status. Filter: ?show=online|offline|never and ?q=."""
    from django.contrib.auth import get_user_model
    from django.core.paginator import Paginator
    from django.db.models import F
    from portal import presence
    from portal.names import display_name
    from . import roles
    User = get_user_model()
    now = timezone.now()
    since = presence.online_since()
    from django.db.models import OuterRef, Subquery
    from django.db.models.functions import Coalesce
    from portal.models import ActiveTime, PageView
    last_view = PageView.objects.filter(user=OuterRef('pk')).order_by('-at')
    base = User.objects.filter(is_active=True).annotate(pv_at=Subquery(last_view.values('at')[:1]), pv_section=Subquery(last_view.values('section')[:1]))
    online_q = Q(presence__last_seen__gte=since, presence__signed_out=False)
    seen_q = Q(presence__isnull=False) | Q(pv_at__isnull=False)      # opened the portal at some point (presence only exists since it was switched on)
    show = request.GET.get('show', 'all')
    q = (request.GET.get('q') or '').strip()[:60]
    qs = base
    if show == 'online':
        qs = qs.filter(online_q)
    elif show == 'offline':
        qs = qs.exclude(online_q).filter(seen_q)
    elif show == 'never':
        qs = qs.exclude(seen_q)
    else:
        show = 'all'
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) | Q(email__icontains=q) | Q(employee_profile__employee_id__icontains=q))
    qs = qs.select_related('presence', 'employee_profile').prefetch_related('groups') \
        .annotate(last_any=Coalesce('presence__last_seen', 'pv_at')).order_by(F('last_any').desc(nulls_last=True), 'first_name', 'username')
    page = Paginator(qs, 40).get_page(request.GET.get('page'))
    today_secs = dict(ActiveTime.objects.filter(day=timezone.localdate(), user_id__in=[u.pk for u in page]).values_list('user_id', 'seconds'))
    rows = []
    for u in page:
        p = getattr(u, 'presence', None)
        profile = getattr(u, 'employee_profile', None)
        online = presence.is_online(p)
        last_at = p.last_seen if p else u.pv_at
        where = (p.where if p else (u.pv_section or ''))
        sess = (p.last_seen - p.session_start).total_seconds() if (online and p and p.session_start) else 0
        rows.append({'name': display_name(u), 'employee_id': getattr(profile, 'employee_id', '') or u.get_username(),
                     'role': roles.role_label(u) if (u.is_superuser or u.groups.all()) else 'Employee',
                     'online': online, 'where': where, 'mobile': bool(p and p.mobile),
                     'last': presence.humanize(last_at, now), 'signed_out': bool(p and p.signed_out and not online),
                     'never': last_at is None, 'session': presence.duration_text(max(sess, 30)) if online else '',
                     'today': presence.duration_text(today_secs.get(u.pk, 0)) if today_secs.get(u.pk) else ''})
    from portal.models import UserPresence
    counts = {'online': UserPresence.objects.filter(last_seen__gte=since, signed_out=False, user__is_active=True).count(),
              'total': base.count(), 'never': base.exclude(seen_q).count(),
              'phones': UserPresence.objects.filter(last_seen__gte=since, signed_out=False, user__is_active=True, mobile=True).count()}
    counts['offline'] = counts['total'] - counts['online'] - counts['never']
    return rows, page, counts, show, q


@admin_required
def online_now(request):
    rows, page, counts, show, q = _people_page(request)
    data = manager_context(request)
    data.update(rows=rows, page_obj=page, counts=counts, show=show, q=q, page='online')
    template = 'content_manager/online_rows.html' if request.GET.get('partial') else 'content_manager/online.html'
    return render(request, template, data)


# ---------------------------------------------------------------- Team access (Super Admin only) -------------------------
def _access_of(user):
    from . import roles
    names = set(user.groups.values_list('name', flat=True))
    return {'depts': [d for d in roles.DEPARTMENTS if d in names], 'approver': roles.APPROVER_ROLE in names}


def _person_row(user):
    from portal.names import display_name
    profile = getattr(user, 'employee_profile', None)
    return {'user': user, 'name': display_name(user), 'employee_id': getattr(profile, 'employee_id', '') or user.get_username(),
            'email': user.email or getattr(profile, 'company_email', ''), 'is_super': user.is_superuser, **_access_of(user)}


@admin_required
def team_access(request):
    from django.contrib.auth import get_user_model
    from . import roles
    User = get_user_model()
    with_access = User.objects.filter(is_active=True).filter(Q(groups__name__in=roles.ROLE_GROUPS) | Q(is_superuser=True)).distinct() \
        .select_related('employee_profile').prefetch_related('groups').order_by('-is_superuser', 'first_name', 'username')
    q = (request.GET.get('q') or '').strip()[:60]
    found = []
    if q:
        found = list(User.objects.filter(is_active=True).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q) | Q(email__icontains=q)
            | Q(employee_profile__employee_id__icontains=q)).exclude(pk__in=[u.pk for u in with_access]).select_related('employee_profile').distinct()[:15])
    data = manager_context(request)
    data.update(page='team_access', people=[_person_row(u) for u in with_access], found=[_person_row(u) for u in found], q=q,
                departments=roles.DEPARTMENTS, matrix=[{'section': s, 'depts': [d in ds for d in roles.DEPARTMENTS]} for s, ds in roles.ACCESS_MATRIX])
    return render(request, 'content_manager/team_access.html', data)


@admin_required
@require_POST
def team_access_save(request):
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group
    from . import roles
    user = get_object_or_404(get_user_model(), pk=request.POST.get('user_id') or 0)
    if user.is_superuser:
        messages.error(request, 'A Super Admin already has full access, and that role cannot be changed from the portal.')
        return redirect('content_manager:team_access')
    roles.sync_groups()
    from portal.names import display_name
    name = display_name(user)
    if request.POST.get('superadmin'):
        user.is_superuser = user.is_staff = True
        user.save(update_fields=['is_superuser', 'is_staff'])
        messages.success(request, f'{name} is now a Super Admin. This cannot be undone from the portal.')
        return redirect('content_manager:team_access')
    depts = [d for d in roles.DEPARTMENTS if d in request.POST.getlist('dept')]
    wanted = depts + ([roles.APPROVER_ROLE] if request.POST.get('approver') and depts else [])
    user.groups.remove(*Group.objects.filter(name__in=roles.ROLE_GROUPS))
    user.groups.add(*Group.objects.filter(name__in=wanted))
    if request.POST.get('approver') and not depts:
        messages.warning(request, f'{name}: pick a department first. Approver only works together with a department.')
    messages.success(request, f"{name} now has: {', '.join(wanted)}." if wanted else f'{name} no longer has Content Manager access.')
    return redirect('content_manager:team_access')


# ------------------------------------------------------------------ which content notifies employees (admin only)
@admin_required
def notification_settings(request):
    from . import notification_rules
    from .models import NotificationRule
    if request.method == 'POST':
        for key, label, desc, push_default, bell_default in notification_rules.RULES:
            NotificationRule.objects.update_or_create(key=key, defaults={
                'push_enabled': request.POST.get('push_' + key) == 'on',
                'bell_enabled': request.POST.get('bell_' + key) == 'on' if bell_default is not None else False})
        notification_rules.clear_cache()
        messages.success(request, 'Notification settings saved.')
        return redirect('content_manager:notification_settings')
    cur = notification_rules.current()
    rows = [{'key': k, 'label': l, 'desc': d, 'push': cur[k]['push'], 'bell': cur[k]['bell'], 'has_bell': b is not None}
            for k, l, d, p, b in notification_rules.RULES]
    ctx = manager_context(request)
    ctx.update({'rows': rows, 'page': 'notification_settings'})
    return render(request, 'content_manager/notification_settings.html', ctx)



def can_edit_home(user):
    """Super Admin and the Administration, HR and Reception teams may choose what the home page shows."""
    if not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    from .roles import DEPARTMENTS
    return user.groups.filter(name__in=DEPARTMENTS).exists()


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def home_sections(request):
    """Choose which shelves appear on the employee home page."""
    from . import homelayout
    if not can_edit_home(request.user):
        raise PermissionDenied('This page is for the Super Admin and the Administration, HR and Reception teams.')
    if request.method == 'POST':
        shown = set(request.POST.getlist('show'))
        homelayout.save([k for k in homelayout.KEYS if k not in shown])
        messages.success(request, 'Saved. The home page now shows the sections you ticked.')
        return redirect('content_manager:home_sections')
    hid = set(homelayout.hidden())
    data = manager_context(request)
    data.update(rows=[{'key': k, 'label': l, 'shown': k not in hid} for k, l in homelayout.SECTIONS], page='home_sections')
    return render(request, 'content_manager/home_sections.html', data)


@never_cache
@login_required
@admin_required
@require_http_methods(['GET', 'POST'])
def appearance(request):
    """Super Admin: the colour theme for everyone. Anyone can still switch with the Dark mode button afterwards."""
    from django.core.cache import cache
    from .models import ThemePolicy
    row = ThemePolicy.current() or ThemePolicy()
    if request.method == 'POST':
        theme = request.POST.get('theme')
        if theme in ('light', 'dark'):
            row.default_theme = theme
            if request.POST.get('apply') == '1':
                row.pushed_theme = theme
                row.version = (row.version or 0) + 1
                messages.success(request, 'Everyone will switch to %s mode the next time they open Vishakha One. They can still change it with the Dark mode button.' % theme)
            else:
                messages.success(request, 'Saved. New visitors and people who never chose a mode will see %s mode.' % theme)
            row.save()
            cache.delete('vone_theme_policy')
        return redirect('content_manager:appearance')
    data = manager_context(request)
    data.update(policy=row, page='appearance')
    return render(request, 'content_manager/appearance.html', data)


@never_cache
@login_required
@admin_required
@require_http_methods(['GET', 'POST'])
def festivals(request):
    """Super Admin: festival animations (snow, diyas, colours, kites...), their dates, and a master switch."""
    from django.core.cache import cache
    from .models import Festival, FestivalSettings
    effects = dict(Festival.EFFECTS)
    if request.method == 'POST':
        act = request.POST.get('action')
        if act == 'master':
            row = FestivalSettings.objects.first() or FestivalSettings()
            row.enabled = request.POST.get('enabled') == '1'
            row.save()
            messages.success(request, 'Festival animations are now %s for everyone.' % ('ON' if row.enabled else 'OFF'))
        elif act == 'delete':
            Festival.objects.filter(pk=request.POST.get('id')).delete()
            messages.success(request, 'Festival removed.')
        elif act == 'save':
            try:
                start = datetime.strptime(request.POST.get('start_date', ''), '%Y-%m-%d').date()
                end = datetime.strptime(request.POST.get('end_date', ''), '%Y-%m-%d').date()
            except ValueError:
                messages.error(request, 'Please choose a start and an end date.')
                return redirect('content_manager:festivals')
            name = request.POST.get('name', '').strip()[:80]
            effect = request.POST.get('effect')
            if not name or effect not in effects:
                messages.error(request, 'Please give the festival a name and choose an animation.')
            elif end < start:
                messages.error(request, 'The end date cannot be before the start date.')
            else:
                try:
                    intensity = min(4, max(0, int(request.POST.get('intensity', 2))))
                except ValueError:
                    intensity = 2
                obj = Festival.objects.filter(pk=request.POST.get('id') or 0).first() or Festival()
                obj.name, obj.effect, obj.start_date, obj.end_date, obj.intensity = name, effect, start, end, intensity
                obj.greeting = request.POST.get('greeting', '').strip()[:120]
                try:
                    obj.count = min(60, max(0, int(request.POST.get('count') or 0)))
                except ValueError:
                    obj.count = 0
                pos = request.POST.get('position', 'auto')
                obj.position = pos if pos in dict(Festival.POSITIONS) else 'auto'
                obj.repeats_yearly = request.POST.get('repeats_yearly') == 'on'
                obj.enabled = request.POST.get('enabled') == 'on'
                obj.save()
                messages.success(request, '%s saved.' % name)
        cache.delete('vone_festivals')
        return redirect('content_manager:festivals')
    today = timezone.localdate()
    rows = list(Festival.objects.all())
    for f in rows:
        f.live = f.runs_on(today)
    data = manager_context(request)
    data.update(rows=rows, positions=Festival.POSITIONS, effects=Festival.EFFECTS, intensities=Festival.INTENSITY, master=FestivalSettings.master_on(), page='festivals')
    return render(request, 'content_manager/festivals.html', data)


@never_cache
@login_required
@admin_required
@require_http_methods(['GET', 'POST'])
def menu_order(request):
    """Super Admin: choose the order of the employee-portal menu and the Content Manager menu."""
    from . import navmenu
    if request.method == 'POST':
        menu = request.POST.get('menu')
        direction = request.POST.get('dir')
        if menu in ('employee', 'cm'):
            if direction == 'reset':
                navmenu.reset_order(menu)
                messages.success(request, 'The menu is back in its standard order.')
            elif direction in ('up', 'down'):
                navmenu.move(menu, request.POST.get('key', ''), direction)
                messages.success(request, 'Menu order saved.')
        return redirect('content_manager:menu_order')
    data = manager_context(request)
    data.update(employee_groups=[{'name': g, 'items': [{'key': i[0], 'label': i[1]} for i in items]} for g, items in navmenu.employee_grouped()],
                cm_groups=[{'name': g, 'items': [{'key': i[0], 'label': i[2]} for i in items]} for g, items in navmenu.cm_ordered().items()],
                page='menu_order')
    return render(request, 'content_manager/menu_order.html', data)
