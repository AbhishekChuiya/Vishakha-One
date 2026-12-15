"""Session control: sign people out of every device (Content Manager > Sign-in Security and Team access).

`sign_out_user` / `sign_out_everyone` delete the stored sessions, so the person lands on the sign-in page at their next click.
"""
from django.contrib.sessions.models import Session
from django.utils import timezone


def _live():
    return Session.objects.filter(expire_date__gt=timezone.now())


def _owner(session):
    try:
        return int(session.get_decoded().get("_auth_user_id") or 0) or None
    except Exception:
        return None


def count_sessions():
    """(number of signed-in sessions, number of different people)."""
    people = [uid for uid in (_owner(s) for s in _live().iterator()) if uid]
    return len(people), len(set(people))


def _mark_signed_out(user_ids):
    try:
        from django.core.cache import cache
        from .models import UserPresence
        for uid in user_ids:
            cache.delete(f"vone:presence:{uid}")
        UserPresence.objects.filter(user_id__in=list(user_ids)).update(signed_out=True)
    except Exception:
        pass


def sign_out_user(user_id, keep_key=None):
    """Delete every session of one person (except `keep_key`). Returns how many were removed."""
    gone, owners = [], set()
    for s in _live().iterator():
        if s.session_key != keep_key and _owner(s) == int(user_id):
            gone.append(s.session_key)
            owners.add(int(user_id))
    Session.objects.filter(session_key__in=gone).delete()
    if gone and keep_key is None:
        _mark_signed_out(owners)
    return len(gone)


def sign_out_everyone(keep_key=None):
    """Delete every session except `keep_key` (the administrator who pressed the button). Returns (sessions, people)."""
    gone, owners = [], set()
    for s in _live().iterator():
        if s.session_key == keep_key:
            continue
        uid = _owner(s)
        gone.append(s.session_key)
        if uid:
            owners.add(uid)
    Session.objects.filter(session_key__in=gone).delete()
    _mark_signed_out(owners)
    return len(gone), len(owners)
