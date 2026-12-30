"""The left-hand menus (employee portal and Content Manager) as data, so an administrator can choose their order."""
from django.core.cache import cache
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

CACHE_KEY = 'vone-menu-order-%s'

# key, label, icon, url name, url args, sections that highlight it
EMPLOYEE = [
    ('home', _('Home'), 'home', 'portal:home', [], {'home'}),
    ('apps', _('My Apps'), 'grid', 'portal:section', ['apps'], {'apps'}),
    ('news', _('News & Announcements'), 'news', 'portal:section', ['news'], {'news'}),
    ('events', _('Events & Activities'), 'calendar', 'portal:section', ['events'], {'events', 'engage'}),
    ('life', _('Life at Vishakha'), 'image', 'portal:section', ['life'], {'life'}),
    ('documents', _('Documents'), 'folder', 'portal:section', ['documents'], {'documents'}),
    ('bookmarks', _('My Bookmarks'), 'bookmark', 'portal:bookmarks', [], {'bookmarks'}),
    ('careers', _('Careers'), 'briefcase', 'portal:section', ['careers'], {'careers'}),
    ('recognition', _('Rewards & Recognition'), 'award', 'portal:recognition', [], {'recognition'}),
    ('joiners', _('New Joiners'), 'users', 'portal:section', ['joiners'], {'joiners'}),
    ('holidays', _('Holiday Calendar'), 'calendar', 'portal:section', ['holidays'], {'holidays'}),
    ('canteen', _('Canteen Menu'), 'utensils', 'portal:canteen_menu', [], {'canteen'}),
    ('benefits', _('Benefits & Offers'), 'card', 'portal:section', ['benefits'], {'benefits'}),
    ('help', _('Help'), 'lifebuoy', 'portal:section', ['help'], {'help'}),
]

EMPLOYEE_GROUPS = [('Workspace', ['home', 'apps', 'news', 'events']), ('Library', ['life', 'documents', 'bookmarks']),
                   ('People', ['careers', 'recognition', 'joiners']), ('Services', ['holidays', 'canteen', 'benefits', 'help'])]
_E_GROUP = {k: g for g, keys in EMPLOYEE_GROUPS for k in keys}

# Content Manager items an administrator can reorder. Items only move inside their own group.
CM_GROUPS = ['Content', 'Services']
CM = [
    ('news', 'Content', 'News & Announcements', 'news'),
    ('life', 'Content', 'Life at Vishakha', 'image'),
    ('documents', 'Content', 'Documents', 'folder'),
    ('jobs', 'Content', 'Job Openings', 'briefcase'),
    ('joiners', 'Content', 'New Joiners', 'users'),
    ('events', 'Content', 'Events & Activities', 'calendar'),
    ('thoughts', 'Content', 'Thought of the Day', 'sparkles'),
    ('recognition', 'Content', 'Rewards & Recognition', 'award'),
    ('bulk', 'Content', 'Bulk upload', 'download'),
    ('archive', 'Content', 'Archive', 'folder'),
    ('canteen', 'Services', 'Canteen Menu', 'utensils'),
    ('applications', 'Services', 'Applications', 'grid'),
]


def saved_keys(menu):
    keys = cache.get(CACHE_KEY % menu)
    if keys is None:
        from .models import MenuOrder
        row = MenuOrder.objects.filter(menu=menu).first()
        keys = list(row.keys) if row else []
        cache.set(CACHE_KEY % menu, keys, 60)
    return keys


def apply_order(menu, keys_in_default_order):
    """The default list re-sorted by the saved order. Keys the saved list does not know keep their default place at the end."""
    saved = [k for k in saved_keys(menu) if k in keys_in_default_order]
    return saved + [k for k in keys_in_default_order if k not in saved]


def save_order(menu, keys):
    from .models import MenuOrder
    MenuOrder.objects.update_or_create(menu=menu, defaults={'keys': list(keys)})
    cache.delete(CACHE_KEY % menu)


def reset_order(menu):
    from .models import MenuOrder
    MenuOrder.objects.filter(menu=menu).delete()
    cache.delete(CACHE_KEY % menu)


def employee_grouped():
    """[(group name, [item tuples])] in the saved order. Items only move inside their own group."""
    by_key = {i[0]: i for i in EMPLOYEE}
    default = [k for _, keys in EMPLOYEE_GROUPS for k in keys]
    out = {g: [] for g, _ in EMPLOYEE_GROUPS}
    for k in apply_order('employee', default):
        out[_E_GROUP[k]].append(by_key[k])
    return list(out.items())


def employee_items():
    return [i for _, items in employee_grouped() for i in items]


def home_order(key):
    """Position of a home-page shelf: it follows the order of the left menu."""
    keys = [i[0] for i in employee_items()]
    return 10 + 10 * keys.index(key) if key in keys else 5


def cm_defaults():
    return {g: [i for i in CM if i[1] == g] for g in CM_GROUPS}


def cm_ordered():
    """{group: [(key, group, label, icon), ...]} in the saved order."""
    by_key = {i[0]: i for i in CM}
    ordered = apply_order('cm', [i[0] for i in CM])
    out = {g: [] for g in CM_GROUPS}
    for k in ordered:
        out[by_key[k][1]].append(by_key[k])
    return out


def move(menu, key, direction):
    if menu == 'employee':
        keys = [i[0] for i in employee_items()]
        group_of = lambda k: _E_GROUP.get(k)
    else:
        keys = [i[0] for g in cm_ordered().values() for i in g]
        by_key = {i[0]: i[1] for i in CM}
        group_of = lambda k: by_key.get(k)
    if key not in keys:
        return
    group = [k for k in keys if group_of(k) == group_of(key)]
    i = group.index(key)
    j = i - 1 if direction == 'up' else i + 1
    if not 0 <= j < len(group):
        return
    a, b = keys.index(group[i]), keys.index(group[j])
    keys[a], keys[b] = keys[b], keys[a]
    save_order(menu, keys)


# ---------------------------------------------------------------- Content Manager menu: what is allowed / active
def _allowed(user, slug):
    from .manager_views import SECTIONS, allowed
    config = SECTIONS[slug]
    return any(allowed(user, config['model'], a) for a in ('view', 'add', 'change'))


def area_of(request, record=None):
    """'life' for Life at Vishakha content (gallery photos, videos), else ''."""
    from .models import Announcement, Resource
    if request.GET.get('area') == 'life':
        return 'life'
    if isinstance(record, Announcement) and record.category == 'gallery':
        return 'life'
    if isinstance(record, Resource) and record.kind in Resource.LIFE_VIDEO_KINDS:
        return 'life'
    return ''


def cm_menu(request, record=None):
    from .manager_views import _can_bulk_upload
    user = request.user
    rm = request.resolver_match
    u = rm.url_name if rm else ''
    slug = (rm.kwargs.get('slug') if rm else '') or ''
    area = area_of(request, record)
    list_url = lambda s: reverse('content_manager:list', args=[s])
    recognition_names = {'recognition_admin', 'recognition_add', 'recognition_edit', 'recognition_likes', 'recognition_toggle', 'recognition_delete'}

    def entry(key, group, label, icon):
        url = active = visible = None
        if key == 'news':
            visible = _allowed(user, 'announcements'); url = list_url('announcements'); active = slug == 'announcements' and area != 'life'
        elif key == 'life':
            visible = _allowed(user, 'announcements') or _allowed(user, 'resources')
            url = (list_url('announcements') if _allowed(user, 'announcements') else list_url('resources')) + '?area=life'
            active = slug in ('announcements', 'resources') and area == 'life'
        elif key == 'documents':
            visible = _allowed(user, 'resources'); url = list_url('resources'); active = slug == 'resources' and area != 'life'
        elif key in ('jobs', 'joiners', 'thoughts'):
            visible = _allowed(user, key); url = list_url(key); active = slug == key
        elif key == 'events':
            visible = _allowed(user, 'events') or _allowed(user, 'activities')
            url = list_url('events' if _allowed(user, 'events') else 'activities')
            active = slug in ('events', 'activities') or u in ('event_participants', 'activity_results')
        elif key == 'recognition':
            visible = user.has_perm('portal.view_award'); url = reverse('content_manager:recognition_admin'); active = u in recognition_names
        elif key == 'bulk':
            visible = _can_bulk_upload(user); url = reverse('content_manager:bulk_upload'); active = u in ('bulk_upload', 'bulk_upload_sample', 'birthdays', 'birthdays_sample')
        elif key == 'archive':
            visible = True; url = reverse('content_manager:archive_page'); active = u in ('archive_page', 'archive_bulk')
        elif key == 'canteen':
            visible = user.has_perm('contenthub.manage_canteen_menu'); url = reverse('content_manager:canteen_menu'); active = u in ('canteen_menu', 'canteen_sample', 'canteen_upload')
        elif key == 'applications':
            visible = user.has_perm('portal.change_companyapplication'); url = reverse('content_manager:applications'); active = u in ('applications', 'app_logos', 'helpful_links')
        return {'key': key, 'label': label, 'icon': icon, 'url': url, 'active': bool(active), 'visible': bool(visible)}

    groups = []
    for g, items in cm_ordered().items():
        rows = [entry(*i) for i in items]
        rows = [r for r in rows if r['visible']]
        if rows:
            groups.append({'name': g, 'items': rows})
    return groups
