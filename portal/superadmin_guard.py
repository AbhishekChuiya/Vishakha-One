"""A Super Admin cannot be demoted, deactivated or deleted through the website, by anyone (not even another Super Admin).

This is a safety net behind the Team access page (which never offers it) and Django admin (where those fields are locked).
Only IT, from the server's command line, can end a Super Admin: set VONE_ALLOW_SUPERADMIN_REVOKE=1 for that one command.
"""
import os

from django.core.exceptions import PermissionDenied
from django.db.models.signals import pre_delete, pre_save

MESSAGE = "A Super Admin account cannot be disabled, demoted or deleted from the portal."


def _allowed():
    return os.getenv("VONE_ALLOW_SUPERADMIN_REVOKE") == "1"


def _guard_save(sender, instance, update_fields=None, **kwargs):
    if _allowed() or not instance.pk:
        return
    if update_fields is not None and not ({"is_superuser", "is_active"} & set(update_fields)):
        return                                                      # e.g. last_login: nothing to check
    was = sender.objects.filter(pk=instance.pk).values("is_superuser", "is_active").first()
    if was and was["is_superuser"] and (not instance.is_superuser or not instance.is_active):
        raise PermissionDenied(MESSAGE)


def _guard_delete(sender, instance, **kwargs):
    if not _allowed() and instance.is_superuser:
        raise PermissionDenied(MESSAGE)


def connect_signals():
    from django.contrib.auth import get_user_model
    User = get_user_model()
    pre_save.connect(_guard_save, sender=User, dispatch_uid="vone_superadmin_guard_save")
    pre_delete.connect(_guard_delete, sender=User, dispatch_uid="vone_superadmin_guard_delete")
