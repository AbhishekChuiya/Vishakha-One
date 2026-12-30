from django.core.management.base import BaseCommand

from contenthub.models import Resource
from contenthub.textindex import extract_text


class Command(BaseCommand):
    help = "Read the text inside uploaded documents (PDF, Word, PowerPoint, Excel) so that search can find words inside them."

    def handle(self, *args, **options):
        done = 0
        for r in Resource.objects.exclude(file=""):
            text = extract_text(r.file)
            if text != r.search_text:
                Resource.objects.filter(pk=r.pk).update(search_text=text)
                done += 1
        self.stdout.write(f"Indexed {done} document(s).")
