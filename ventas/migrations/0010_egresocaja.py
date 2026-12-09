from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('ventas', '0009_notaventa'),
        ('taller', '0017_permiso_reabrir_orden'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='EgresoCaja',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha', models.DateField(db_index=True)),
                ('fecha_hora', models.DateTimeField(auto_now_add=True)),
                ('tipo', models.CharField(choices=[('GASTO', 'Gasto del local'), ('COMPRA', 'Compra / proveedor'), ('TALLER', 'Dinero a cuenta de un técnico'), ('PRODUCTO_TALLER', 'Producto a cuenta de un técnico'), ('RETIRO', 'Retiro / otro')], max_length=20)),
                ('concepto', models.CharField(max_length=200)),
                ('monto', models.DecimalField(decimal_places=2, max_digits=10)),
                ('estado', models.CharField(db_index=True, default='VIGENTE', max_length=10)),
                ('anulado_en', models.DateTimeField(blank=True, null=True)),
                ('motivo_anulacion', models.CharField(blank=True, max_length=200)),
                ('adelanto', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='egreso_caja', to='taller.adelantotecnico')),
                ('anulado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
                ('consumo', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='egreso_caja', to='taller.consumotecnico')),
                ('tecnico', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='egresos_caja', to='taller.tecnico')),
                ('usuario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='egresos_caja', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Egreso de caja', 'verbose_name_plural': 'Egresos de caja', 'ordering': ['-fecha_hora']},
        ),
    ]
