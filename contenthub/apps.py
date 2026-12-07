from django.apps import AppConfig


class ContenthubConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'contenthub'

    def ready(self):
        from django.db.models.signals import post_save
        from .models import Announcement
        from . import push_signals
        post_save.connect(push_signals.announcement_saved, sender=Announcement, dispatch_uid='vone_push_announcement')
        from . import translation_signals
        translation_signals.connect()
        from django.db.models.signals import post_migrate
        from . import roles
        post_migrate.connect(roles.sync_after_migrate, dispatch_uid='vone_sync_content_groups')
