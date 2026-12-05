from django.db import migrations


def forwards(apps, schema_editor):
    from portal.company_apps import apply
    apply(apps.get_model("portal", "CompanyApplication"))


class Migration(migrations.Migration):
    dependencies = [("portal", "0010_official_app_links_and_logos")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
