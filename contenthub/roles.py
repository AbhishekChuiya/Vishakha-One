"""Content Manager groups and the permissions each one carries.

`sync_groups()` is safe to run any number of times: it creates missing groups and ADDS permissions (it never takes
one away), so permissions for newly added features reach the groups automatically after every `migrate`.
Give people GROUPS in Django admin, not individual permissions - individual permissions miss new features.
"""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

# The four Content Manager roles (Super Admin is a Django superuser, created with `python manage.py createsuperuser`).
REQUESTER = 'Requester'            # creates and edits content, saves drafts, submits for approval; cannot publish
APPROVER_ROLE = 'Approver'         # everything a requester can do, and also edits others' content, approves, requests changes, publishes, archives
ADMIN_ROLE = 'Content Admin'       # everything an approver can do, plus delete, canteen menu, applications, helpful links, birthdays
ROLE_GROUPS = (REQUESTER, APPROVER_ROLE, ADMIN_ROLE)
LEGACY_NAMES = {'Content Authors': REQUESTER, 'Content Approvers': APPROVER_ROLE, 'Content Administrators': ADMIN_ROLE}

AUTHOR = ('view', 'add', 'change')
APPROVER = ('view', 'change', 'approve')          # used by the department approver groups (combine with an authoring group)
APPROVER_FULL = ('view', 'add', 'change', 'approve')   # the all-round approver can also create and publish directly
EVERYTHING = ('view', 'add', 'change', 'delete', 'approve')


def _models():
    from contenthub.models import Activity, Announcement, Birthday, CanteenDay, DailyThought, Event, JobOpening, NewJoiner, Resource
    from portal.models import CompanyApplication, HelpfulLink
    return dict(Birthday=Birthday, Activity=Activity, Announcement=Announcement, CanteenDay=CanteenDay, DailyThought=DailyThought, Event=Event,
                JobOpening=JobOpening, NewJoiner=NewJoiner, Resource=Resource, CompanyApplication=CompanyApplication,
                HelpfulLink=HelpfulLink)


def group_specs():
    """name -> list of (model, (actions...)) or (model, 'codename') entries."""
    M = _models()
    content = [M[k] for k in ('Announcement', 'Resource', 'JobOpening', 'NewJoiner', 'Event', 'DailyThought', 'Activity')]
    canteen = (M['CanteenDay'], ('manage_canteen_menu',))
    settings_ = [(M['CompanyApplication'], ('view', 'add', 'change')), (M['HelpfulLink'], ('view', 'add', 'change', 'delete')),
                 (M['Birthday'], ('view', 'add', 'change', 'delete'))]
    return {
        # ---- broad roles ----
        REQUESTER: [(m, AUTHOR) for m in content],
        APPROVER_ROLE: [(m, APPROVER_FULL) for m in content],
        'Canteen Managers': [canteen],
        'Site Settings Managers': settings_,
        ADMIN_ROLE: [(m, EVERYTHING) for m in content] + [canteen] + settings_,
        # ---- department roles (kept from earlier releases) ----
        'Reception': [(M['Announcement'], AUTHOR), (M['Event'], AUTHOR), (M['Activity'], AUTHOR), canteen],
        'HR': [(M['Birthday'], ('view', 'add', 'change', 'delete')), (M['Announcement'], AUTHOR), (M['JobOpening'], AUTHOR), (M['NewJoiner'], AUTHOR), (M['DailyThought'], AUTHOR), (M['Activity'], AUTHOR)],
        'Administration': [(M['Announcement'], AUTHOR), (M['Resource'], AUTHOR), (M['Event'], AUTHOR), (M['DailyThought'], AUTHOR),
                           (M['Activity'], AUTHOR), canteen] + settings_,
        'Reception Approvers': [(M['Announcement'], APPROVER), (M['Event'], APPROVER), (M['Activity'], APPROVER)],
        'HR Approvers': [(M['Announcement'], APPROVER), (M['JobOpening'], APPROVER), (M['NewJoiner'], APPROVER),
                         (M['DailyThought'], APPROVER), (M['Activity'], APPROVER)],
        'Administration Approvers': [(M['Announcement'], APPROVER), (M['Resource'], APPROVER), (M['Event'], APPROVER),
                                     (M['DailyThought'], APPROVER), (M['Activity'], APPROVER)],
        # Policy Editors (policies only, no approval) is created by setup_step11_roles and is deliberately NOT widened here.
    }


def _permission(model, name):
    """`view`/`add`/`change`/`delete`/`approve` become view_<model> etc.; anything else is a full codename."""
    codename = f'{name}_{model._meta.model_name}' if name in ('view', 'add', 'change', 'delete', 'approve') else name
    return Permission.objects.filter(content_type=ContentType.objects.get_for_model(model), codename=codename).first()


def rename_legacy_groups():
    """Earlier releases called the roles Content Authors / Approvers / Administrators. Rename them in place so members keep their access."""
    for old, new in LEGACY_NAMES.items():
        legacy = Group.objects.filter(name=old).first()
        if legacy is None:
            continue
        target = Group.objects.filter(name=new).first()
        if target is None:
            legacy.name = new
            legacy.save(update_fields=['name'])
        else:                                         # both exist: move the members across, then drop the old one
            for user in legacy.user_set.all():
                user.groups.add(target)
            legacy.delete()


def role_label(user):
    """Plain-language role shown in the Content Manager header."""
    if not user.is_authenticated:
        return ''
    if user.is_superuser:
        return 'Super Admin'
    names = set(user.groups.values_list('name', flat=True))
    if ADMIN_ROLE in names:
        return 'Admin'
    if APPROVER_ROLE in names or user.has_perm('contenthub.approve_announcement'):
        return 'Approver'
    if REQUESTER in names or user.has_perm('contenthub.add_announcement') or user.has_perm('contenthub.add_resource'):
        return 'Requester'
    return 'Content Manager'


def sync_groups(log=None):
    """Create / top-up every group. Returns the list of permissions that did not exist yet (empty when all is well)."""
    rename_legacy_groups()
    missing = []
    for name, specs in group_specs().items():
        perms = []
        for model, actions in specs:
            for action in actions:
                perm = _permission(model, action)
                if perm is None:
                    missing.append(f'{model._meta.label}:{action}')
                else:
                    perms.append(perm)
        group, created = Group.objects.get_or_create(name=name)
        group.permissions.add(*perms)
        if log:
            log(f'{name}: {len(perms)} permissions' + (' (new group)' if created else ''))
    return missing


def sync_after_migrate(sender=None, **kwargs):
    """Keep the groups up to date after `migrate` (new features bring new permissions)."""
    try:
        sync_groups()
    except Exception:       # never break `migrate` because of group housekeeping
        pass
