from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('bookings', '0004_tripreview')]

    operations = [
        migrations.AddField(
            model_name='tripreview', name='rating_synced',
            field=models.BooleanField(default=False),
        ),
    ]
