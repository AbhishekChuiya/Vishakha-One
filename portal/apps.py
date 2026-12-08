from django.apps import AppConfig


class PortalConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'portal'

    def ready(self):
        from . import presence, superadmin_guard
        presence.connect_signals()
        superadmin_guard.connect_signals()
