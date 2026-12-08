from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0006_aseo_dias_libres'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(model_name='aseosorteo', name='anulado', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='aseosorteo', name='motivo_anulacion', field=models.CharField(blank=True, max_length=200)),
        migrations.AddField(model_name='aseosorteo', name='anulado_por', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
    ]
