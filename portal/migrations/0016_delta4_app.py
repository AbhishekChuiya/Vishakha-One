from django.db import migrations


def add_delta4(apps, schema_editor):
    """Make sure the Delta 4 safety application is in the directory. Never touches the other applications."""
    App = apps.get_model("portal", "CompanyApplication")
    from django.db.models import Max
    app = App.objects.filter(name__iexact="Delta 4").first() or App.objects.filter(url__icontains="deltafour.co").first()
    if app is None:
        top = App.objects.aggregate(m=Max("display_order"))["m"] or 0
        app = App(name="Delta 4", display_order=top + 1)
    app.url = "https://vishakha.deltafour.co/"
    app.category = app.category or "Operations"
    app.description = app.description or "Delta 4 safety application"
    app.icon_path = "assets/apps/delta4.svg"
    app.is_active = True
    app.save()


class Migration(migrations.Migration):
    dependencies = [("portal", "0015_award_like")]
    operations = [migrations.RunPython(add_delta4, migrations.RunPython.noop)]
