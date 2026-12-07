"""python manage.py translate_pending - fill every EMPTY Hindi field of the portal content with the engine named in AUTO_TRANSLATE.
Started automatically (as a separate process) from the Content Manager "Hindi translation" page and after content is saved."""
from django.core.management.base import BaseCommand, CommandError

from contenthub import translation


class Command(BaseCommand):
    help = "Machine-translate all empty Hindi fields (engine from AUTO_TRANSLATE)."

    def handle(self, *args, **opts):
        try:
            n = translation.run_pending(log=self.stdout.write)
        except translation.TranslationError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS("Translated %d texts." % n))
