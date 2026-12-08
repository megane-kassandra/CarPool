from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('bookings', '0007_sosalert')]

    operations = [
        migrations.AddField(
            model_name='reservation', name='is_express',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='reservation', name='pickup_latitude',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name='reservation', name='pickup_longitude',
            field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
        ),
    ]
