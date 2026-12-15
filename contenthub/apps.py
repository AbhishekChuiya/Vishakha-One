from django.apps import AppConfig


class ContenthubConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'contenthub'

    def ready(self):
        from django.db.models.signals import post_save
        from .models import Announcement
        from . import push_signals
        post_save.connect(push_signals.announcement_saved, sender=Announcement, dispatch_uid='vone_push_announcement')
        from portal.models import Award
        post_save.connect(push_signals.award_saved, sender=Award, dispatch_uid='vone_push_award')
        from .models import Event, JobOpening, NewJoiner, Resource, Activity, DailyThought
        for model in (Event, JobOpening, NewJoiner, Resource, Activity, DailyThought):
            post_save.connect(push_signals.content_saved, sender=model, dispatch_uid='vone_push_content_%s' % model.__name__)
        from . import translation_signals
        translation_signals.connect()
        from django.db.models.signals import post_migrate
        from . import roles
        post_migrate.connect(roles.sync_after_migrate, dispatch_uid='vone_sync_content_groups')
