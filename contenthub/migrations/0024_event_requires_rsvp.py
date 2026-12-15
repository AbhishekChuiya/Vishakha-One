from django.db import migrations, models


class Migration(migrations.Migration):
    """Attend / Decline is now chosen per event. Events that exist today keep the buttons (default True while adding the column),
    new events start without them (default False)."""

    dependencies = [('contenthub', '0023_hindi_fields')]

    operations = [
        migrations.AddField(
            model_name='event', name='requires_rsvp',
            field=models.BooleanField(default=True, verbose_name='Ask employees to attend or decline',
                                      help_text='Tick this only for events where you need to know who is coming. When it is off, employees just see the event and no Attend / Decline buttons.'),
        ),
        migrations.AlterField(
            model_name='event', name='requires_rsvp',
            field=models.BooleanField(default=False, verbose_name='Ask employees to attend or decline',
                                      help_text='Tick this only for events where you need to know who is coming. When it is off, employees just see the event and no Attend / Decline buttons.'),
        ),
    ]
