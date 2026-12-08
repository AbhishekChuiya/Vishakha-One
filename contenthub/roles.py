"""Content Manager groups and the permissions each one carries.

`sync_groups()` is safe to run any number of times. It creates the four groups (Administration, HR, Reception, Approver) and sets
their permissions EXACTLY as `group_specs()` says, so access always matches the table on the Team access page.
Give people GROUPS (Team access page or Django admin), never individual permissions.
"""
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

# Content Manager access is deliberately small: THREE department groups decide WHAT a person can manage, and ONE extra group
# (Approver) lets them approve and publish what their department group covers. Super Admin (a Django superuser) sees everything
# and is the only role that deletes content, sees who is online, or opens the admin-only tools.
ADMINISTRATION = 'Administration'
HR = 'HR'
RECEPTION = 'Reception'
DEPARTMENTS = (ADMINISTRATION, HR, RECEPTION)
APPROVER_ROLE = 'Approver'         # combine with a department group: approve, request changes, publish and archive that department's content
ROLE_GROUPS = DEPARTMENTS + (APPROVER_ROLE,)

# Groups from earlier releases that are no longer used: `tidy_groups` moves their members onto the groups above and deletes them.
OBSOLETE_GROUPS = ('Requester', 'Content Admin', 'Canteen Managers', 'Site Settings Managers', 'Administration Approvers',
                   'HR Approvers', 'Reception Approvers', 'Content Authors', 'Content Approvers', 'Content Administrators')

# What each section is for: shown on the Team access page so the super admin sees exactly what a department covers.
ACCESS_MATRIX = (
    ('News & Announcements', (ADMINISTRATION, HR, RECEPTION)),
    ('Policies & Documents', (ADMINISTRATION, HR, RECEPTION)),
    ('Job Openings', (HR,)),
    ('New Joiners', (HR,)),
    ('Events', (ADMINISTRATION, HR, RECEPTION)),
    ('Polls, Quizzes & Surveys', (ADMINISTRATION, HR, RECEPTION)),
    ('Thought of the Day', (ADMINISTRATION, HR, RECEPTION)),
    ('Birthdays', (HR,)),
    ('Canteen Menu', (ADMINISTRATION,)),
    ('Applications & Helpful links', (ADMINISTRATION, HR, RECEPTION)),
    ('Rewards & Recognition', (HR,)),
    ('Employee Feedback (read and reply)', (HR,)),
)

AUTHOR = ('view', 'add', 'change')
FULL = ('view', 'add', 'change', 'delete')


def _models():
    from contenthub.models import Activity, Announcement, Birthday, CanteenDay, DailyThought, Event, JobOpening, NewJoiner, Resource
    from portal.models import Award, CompanyApplication, Feedback, HelpfulLink
    return dict(Birthday=Birthday, Activity=Activity, Announcement=Announcement, CanteenDay=CanteenDay, DailyThought=DailyThought, Event=Event,
                JobOpening=JobOpening, NewJoiner=NewJoiner, Resource=Resource, CompanyApplication=CompanyApplication,
                HelpfulLink=HelpfulLink, Award=Award, Feedback=Feedback)


def group_specs():
    """name -> list of (model, (actions...)) entries. Keep this in step with ACCESS_MATRIX above."""
    M = _models()
    shared = [(M[k], AUTHOR) for k in ('Announcement', 'Resource', 'Event', 'DailyThought', 'Activity')] + \
             [(M['CompanyApplication'], AUTHOR), (M['HelpfulLink'], AUTHOR)]
    canteen = (M['CanteenDay'], ('manage_canteen_menu',))
    content_models = [M[k] for k in ('Announcement', 'Resource', 'JobOpening', 'NewJoiner', 'Event', 'DailyThought', 'Activity')]
    return {
        ADMINISTRATION: shared + [canteen],
        HR: shared + [(M['JobOpening'], AUTHOR), (M['NewJoiner'], AUTHOR), (M['Birthday'], FULL), (M['Award'], FULL),
                (M['Feedback'], ('view', 'change'))],
        RECEPTION: shared,
        # Approver only adds the right to approve; WHAT can be approved is still decided by the department group.
        APPROVER_ROLE: [(m, ('approve',)) for m in content_models],
    }


def _permission(model, name):
    """`view`/`add`/`change`/`delete`/`approve` become view_<model> etc.; anything else is a full codename."""
    codename = f'{name}_{model._meta.model_name}' if name in ('view', 'add', 'change', 'delete', 'approve') else name
    return Permission.objects.filter(content_type=ContentType.objects.get_for_model(model), codename=codename).first()


def tidy_groups(apply=False, log=print):
    """Move people from the old groups onto the new ones and delete the old groups.

    Old group           -> new groups
    Requester / Content Authors            -> (nothing automatic: pick their department on the Team access page)
    Content Admin / Content Administrators -> Administration + Approver
    Canteen Managers                        -> Administration
    Site Settings Managers                  -> Administration
    <Dept> Approvers                        -> <Dept> + Approver
    Content Approvers                       -> Approver (and they still need a department)
    A group that still has members with nowhere to go is kept and reported; nothing is lost silently.
    """
    mapping = {
        'Content Admin': (ADMINISTRATION, APPROVER_ROLE), 'Content Administrators': (ADMINISTRATION, APPROVER_ROLE),
        'Canteen Managers': (ADMINISTRATION,), 'Site Settings Managers': (ADMINISTRATION,),
        'Administration Approvers': (ADMINISTRATION, APPROVER_ROLE), 'HR Approvers': (HR, APPROVER_ROLE),
        'Reception Approvers': (RECEPTION, APPROVER_ROLE), 'Content Approvers': (APPROVER_ROLE,),
        'Requester': (), 'Content Authors': (),
    }
    sync_groups()
    report = {'moved': [], 'needs_department': [], 'deleted': []}
    for old_name in OBSOLETE_GROUPS:
        old = Group.objects.filter(name=old_name).first()
        if old is None:
            continue
        targets = list(Group.objects.filter(name__in=mapping.get(old_name, ())))
        for user in old.user_set.all():
            if apply:
                user.groups.add(*targets)
            report['moved'].append((user.get_username(), old_name, [t.name for t in targets]))
            if not any(t.name in DEPARTMENTS for t in targets) and not user.groups.filter(name__in=DEPARTMENTS).exists():
                report['needs_department'].append((user.get_username(), old_name))
        if apply:
            old.delete()
        report['deleted'].append(old_name)
    return report


def role_label(user):
    """Plain-language role shown in the Content Manager header."""
    if not user.is_authenticated:
        return ''
    if user.is_superuser:
        return 'Super Admin'
    names = set(user.groups.values_list('name', flat=True))
    depts = [d for d in DEPARTMENTS if d in names]
    if APPROVER_ROLE in names and depts:
        return f"{' / '.join(depts)} Approver"
    if depts:
        return ' / '.join(depts)
    if APPROVER_ROLE in names:
        return 'Approver'
    return 'Content Manager'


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
        group.permissions.set(perms)          # exact, so an old broad permission can never linger on a department group
        if log:
            log(f'{name}: {len(perms)} permissions' + (' (new group)' if created else ''))
    return missing


def sync_after_migrate(sender=None, **kwargs):
    """Keep the groups up to date after `migrate` (new features bring new permissions)."""
    try:
        sync_groups()
    except Exception:       # never break `migrate` because of group housekeeping
        pass
