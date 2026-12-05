from django.db import migrations


def forwards(apps, schema_editor):
    from portal.company_apps import apply
    apply(apps.get_model("portal", "CompanyApplication"))


class Migration(migrations.Migration):
    dependencies = [("portal", "0009_helpful_link_bank_offers")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
