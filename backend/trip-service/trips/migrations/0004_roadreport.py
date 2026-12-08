import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('trips', '0003_vehicle_companydriver')]

    operations = [
        migrations.CreateModel(
            name='RoadReport',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('reporter_id', models.UUIDField(db_index=True)),
                ('category', models.CharField(choices=[('TRAFFIC', 'Embouteillage'), ('OBSTACLE', 'Obstacle'), ('ROADWORK', 'Travaux'), ('DEGRADED', 'Route dégradée'), ('CLOSED', 'Route impraticable')], db_index=True, max_length=12)),
                ('latitude', models.DecimalField(decimal_places=6, max_digits=9)),
                ('longitude', models.DecimalField(decimal_places=6, max_digits=9)),
                ('description', models.CharField(blank=True, max_length=500)),
                ('status', models.CharField(choices=[('PENDING', 'À modérer'), ('PUBLISHED', 'Publié'), ('REJECTED', 'Refusé')], db_index=True, default='PENDING', max_length=10)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField()),
            ],
            options={'ordering': ['-created_at']},
        ),
    ]
