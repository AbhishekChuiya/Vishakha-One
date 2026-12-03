from django.db import migrations


def point_bank_link(apps, schema_editor):
    HelpfulLink = apps.get_model("portal", "HelpfulLink")
    HelpfulLink.objects.filter(title="Bank Benefits", url="/documents/?category=bank_benefit").update(url="/benefits/#bank-offers")


class Migration(migrations.Migration):
    dependencies = [("portal", "0008_helpful_link_videos")]
    operations = [migrations.RunPython(point_bank_link, migrations.RunPython.noop)]
