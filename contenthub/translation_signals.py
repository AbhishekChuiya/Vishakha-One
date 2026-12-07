"""After a content record is saved, start the background Hindi translator (when AUTO_TRANSLATE is set)."""
from django.db.models.signals import post_save


def _saved(sender, instance, created=False, update_fields=None, **kw):
    from . import translation
    translation.schedule()


def connect():
    from . import translation
    for model, _bases in translation.content_models():
        post_save.connect(_saved, sender=model, dispatch_uid="vone_translate_%s" % model.__name__)
