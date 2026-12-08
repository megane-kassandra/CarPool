from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('bookings', '0001_initial')]

    operations = [
        migrations.AddField(
            model_name='reservation',
            name='departure_code_digest',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
        migrations.AddField(
            model_name='reservation',
            name='departure_code_used_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
