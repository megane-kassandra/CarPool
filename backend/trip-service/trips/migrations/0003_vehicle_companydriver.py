import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('trips', '0002_trip_gps')]

    operations = [
        migrations.CreateModel(
            name='Vehicle',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('owner_id', models.UUIDField(db_index=True)),
                ('registration', models.CharField(max_length=24, unique=True)),
                ('make', models.CharField(max_length=80)),
                ('model_name', models.CharField(max_length=80)),
                ('capacity', models.PositiveSmallIntegerField()),
                ('registration_document', models.BinaryField()),
                ('registration_document_type', models.CharField(max_length=100)),
                ('insurance_document', models.BinaryField()),
                ('insurance_document_type', models.CharField(max_length=100)),
                ('insurance_expires_at', models.DateField()),
                ('status', models.CharField(choices=[('PENDING', 'En attente'), ('VERIFIED', 'Vérifié'), ('REJECTED', 'Refusé')], db_index=True, default='PENDING', max_length=10)),
                ('review_note', models.CharField(blank=True, max_length=500)),
                ('reviewed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='CompanyDriver',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('company_id', models.UUIDField(db_index=True)),
                ('full_name', models.CharField(max_length=160)),
                ('license_number', models.CharField(max_length=80)),
                ('license_document', models.BinaryField()),
                ('license_document_type', models.CharField(max_length=100)),
                ('photo', models.BinaryField()),
                ('photo_content_type', models.CharField(max_length=50)),
                ('status', models.CharField(choices=[('PENDING', 'En attente'), ('VERIFIED', 'Vérifié'), ('REJECTED', 'Refusé')], db_index=True, default='PENDING', max_length=10)),
                ('review_note', models.CharField(blank=True, max_length=500)),
                ('reviewed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'constraints': [models.UniqueConstraint(fields=('company_id', 'license_number'), name='uniq_company_license')]},
        ),
        migrations.AddField(
            model_name='trip', name='assigned_company_driver_id',
            field=models.UUIDField(blank=True, null=True),
        ),
    ]
