from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('clientes', '0001_initial'),
        ('ventas', '0008_venta_moto_datos'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='NotaVenta',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('titulo', models.CharField(blank=True, default='', help_text='Nombre de la burbuja (si se deja vacío se arma con la moto)', max_length=120)),
                ('cliente_nombre', models.CharField(blank=True, default='', max_length=200)),
                ('cliente_identificacion', models.CharField(blank=True, default='', max_length=30)),
                ('moto_marca', models.CharField(blank=True, default='', max_length=60)),
                ('moto_modelo', models.CharField(blank=True, default='', max_length=60)),
                ('moto_color', models.CharField(blank=True, default='', max_length=40)),
                ('lineas', models.JSONField(blank=True, default=list)),
                ('estado', models.CharField(choices=[('ABIERTA', 'Abierta'), ('TRASLADADA', 'Trasladada al POS'), ('COBRADA', 'Cobrada'), ('DESCARTADA', 'Descartada')], db_index=True, default='ABIERTA', max_length=12)),
                ('creado_en', models.DateTimeField(auto_now_add=True)),
                ('actualizado_en', models.DateTimeField(auto_now=True)),
                ('cliente', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='notas_venta', to='clientes.cliente')),
                ('usuario', models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='notas_venta', to=settings.AUTH_USER_MODEL)),
                ('venta', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='notas_origen', to='ventas.venta')),
            ],
            options={
                'verbose_name': 'Nota de venta',
                'verbose_name_plural': 'Notas de venta',
                'ordering': ['creado_en'],
            },
        ),
    ]
