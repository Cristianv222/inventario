from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_alter_parametrosistema_valor'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='AseoParticipante',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('activo', models.BooleanField(default=True)),
                ('carga_inicial', models.PositiveIntegerField(default=0, help_text='Turnos que se le cuentan al entrar, para no deberle el pasado a quien llega después.')),
                ('agregado_en', models.DateTimeField(auto_now_add=True)),
                ('usuario', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='aseo_participante', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Participante del aseo', 'verbose_name_plural': 'Participantes del aseo'},
        ),
        migrations.CreateModel(
            name='AseoSorteo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha_inicio', models.DateField()),
                ('fecha_fin', models.DateField()),
                ('creado_en', models.DateTimeField(auto_now_add=True)),
                ('participantes', models.JSONField(default=list, help_text='Quiénes entraron y cuánta carga llevaba cada uno.')),
                ('intentos', models.PositiveIntegerField(default=1)),
                ('creado_por', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Sorteo de aseo', 'verbose_name_plural': 'Sorteos de aseo', 'ordering': ['-fecha_inicio']},
        ),
        migrations.CreateModel(
            name='AseoTurno',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha', models.DateField(unique=True)),
                ('estado', models.CharField(choices=[('PENDIENTE', 'Pendiente'), ('HECHO', 'Hecho'), ('NO_HECHO', 'No se hizo')], default='PENDIENTE', max_length=10)),
                ('hecho_en', models.DateTimeField(blank=True, null=True)),
                ('nota', models.CharField(blank=True, max_length=200)),
                ('asignado', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='aseo_turnos', to=settings.AUTH_USER_MODEL)),
                ('hecho_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='aseo_hechos', to=settings.AUTH_USER_MODEL)),
                ('sorteo', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='turnos', to='core.aseosorteo')),
            ],
            options={'verbose_name': 'Turno de aseo', 'verbose_name_plural': 'Turnos de aseo', 'ordering': ['fecha']},
        ),
    ]
