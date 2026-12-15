import logging

logger = logging.getLogger("vone.push")


def announcement_saved(sender, instance, **kwargs):
    """A company notice that has just become visible is pushed once to everyone who allowed notifications."""
    try:
        from django.db import transaction
        from portal import push
        if push.enabled() and push.notice_is_due(instance):
            # Only once the save is really committed, so the push can never run ahead of (or without) the saved notice.
            transaction.on_commit(lambda: push.push_company_notice(instance))
    except Exception:  # pushing must never break saving content
        logger.exception("Could not push company notice")


def award_saved(sender, instance, created=False, **kwargs):
    """A new recognition card can notify everyone - only when the administrator switched that on."""
    if not created or not instance.is_published:
        return
    try:
        from django.db import transaction
        from portal import push
        from . import notification_rules
        if push.enabled() and notification_rules.push_allowed('recognition'):
            body = ' - '.join(x for x in (instance.category, instance.designation) if x) or 'Celebrating great work.'
            transaction.on_commit(lambda: push.send_to_everyone('Rewards & Recognition: ' + instance.person_name, body, url='/recognition/', tag='award-%s' % instance.pk))
    except Exception:
        logger.exception("Could not push recognition")


# ---- other content: new joiners, events, policies, documents, jobs, polls, thoughts -------------------------
FRESH_HOURS = 6     # only content that became visible in the last few hours is announced (enabling a switch never replays old content)


def _generic(instance):
    """(kind, title, body, url) for content that can notify everyone, or None."""
    from .models import Event, JobOpening, NewJoiner, Resource, Activity, DailyThought
    if isinstance(instance, NewJoiner):
        return ('joiner', 'Welcome ' + instance.employee_name, ' - '.join(x for x in (instance.designation, instance.department) if x) or 'A new colleague has joined.', '/joiners/')
    if isinstance(instance, Event):
        return ('event', 'New event: ' + instance.title, instance.summary or 'Tap to see the details.', '/events/')
    if isinstance(instance, Resource):
        if instance.kind == 'policy':
            return ('policy', 'New policy: ' + instance.title, instance.summary or 'Tap to read it.', '/policies/')
        return ('document', 'New ' + instance.get_kind_display().lower() + ': ' + instance.title, instance.summary or 'Tap to open it.', '/videos/' if instance.kind in ('video', 'training', 'corporate_film', 'event_video') else '/documents/')
    if isinstance(instance, JobOpening):
        return ('job', 'New job opening: ' + instance.title, instance.summary or 'Open to employees.', '/careers/')
    if isinstance(instance, Activity):
        return ('activity', 'New: ' + instance.title, instance.summary or 'Tap to take part.', '/engage/')
    if isinstance(instance, DailyThought):
        return ('thought', 'Thought of the day', instance.title, '/')
    return None


def push_if_due(instance):
    """Announce one newly visible item to everyone, once, if the administrator switched that kind on."""
    from datetime import timedelta
    from django.db import IntegrityError, transaction
    from django.utils import timezone
    from portal import push
    from . import notification_rules
    from .models import PushedContent
    info = _generic(instance)
    if not info or not push.enabled():
        return 0
    kind, title, body, url = info
    now = timezone.now()
    if not (instance.is_published and instance.approval_status == 'approved' and not instance.is_archived
            and now - timedelta(hours=FRESH_HOURS) <= instance.published_at <= now) or not notification_rules.push_allowed(kind):
        return 0
    try:
        with transaction.atomic():
            PushedContent.objects.create(kind=type(instance).__name__ + ':' + kind, object_id=instance.pk)
    except IntegrityError:
        return 0
    return push.send_to_everyone(title, body, url=url, tag='%s-%s' % (kind, instance.pk))


def content_saved(sender, instance, **kwargs):
    try:
        from django.db import transaction
        transaction.on_commit(lambda: push_if_due(instance))
    except Exception:
        logger.exception("Could not push new content")


def send_due_content():
    """Scheduled items whose time has come (run every minute with the other due notices)."""
    from datetime import timedelta
    from django.utils import timezone
    from .models import Event, JobOpening, NewJoiner, Resource, Activity, DailyThought
    since = timezone.now() - timedelta(hours=FRESH_HOURS)
    total = 0
    for model in (NewJoiner, Event, Resource, JobOpening, Activity, DailyThought):
        for obj in model.objects.filter(is_published=True, approval_status='approved', is_archived=False, published_at__gte=since, published_at__lte=timezone.now()):
            try:
                total += 1 if push_if_due(obj) else 0
            except Exception:
                logger.exception("Could not push %s", obj)
    return total
