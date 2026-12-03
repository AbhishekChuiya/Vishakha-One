"""Content Manager groups and the permissions each one carries.

`sync_groups()` is safe to run any number of times: it creates missing groups and ADDS permissions (it never takes
one away), so permissions for newly added features reach the groups automatically after every `migrate`.
Give people GROUPS in Django admin, not individual permissions - individual permissions miss new features.
"""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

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
        'Content Authors': [(m, AUTHOR) for m in content],
        'Content Approvers': [(m, APPROVER_FULL) for m in content],
        'Canteen Managers': [canteen],
        'Site Settings Managers': settings_,
        'Content Administrators': [(m, EVERYTHING) for m in content] + [canteen] + settings_,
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


def sync_groups(log=None):
    """Create / top-up every group. Returns the list of permissions that did not exist yet (empty when all is well)."""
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
