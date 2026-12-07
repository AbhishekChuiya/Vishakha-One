"""Administrator-only Content Manager pages: usage reports, sign-in security and "send a notification"."""
import csv
import io
from datetime import datetime, timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Q
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from portal import lockout
from portal.models import LoginAttempt, PageView, SecuritySettings
from .exports import table_response
from .manager_views import manager_context
from .models import Announcement
from .roles import ADMIN_ROLE

EXPORT_LIMIT = 50000


def is_admin(user):
    return bool(user.is_authenticated and user.is_active and (user.is_superuser or user.groups.filter(name=ADMIN_ROLE).exists()))


def admin_required(view):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied('This page is for administrators.')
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
    names = {}
    from employees.models import EmployeeProfile
    for p in EmployeeProfile.objects.filter(employee_id__in=[u['employee_id'] for u in top_users]).select_related('user'):
        names[p.employee_id] = p.user.get_full_name() or p.user.get_username()
    for u in top_users:
        u['name'] = names.get(u['employee_id'], '')
    peak = max([d['views'] for d in daily], default=0)
    for d in daily:
        d['pct'] = round(d['views'] * 100 / peak) if peak else 0
    return {'start': start, 'end': end, 'mode': mode, 'qs': qs, 'total': total, 'users': users, 'mobile': mobile,
            'mobile_pct': round(mobile * 100 / total) if total else 0, 'by_section': by_section, 'daily': daily,
            'top_refs': top_refs, 'top_users': top_users}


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
    return {p.employee_id: (p.user.get_full_name() or p.user.get_username()) for p in EmployeeProfile.objects.filter(employee_id__in=set(ids)).select_related('user')}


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
    ctx.update({'form': form, 'locked': lockout.locked_accounts(),
                'recent': LoginAttempt.objects.filter(success=False)[:25]})
    return render(request, 'content_manager/security.html', ctx)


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
        widgets = {'description': forms.Textarea(attrs={'rows': 5, 'maxlength': 1200})}

    def clean_image(self):
        img = self.cleaned_data.get('image')
        if img and hasattr(img, 'size') and img.size > MAX_AWARD_IMAGE:
            raise forms.ValidationError('This image is larger than 5 MB. Please choose a smaller one.')
        return img


@admin_required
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
    ctx.update({'rows': qs[:200], 'query': q, 'total': Award.objects.count(), 'hidden_count': Award.objects.filter(is_published=False).count(), 'page': 'recognition_admin'})
    return render(request, 'content_manager/recognition_admin.html', ctx)


@admin_required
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


@admin_required
@require_POST
def recognition_toggle(request, pk):
    from portal.models import Award
    a = Award.objects.filter(pk=pk).first()
    if a:
        a.is_published = not a.is_published
        a.save(update_fields=['is_published', 'updated_at'])
        messages.success(request, 'Visible to employees again.' if a.is_published else 'Hidden from employees.')
    return redirect('content_manager:recognition_admin')


@admin_required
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
