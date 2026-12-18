from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('bookings', '0008_express_pickup')]

    operations = [
        migrations.AddField(
            model_name='reservation',
            name='departure_code',
            field=models.CharField(blank=True, default='', max_length=6),
        ),
    ]
