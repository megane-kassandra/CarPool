import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('bookings', '0002_reservation_departure_code')]

    operations = [
        migrations.CreateModel(
            name='IncidentReport',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('reporter_id', models.UUIDField(db_index=True)),
                ('category', models.CharField(choices=[('PERSON_MISMATCH', 'Personne différente'), ('VEHICLE_MISMATCH', 'Véhicule différent'), ('SAFETY', 'Sécurité'), ('OTHER', 'Autre')], max_length=24)),
                ('description', models.CharField(max_length=2000)),
                ('status', models.CharField(choices=[('OPEN', 'À traiter'), ('REVIEWING', 'En cours'), ('RESOLVED', 'Résolu'), ('DISMISSED', 'Classé sans suite')], db_index=True, default='OPEN', max_length=16)),
                ('resolution_note', models.CharField(blank=True, max_length=2000)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('reservation', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='reports', to='bookings.reservation')),
            ],
            options={'ordering': ['-created_at']},
        ),
    ]
