from django.db.models import Q, Case, When, Value, IntegerField
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.urls import reverse
from urllib.parse import quote
from django.utils import timezone
from .models import CompanyApplication
from contenthub.models import Activity, Announcement, Resource, JobOpening, NewJoiner, Event, AnnouncementReceipt, CanteenDay, DailyThought, ResourceBookmark
from employees.models import EmployeeProfile
from . import events as event_helpers
from . import birthdays as birthday_helpers

NAV = [
    ('home', 'Home', '⌂'), ('apps', 'My Apps', '▦'),
    ('news', 'News & Announcements', '▤'), ('events', 'Events & Activities', '▦'), ('life', 'Life at Vishakha', '▶'),
    ('documents', 'Documents', '▣'), ('careers', 'Careers', '▥'),
    ('joiners', 'New Joiners', '♧'), ('holidays', 'Holiday Calendar', '▦'), ('benefits', 'Benefits & Offers', '♥'),
    ('help', 'Help', '?'),
]

# pages that were merged into others: old links and bookmarks keep working
MOVED = {'policies': '?category=policy', 'collateral': '?category=brochure', 'videos': '?category=videos', 'services': ''}
MOVED_TO = {'policies': 'documents', 'collateral': 'documents', 'videos': 'life', 'services': 'help'}

DOC_GROUPS = [('insider', 'Vishakha Insider', ('insider',)),
              ('policy', 'Policies', ('policy',)),
              ('brochure', 'Brochures & Brand', ('brochure', 'presentation', 'brand_material')),
              ('other', 'Forms & other documents', ('document',)),
              ('videos', 'Policy & training videos', ('video', 'training'))]
DOC_KINDS = tuple(k for _, _, ks in DOC_GROUPS for k in ks)


CSR_DEFAULT = {'title': 'Giving Back Together', 'text': 'Creating meaningful impact through care, opportunity and community action.',
               'url': 'https://vishakhafoundation.org/', 'button': 'Visit Foundation Website'}


def csr_banner():
    """The home page CSR banner. Content Manager (Documents > CSR Homepage Banner) can replace the picture, words and link."""
    from django.templatetags.static import static
    d = dict(CSR_DEFAULT, image=static('assets/csr-banner.webp'))
    r = Resource.objects.visible().filter(kind='csr_cover').first()
    if r:
        d.update(title=r.title or d['title'], text=r.summary or d['text'], url=r.external_url or d['url'])
        if r.cover_image:
            d['image'] = r.cover_image.url
    return d


def mark_acked(user, items):
    """Set item.acked on documents that need an acknowledgement: True when this person has read the current version."""
    from contenthub.models import PolicyAck
    items = list(items)
    need = [i for i in items if getattr(i, 'requires_ack', False)]
    if need and user.is_authenticated:
        done = set(PolicyAck.objects.filter(user=user, resource__in=need).values_list('resource_id', 'version'))
        for i in need:
            i.acked = (i.pk, i.version) in done
    return items


def pending_acks(user):
    from contenthub.models import PolicyAck
    if not user.is_authenticated:
        return []
    need = list(Resource.objects.visible().filter(requires_ack=True))
    return [i for i in mark_acked(user, need) if not i.acked]


@login_required
@require_POST
def acknowledge(request, pk):
    """"I have read this": remembered per person and per version of the document."""
    from contenthub.models import PolicyAck
    item = get_object_or_404(Resource.objects.visible().filter(requires_ack=True), pk=pk)
    PolicyAck.objects.get_or_create(user=request.user, resource=item, version=item.version)
    messages.success(request, f'Thank you. Your acknowledgement of "{item.title}" is recorded.')
    nxt = request.POST.get('next', '')
    return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else reverse('portal:section', args=['documents']))


def by_priority(qs):
    """Pinned first, then urgent, then important, then the rest; newest first inside each group."""
    return qs.annotate(_prio=Case(When(priority='urgent', then=Value(0)), When(priority='important', then=Value(1)),
                                  default=Value(2), output_field=IntegerField())).order_by('-is_pinned', '_prio', '-published_at', '-pk')


def context():
    return {
        'nav': [{'slug': s, 'label': label, 'icon': icon} for s, label, icon in NAV],
        'apps': CompanyApplication.objects.filter(is_active=True),
    }


def _engage_open(user):
    if not user.is_authenticated:
        return []
    from .engage_views import open_for
    return open_for(user, limit=3)


def _thought_for_today():
    today = timezone.localdate()
    item = DailyThought.objects.visible().filter(show_on__lte=today).order_by('-show_on', '-published_at').first()
    if item and (today - item.show_on).days > 7:        # a stale thought is worse than none
        return None
    return item


def _recent_awards(user):
    """The latest recognition cards for the home page (never breaks the home page)."""
    try:
        from . import recognition
        return recognition.decorate(recognition.published()[:8], user)
    except Exception:
        return []


def home(request):
    from datetime import timedelta
    data = context()
    now = timezone.localdate()
    monday = now - timedelta(days=now.weekday())
    week_dates = [monday + timedelta(days=i) for i in range(6)]
    menus = {item.date: item for item in CanteenDay.objects.filter(date__in=week_dates)}
    data['homepage_canteen_days'] = [
        {'date': day, 'menu': menus.get(day), 'is_today': day == now}
        for day in week_dates
    ]
    from contenthub import homelayout
    data['home_hidden'] = homelayout.hidden()
    data['homepage_policy_videos'] = list(Resource.objects.visible().filter(kind__in=Resource.DOC_VIDEO_KINDS)[:12])
    notices = list(Announcement.objects.visible().filter(category__in=Announcement.NOTICE_CATEGORIES).order_by('-published_at', '-pk')[:30])
    if request.user.is_authenticated:
        read = dict(AnnouncementReceipt.objects.filter(
            recipient=request.user, announcement__in=notices
        ).values_list('announcement_id', 'seen_revision'))
        notices = [notice for notice in notices if read.get(notice.pk) != notice.updated_at]
    else:
        # Public homepage: anonymous visitors can dismiss notices for their session.
        dismissed = set(request.session.get('vone_dismissed_notices', []))
        notices = [notice for notice in notices if f'{notice.pk}:{notice.updated_at.isoformat()}' not in dismissed]
    data.update(
        section='home', heading='Home', pending_acks=pending_acks(request.user), csr=csr_banner(),
        announcements=by_priority(Announcement.objects.visible().exclude(category='gallery'))[:12],
        thought=_thought_for_today(),
        engage_open=_engage_open(request.user),
        bday=birthday_helpers.window(request.user, days=7),
        recognitions=Announcement.objects.visible().filter(category='recognition')[:6],
        awards_recent=_recent_awards(request.user),
        portal_notices=notices, ticker_seconds=max(18, 14 * len(notices[:8])), has_urgent=any(n.priority == 'urgent' for n in notices),
        featured_policies=Resource.objects.visible().filter(kind='policy').order_by('title')[:40],
        gallery_photos=list(Announcement.objects.visible().filter(category='gallery').exclude(image='').order_by('-published_at')[:60]),
        homepage_brochures=Resource.objects.visible().filter(kind='brochure')[:6],
        homepage_insiders=Resource.objects.visible().filter(kind='insider')[:20],
        homepage_bank_benefits=Resource.objects.visible().filter(kind='bank_benefit')[:20],
        homepage_canteen=Resource.objects.visible().filter(kind='canteen_menu').first(),
        homepage_videos=Resource.objects.visible().filter(kind__in=Resource.LIFE_VIDEO_KINDS)[:12],
        csr_cover=Resource.objects.visible().filter(kind='csr_cover').exclude(cover_image='').first(),
        new_joiners=NewJoiner.objects.visible()[:12],
        upcoming_events=event_helpers.upcoming(days=45, limit=3, user=request.user),
        today_menu=menus.get(now),
        upcoming_count=len(event_helpers.upcoming(days=30)),
        joiners_count=NewJoiner.objects.visible().count(),
        jobs=JobOpening.objects.visible().filter(Q(deadline__isnull=True) | Q(deadline__gte=timezone.localdate()))[:3],
    )
    return render(request, 'portal/home.html', data)


def section(request, slug):
    if slug == 'home':
        return home(request)
    if slug in MOVED_TO:
        return redirect(reverse('portal:section', args=[MOVED_TO[slug]]) + MOVED[slug])
    labels = {s: label for s, label, _ in NAV}
    if slug not in labels:
        raise Http404('Unknown page')
    data = context()
    data.update(section=slug, heading=labels[slug], subtitle='Your Vishakha One workspace')
    q = request.GET.get('q', '').strip()[:120]
    category = request.GET.get('category', 'all').strip()[:40]
    data['selected_category'] = category
    data['query'] = q
    if slug == 'apps':
        data['app_categories'] = sorted({a.category for a in data['apps'] if a.category}, key=str.lower)
        if category and category != 'all':
            data['apps'] = data['apps'].filter(category__iexact=category)
        if q:
            data['apps'] = data['apps'].filter(Q(name__icontains=q) | Q(category__icontains=q))
    elif slug == 'news':
        data['items'] = by_priority(Announcement.objects.visible().exclude(category__in=('gallery', 'recognition')))
        data['events'] = event_helpers.upcoming(days=45, limit=6, user=request.user)
        if category in ('news', 'announcement', 'leadership', 'circular'):
            data['items'] = data['items'].filter(category=category)
        if q:
            data['items'] = data['items'].filter(Q(title__icontains=q) | Q(summary__icontains=q))
    elif slug == 'documents':
        items = Resource.objects.visible().filter(kind__in=DOC_KINDS).prefetch_related('versions')
        if q:
            items = items.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(department__icontains=q) | Q(search_text__icontains=q))
        chosen = next((ks for key, _, ks in DOC_GROUPS if key == category), None)
        if chosen:
            items = items.filter(kind__in=chosen)
        else:
            data['selected_category'] = 'all'
        sections = []
        if not chosen:          # "All" is a set of small, labelled shelves: one kind per shelf
            for key, label, ks in DOC_GROUPS:
                shelf = items.filter(kind__in=ks)
                total = shelf.count()
                if total:
                    sections.append({'key': key, 'label': label, 'total': total, 'items': mark_acked(request.user, shelf[:6]), 'is_video': key == 'videos'})
        else:
            items = mark_acked(request.user, items)
        data.update(items=items, doc_groups=[(k, l) for k, l, _ in DOC_GROUPS], doc_sections=sections)
    elif slug == 'life':
        which = category if category in ('photos', 'videos') else 'all'
        photos = Announcement.objects.visible().filter(category='gallery').exclude(image='').order_by('-published_at')
        videos = Resource.objects.visible().filter(kind__in=Resource.LIFE_VIDEO_KINDS)
        album = request.GET.get('album', '').strip()
        album = album if album in dict(Announcement.ALBUM_CHOICES) else ''
        if album:
            photos = photos.filter(album=album)
        if q:
            photos = photos.filter(Q(title__icontains=q) | Q(summary__icontains=q))
            videos = videos.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(department__icontains=q))
        data.update(life_album=album, albums=Announcement.ALBUM_CHOICES, life_tab=which, photo_total=photos.count(), video_total=videos.count(),
                    life_photos=list(photos[:200]) if which in ('all', 'photos') else [],
                    life_videos=list(videos[:60]) if which in ('all', 'videos') else [])
    elif slug == 'holidays':
        cals = list(Resource.objects.visible().filter(kind='holiday_calendar').order_by('display_order', '-published_at'))
        try:
            pick = int(request.GET.get('id', ''))
        except ValueError:
            pick = 0
        data.update(calendars=cals, calendar=next((c for c in cals if c.pk == pick), cals[0] if cals else None))
    elif slug == 'events':
        data['event_items'] = event_helpers.upcoming(days=75, user=request.user)
    elif slug == 'benefits':
        base = Resource.objects.visible()
        if q:
            base = base.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(department__icontains=q))
        data.update(benefit_items=base.filter(kind='benefit'), bank_items=base.filter(kind='bank_benefit'))
    elif slug == 'careers':
        open_jobs = JobOpening.objects.visible().filter(Q(deadline__isnull=True) | Q(deadline__gte=timezone.localdate()))
        data['items'] = open_jobs
        department = request.GET.get('department', '').strip()[:120]
        location = request.GET.get('location', '').strip()[:120]
        data.update(job_departments=list(open_jobs.exclude(department='').order_by('department').values_list('department', flat=True).distinct()),
                    job_locations=list(open_jobs.exclude(location='').order_by('location').values_list('location', flat=True).distinct()),
                    selected_department=department, selected_location=location)
        if department:
            data['items'] = data['items'].filter(department=department)
        if location:
            data['items'] = data['items'].filter(location=location)
        if q:
            data['items'] = data['items'].filter(Q(title__icontains=q) | Q(department__icontains=q) | Q(location__icontains=q))
    elif slug == 'joiners':
        all_joiners = NewJoiner.objects.visible()
        department = request.GET.get('department', '').strip()[:120]
        location = request.GET.get('location', '').strip()[:120]
        departments = list(all_joiners.exclude(department='').order_by('department').values_list('department', flat=True).distinct())
        locations = list(all_joiners.exclude(location='').order_by('location').values_list('location', flat=True).distinct())
        if department and department in departments:
            all_joiners = all_joiners.filter(department=department)
        else:
            department = ''
        if location and location in locations:
            all_joiners = all_joiners.filter(location=location)
        else:
            location = ''
        if q:
            all_joiners = all_joiners.filter(
                Q(employee_name__icontains=q) | Q(department__icontains=q)
                | Q(designation__icontains=q) | Q(location__icontains=q)
            )
        data.update(items=all_joiners.order_by('-joining_date', 'employee_name')[:150],
                    departments=departments, locations=locations,
                    selected_department=department, selected_location=location)
        return render(request, 'portal/joiners_directory.html', data)
    return render(request, 'portal/section.html', data)


def profile(request):
    """My profile: shows account details and lets the employee change name, photo and password."""
    from django.contrib import messages
    from django.contrib.auth import update_session_auth_hash
    from django.contrib.auth.forms import PasswordChangeForm
    from django.shortcuts import redirect
    from .profile_forms import NameForm, PhotoForm
    from .names import display_name

    user = request.user
    if not user.is_authenticated:
        return redirect('accounts:login')
    employee_profile = EmployeeProfile.objects.filter(user=user).first()
    name_form = NameForm(initial={'first_name': user.first_name, 'last_name': user.last_name})
    photo_form = PhotoForm()
    password_form = PasswordChangeForm(user)
    open_panel = ''
    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'name':
            name_form = NameForm(request.POST)
            if name_form.is_valid():
                user.first_name = name_form.cleaned_data['first_name']
                user.last_name = name_form.cleaned_data['last_name']
                user.save(update_fields=['first_name', 'last_name'])
                messages.success(request, 'Your name has been updated.')
                return redirect('portal:profile')
            open_panel = 'name'
        elif action == 'photo' and employee_profile:
            photo_form = PhotoForm(request.POST, request.FILES)
            if photo_form.is_valid():
                if employee_profile.photo:
                    employee_profile.photo.delete(save=False)
                employee_profile.photo.save('photo.jpg', photo_form.processed(), save=True)
                messages.success(request, 'Your photo has been updated.')
                return redirect('portal:profile')
            open_panel = 'photo'
            for err in photo_form.errors.get('photo', []):
                messages.error(request, err)          # shown even when the browser script is off
        elif action == 'remove_photo' and employee_profile:
            if employee_profile.photo:
                employee_profile.photo.delete(save=False)
                employee_profile.photo = None
                employee_profile.save(update_fields=['photo'])
            messages.success(request, 'Your photo has been removed.')
            return redirect('portal:profile')
        elif action == 'password':
            password_form = PasswordChangeForm(user, request.POST)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                messages.success(request, 'Your password has been changed.')
                return redirect('portal:profile')
            open_panel = 'password'
    data = context()
    data.update(section='profile', heading='My Profile', subtitle='Your employee workspace',
                profile_signed_in=True, profile_name=display_name(user),
                profile_email=getattr(user, 'email', '') or '',
                profile_username=user.get_username(),
                profile_employee_id=employee_profile.employee_id if employee_profile else '',
                profile_joined=getattr(user, 'date_joined', None),
                profile_photo=(employee_profile.photo.url if employee_profile and employee_profile.photo else ''),
                can_set_photo=bool(employee_profile),
                name_form=name_form, photo_form=photo_form, password_form=password_form,
                open_panel=open_panel)
    return render(request, 'portal/profile.html', data)


def _kind_page(kind, fallback):
    """The employee page where a document of this kind is listed (used when it has no file or link of its own)."""
    if kind in ('benefit', 'benefit_guide', 'bank_benefit'):
        return '/benefits/'
    if kind in Resource.COLLATERAL_KINDS:
        return '/documents/?category=brochure'
    return fallback


def search(request):
    """Employee-visible unified search; no drafts or unpublished content. Tolerates typos."""
    from . import fuzzy
    query = request.GET.get('q', '').strip()[:120]
    scope = request.GET.get('type', 'all')
    allowed = {'all', 'apps', 'policies', 'documents', 'videos', 'news', 'events', 'jobs', 'engage', 'joiners'}
    if scope not in allowed:
        scope = 'all'
    data = context()
    data.update(section='search', heading='Search Vishakha One', query=query,
                selected_type=scope, search_groups=[], did_you_mean='',
                search_scopes=[('all', 'Everything'), ('apps', 'Applications'), ('policies', 'Policies'), ('documents', 'Documents'), ('videos', 'Videos'), ('news', 'News'), ('events', 'Events'), ('jobs', 'Jobs'), ('engage', 'Polls & quizzes'), ('joiners', 'People')])
    if len(query) < 2:
        return render(request, 'portal/search.html', data)
    CAP = 2000  # candidates per content type; the portal's content is far smaller than this
    suggestions = []
    groups = []
    if scope in ('all', 'apps'):
        apps, sug = fuzzy.rank(query, CompanyApplication.objects.filter(is_active=True)[:CAP],
                               [('name', 1.0), ('description', 0.5), ('category', 0.5)])
        suggestions.append(sug)
        groups.append(('Applications', 'apps', [(o.name, o.description, o.url or '/apps/') for o in apps]))
    if scope in ('all', 'policies', 'documents', 'videos'):
        pool = list(Resource.objects.visible()[:CAP])
        for label, kind in [('Policies', 'policies'), ('Documents & Resources', 'documents'), ('Videos', 'videos')]:
            if scope != 'all' and scope != kind:
                continue
            if kind == 'policies':
                subset = [o for o in pool if o.kind == 'policy']
            elif kind == 'videos':
                subset = [o for o in pool if o.kind in Resource.VIDEO_KINDS]
            else:
                subset = [o for o in pool if o.kind != 'policy' and o.kind not in Resource.VIDEO_KINDS]
            found, sug = fuzzy.rank(query, subset, [('title', 1.0), ('summary', 0.5), ('department', 0.5)])
            suggestions.append(sug)
            inside = [o for o in subset if o not in found and query.lower() in (o.search_text or '').lower()][:8]   # words found inside the file itself
            for o in inside:
                at = o.search_text.lower().index(query.lower())
                o.summary = '…' + o.search_text[max(0, at - 60):at + 120].strip() + '…'
            found = list(found) + inside
            fallback = {'policies': '/documents/?category=policy', 'documents': '/documents/', 'videos': '/life/?category=videos'}[kind]
            groups.append((label, kind, [(o.title, o.summary, _hit_url(o, query, _kind_page(o.kind, fallback))) for o in found]))
    if scope in ('all', 'news'):
        news, sug = fuzzy.rank(query, Announcement.objects.visible()[:CAP], [('title', 1.0), ('summary', 0.5)])
        suggestions.append(sug)
        groups.append(('News & Announcements', 'news', [(o.title, o.summary, reverse('portal:news_detail', args=[o.pk])) for o in news]))
    if scope in ('all', 'joiners'):
        people, sug = fuzzy.rank(query, NewJoiner.objects.visible()[:CAP],
                                 [('employee_name', 1.0), ('department', 0.5), ('designation', 0.5)])
        suggestions.append(sug)
        groups.append(('New Joiners', 'joiners', [(o.employee_name, (o.designation or '') + ' \u00b7 ' + (o.department or ''), '/joiners/?q=' + quote(o.employee_name)) for o in people]))
    if scope in ('all', 'events'):
        evs, sug = fuzzy.rank(query, Event.objects.visible()[:CAP], [('title', 1.0), ('summary', 0.5), ('location', 0.4)])
        suggestions.append(sug)
        groups.append(('Events & Activities', 'events', [(o.title, timezone.localtime(o.starts_at).strftime('%d %b %Y, %I:%M %p') + (' \u00b7 ' + o.location if o.location else ''), f'/events/#event-{o.pk}') for o in evs]))
    if scope in ('all', 'jobs'):
        today = timezone.localdate()
        jobs, sug = fuzzy.rank(query, JobOpening.objects.visible().filter(Q(deadline__isnull=True) | Q(deadline__gte=today))[:CAP],
                               [('title', 1.0), ('department', 0.6), ('location', 0.5), ('summary', 0.4)])
        suggestions.append(sug)
        groups.append(('Careers', 'jobs', [(o.title, ' \u00b7 '.join(x for x in (o.department, o.location) if x), '/careers/?q=' + quote(o.title)) for o in jobs]))
    if scope in ('all', 'engage'):
        acts, sug = fuzzy.rank(query, Activity.objects.visible()[:CAP], [('title', 1.0), ('summary', 0.5)])
        suggestions.append(sug)
        groups.append(('Polls, Quizzes & Surveys', 'engage', [(o.title, o.get_kind_display(), reverse('portal:engage_detail', args=[o.pk])) for o in acts]))
    data['search_scopes'] = [('all', 'Everything'), ('apps', 'Applications'), ('policies', 'Policies'), ('documents', 'Documents'), ('videos', 'Videos'), ('news', 'News'), ('events', 'Events'), ('jobs', 'Jobs'), ('engage', 'Polls & quizzes'), ('joiners', 'People')]
    data['search_groups'] = groups
    data['result_count'] = sum(len(items) for _, _, items in groups)
    data['did_you_mean'] = next((s for s in suggestions if s), '')
    return render(request, 'portal/search.html', data)


def search_suggest(request):
    """Live suggestions for the header search: a few best matches per kind, typo tolerant."""
    from django.http import JsonResponse
    from . import fuzzy
    from .templatetags.vone_ui import _ICONS
    query = request.GET.get('q', '').strip()[:120]
    if len(query) < 2:
        return JsonResponse({'groups': []})
    pages = [
        ('Home', '/', 'home', 'Your dashboard'), ('My Apps', '/apps/', 'grid', 'Application directory'),
        ('News & Announcements', '/news/', 'news', 'Company news, announcements, circulars and leadership messages'),
        ('Policies', '/policies/', 'file', 'Company policies'), ('Documents', '/documents/', 'folder', 'Documents, brochures and videos'),
        ('Careers', '/careers/', 'briefcase', 'Internal job openings'), ('New Joiners', '/joiners/', 'users', 'Meet new colleagues'),
        ('Canteen Menu', '/canteen-menu/', 'utensils', 'Weekly lunch and snacks'), ('Employee Services', '/services/', 'sliders', 'Employee services'),
        ('Help', '/help/', 'lifebuoy', 'Help and support'), ('My profile', '/profile/', 'user', 'Your account details'),
        ('Notifications', '/notifications/', 'bell', 'Company notifications'),
    ]
    rows = [{'title': t, 'url': u, 'icon': i, 'sub': d} for t, u, i, d in pages]
    groups = []

    def add(title, items):
        if items:
            groups.append({'title': title, 'items': items})

    found, _ = fuzzy.rank(query, rows, [('title', 1.0), ('sub', 0.4)], limit=3)
    add('Pages', [{'title': r['title'], 'sub': r['sub'], 'url': r['url'], 'icon': _ICONS[r['icon']]} for r in found])
    apps, _ = fuzzy.rank(query, CompanyApplication.objects.filter(is_active=True)[:500],
                         [('name', 1.0), ('description', 0.5), ('category', 0.5)], limit=4)
    add('Applications', [{'title': a.name, 'sub': a.category or a.description, 'url': a.url or '/apps/', 'icon': _ICONS['grid']} for a in apps])
    pool = list(Resource.objects.visible()[:1000])
    docs, _ = fuzzy.rank(query, pool, [('title', 1.0), ('summary', 0.5), ('department', 0.5)], limit=3)
    docs = list(docs) + [o for o in pool if o not in docs and query.lower() in (o.search_text or '').lower()][:3]     # words inside the file
    add('Policies & documents', [{'title': d.title, 'sub': d.get_kind_display() + (' - found inside' if query.lower() in (d.search_text or '').lower() else ''),
                                  'url': _hit_url(d, query, _kind_page(d.kind, '/policies/' if d.kind == 'policy' else '/documents/')),
                                  'icon': _ICONS['file']} for d in docs])
    news, _ = fuzzy.rank(query, Announcement.objects.visible()[:1000], [('title', 1.0), ('summary', 0.5)], limit=3)
    add('News', [{'title': n.title, 'sub': n.get_category_display(), 'url': reverse('portal:news_detail', args=[n.pk]), 'icon': _ICONS['news']} for n in news])
    people, _ = fuzzy.rank(query, NewJoiner.objects.visible()[:1000], [('employee_name', 1.0), ('department', 0.5), ('designation', 0.5)], limit=3)
    add('People', [{'title': p.employee_name, 'sub': ' · '.join(x for x in (p.designation, p.department) if x), 'url': '/joiners/?q=' + quote(p.employee_name), 'icon': _ICONS['users']} for p in people])
    return JsonResponse({'groups': groups})


def notifications(request):
    """Employee-facing published announcements with optional unread filter."""
    data = context()
    notices = list(Announcement.objects.visible().filter(category__in=_bell_cats())
                   .order_by('-published_at', '-pk')[:100])
    if request.user.is_authenticated:
        seen = dict(AnnouncementReceipt.objects.filter(
            recipient=request.user, announcement__in=notices
        ).values_list('announcement_id', 'seen_revision'))
    else:
        dismissed = set(request.session.get('vone_dismissed_notices', []))
        seen = {n.pk: n.updated_at for n in notices
                if f'{n.pk}:{n.updated_at.isoformat()}' in dismissed}
    for item in notices:
        item.employee_read = seen.get(item.pk) == item.updated_at
    unread_count = sum(not item.employee_read for item in notices)
    selected_filter = request.GET.get('filter', 'all')
    if selected_filter not in ('all', 'unread'):
        selected_filter = 'all'
    data.update(section='notifications', heading='Company Notifications',
                portal_notices=[n for n in notices if not n.employee_read]
                if selected_filter == 'unread' else notices,
                selected_notification_filter=selected_filter,
                notification_unread_count=unread_count,
                notification_total_count=len(notices))
    return render(request, 'portal/notifications.html', data)


from django.views.decorators.http import require_GET, require_POST
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from contenthub.models import AnnouncementReceipt


def _bell_cats():
    from contenthub import notification_rules
    return notification_rules.bell_categories()


@require_GET
def announcement_notification_feed(request):
    """Unread published announcements, scoped to the logged-in employee."""
    notices = list(Announcement.objects.visible().filter(category__in=_bell_cats()).order_by('-published_at')[:30])
    if request.user.is_authenticated:
        read = dict(AnnouncementReceipt.objects.filter(
            recipient=request.user, announcement__in=notices
        ).values_list('announcement_id', 'seen_revision'))
    else:
        dismissed = set(request.session.get('vone_dismissed_notices', []))
        read = {n.pk: n.updated_at for n in notices
                if f'{n.pk}:{n.updated_at.isoformat()}' in dismissed}
    unread = [n for n in notices if read.get(n.pk) != n.updated_at]
    work = []
    total_work = 0
    if request.user.is_authenticated:
        from contenthub.models import ContentNotification
        labels = {'pending': 'Needs your review', 'resubmitted': 'Needs your review', 'approved': 'Approved', 'changes': 'Changes requested'}
        mine = ContentNotification.objects.filter(recipient=request.user, is_read=False).select_related('actor')
        total_work = mine.count()
        for w in mine[:8]:
            who = (w.actor.get_full_name() or w.actor.get_username()) if w.actor else ''
            work.append({'id': w.pk, 'url': reverse('content_manager:notification_go', args=[w.pk]), 'kind': labels.get(w.kind, 'Content update'), 'title': w.title,
                         'summary': w.message, 'event_at': '', 'location': who, 'published_at': timezone.localtime(w.created_at).strftime('%d %b %Y, %I:%M %p'),
                         'dismiss_url': reverse('content_manager:notification_dismiss', args=[w.pk]), 'work': True})
    return JsonResponse({'work_count': total_work, 'unread_count': len(unread) + total_work, 'items': work + [{'id':n.pk, 'url':reverse('portal:news_detail', args=[n.pk]), 'kind':n.get_category_display(), 'title':n.title, 'summary':n.summary or '', 'event_at':timezone.localtime(n.event_at).strftime('%d %b %Y, %I:%M %p') if n.event_at else '', 'location':n.event_location or '', 'published_at':timezone.localtime(n.published_at).strftime('%d %b %Y') if n.published_at else ''} for n in unread[:8]][:max(0, 12 - len(work))]})

@require_POST
def mark_announcement_read(request, pk):
    notice = get_object_or_404(Announcement.objects.visible().filter(category__in=Announcement.PUSH_CATEGORIES), pk=pk)
    if request.user.is_authenticated:
        AnnouncementReceipt.objects.update_or_create(
            recipient=request.user, announcement=notice,
            defaults={'seen_revision': notice.updated_at})
    else:
        # Anonymous homepage visitors have no employee identity: session only.
        key = f'{notice.pk}:{notice.updated_at.isoformat()}'
        dismissed = list(request.session.get('vone_dismissed_notices', []))
        if key not in dismissed:
            dismissed.append(key)
        request.session['vone_dismissed_notices'] = dismissed[-100:]
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'id': notice.pk})
    return redirect('portal:home' if request.POST.get('next') == 'home' else 'portal:notifications')


@login_required
@require_POST
def mark_all_announcements_read(request):
    """Mark the latest 100 visible announcements as read for this employee."""
    notices = list(Announcement.objects.visible().filter(category__in=_bell_cats())
                   .order_by('-published_at', '-pk')[:100])
    from django.db import transaction
    with transaction.atomic():
        for notice in notices:
            AnnouncementReceipt.objects.update_or_create(
                recipient=request.user, announcement=notice,
                defaults={'seen_revision': notice.updated_at})
    return redirect('portal:notifications')


def bookmarks(request):
    """My bookmarks: the documents, videos and brochures this employee saved."""
    ids = list(ResourceBookmark.objects.filter(user=request.user).values_list('resource_id', flat=True))
    items = list(Resource.objects.visible().filter(pk__in=ids))
    order = {pk: i for i, pk in enumerate(ids)}
    items.sort(key=lambda r: order.get(r.pk, 0))
    data = context()
    data.update(section='bookmarks', heading='My Bookmarks', items=items)
    return render(request, 'portal/bookmarks.html', data)


@require_POST
def bookmark_toggle(request, pk):
    resource = get_object_or_404(Resource.objects.visible(), pk=pk)
    obj, created = ResourceBookmark.objects.get_or_create(user=request.user, resource=resource)
    if not created:
        obj.delete()
    return JsonResponse({'ok': True, 'bookmarked': created})


def news_detail(request, pk):
    """Full page for one news item, announcement, leadership message or circular."""
    item = get_object_or_404(Announcement.objects.visible(), pk=pk)
    if request.user.is_authenticated and item.category in Announcement.PUSH_CATEGORIES:
        AnnouncementReceipt.objects.update_or_create(recipient=request.user, announcement=item, defaults={'seen_revision': item.updated_at})
    data = context()
    data.update(section='news', heading=item.title, item=item)
    return render(request, 'portal/news_detail.html', data)


@require_POST
def event_rsvp(request, pk):
    """Register for, decline or change the answer for one occurrence of an event."""
    from datetime import date as _date, timedelta as _td
    from django.contrib import messages
    from django.shortcuts import redirect
    from contenthub.models import EventRSVP
    event = get_object_or_404(Event.objects.visible(), pk=pk)
    if not event.requires_rsvp:
        messages.error(request, 'This event does not need a reply.')
        return redirect('/events/')
    try:
        day = _date.fromisoformat(request.POST.get('occurrence', ''))
    except ValueError:
        return HttpResponseBadRequest('Bad date')
    status = request.POST.get('status', '')
    now = timezone.now()
    if day not in {s.date() for s in event.occurrences(start=now, end=now + _td(days=120), limit=60)}:
        messages.error(request, 'That date is not available any more.')
    elif status == 'clear':
        EventRSVP.objects.filter(user=request.user, event=event, occurrence=day).delete()
        messages.success(request, 'Your answer was removed.')
    elif status in ('going', 'declined'):
        EventRSVP.objects.update_or_create(user=request.user, event=event, occurrence=day, defaults={'status': status})
        messages.success(request, ("You are registered for " if status == 'going' else "You will not attend ") + event.title + '.')
    else:
        return HttpResponseBadRequest('Bad status')
    nxt = request.POST.get('next', '')
    return redirect(nxt if nxt in ('/', '/events/', '/news/') else '/events/')


def birthdays_page(request):
    """Birthdays today, this week, this month and next month."""
    data = context()
    data.update(section='birthdays', heading='Birthdays', groups=birthday_helpers.month_groups(request.user))
    return render(request, 'portal/birthdays.html', data)


@require_POST
def birthday_like(request, pk):
    """Like (or un-like) a colleague's birthday. Open only on the birthday itself."""
    from contenthub.models import Birthday, BirthdayLike
    person = get_object_or_404(Birthday, pk=pk, is_active=True)
    today = timezone.localdate()
    if person.next_date(today) != today:
        return JsonResponse({'ok': False, 'error': 'Likes open on the birthday.'}, status=400)
    mine = (getattr(getattr(request.user, 'employee_profile', None), 'employee_id', '') or '').upper()
    if mine and person.employee_id and person.employee_id.upper() == mine:
        return JsonResponse({'ok': False, 'error': 'You cannot like your own birthday.'}, status=400)
    obj, created = BirthdayLike.objects.get_or_create(user=request.user, birthday=person, year=today.year)
    if not created:
        obj.delete()
    return JsonResponse({'ok': True, 'liked': created, 'count': BirthdayLike.objects.filter(birthday=person, year=today.year).count()})


SECTION_FOR_KIND = {'policy': 'Policies', 'document': 'Documents', 'brochure': 'Brochures & Brand', 'presentation': 'Brochures & Brand', 'brand': 'Brochures & Brand',
                    'bank_benefit': 'Benefits & Offers', 'benefit': 'Benefits & Offers', 'guidance': 'Benefits & Offers'}


def _log_open(request, item):
    """Count one open of a document, video or brochure. Never breaks the open itself."""
    try:
        from .models import PageView
        profile = getattr(request.user, 'employee_profile', None)
        eid = getattr(profile, 'employee_id', '') or request.user.get_username()
        section = 'Video Library' if item.is_video else SECTION_FOR_KIND.get(item.kind, 'Documents')
        PageView.objects.create(user=request.user, employee_id=str(eid)[:32], path=f'/open/{item.pk}/'[:200], section=section, ref=f'resource:{item.pk}',
                                mobile='mobi' in request.META.get('HTTP_USER_AGENT', '').lower())
    except Exception:
        pass


@login_required
def pdf_view(request, pk):
    """Open a PDF in our own viewer, jumped to the first place a searched word appears and with every match highlighted."""
    item = get_object_or_404(Resource.objects.visible(), pk=pk)
    if item.preview_kind != 'pdf':
        raise Http404()
    _log_open(request, item)
    return render(request, 'portal/pdf_viewer.html', {'item': item, 'q': request.GET.get('q', '').strip()[:120]})


def _hit_url(o, query, fallback):
    if getattr(o, 'preview_kind', '') == 'pdf':
        return reverse('portal:pdf_view', args=[o.pk]) + '?q=' + quote(query)
    return o.access_url or fallback


def open_resource(request, pk):
    """GET: count the open and send the person to the document or link. POST: count a video played in the page."""
    from contenthub.models import Resource
    item = get_object_or_404(Resource.objects.visible(), pk=pk)
    _log_open(request, item)
    if request.method == 'POST':
        return HttpResponse(status=204)
    target = item.file.url if (item.file and request.GET.get('dl')) else item.access_url
    if not target:
        raise Http404()
    return redirect(target)
