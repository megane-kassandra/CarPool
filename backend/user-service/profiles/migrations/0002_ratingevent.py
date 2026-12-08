from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('profiles', '0001_initial')]

    operations = [
        migrations.CreateModel(
            name='RatingEvent',
            fields=[
                ('review_id', models.UUIDField(primary_key=True, serialize=False)),
                ('user_id', models.UUIDField(db_index=True)),
                ('rating', models.PositiveSmallIntegerField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
