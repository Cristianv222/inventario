from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('inventario', '0015_compatibilidad_producto'),
    ]

    operations = [
        migrations.CreateModel(
            name='SolicitudReposicion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre_producto', models.CharField(max_length=200)),
                ('marca_texto', models.CharField(blank=True, default='', help_text='Si la marca no está en el sistema', max_length=80)),
                ('stock_reportado', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('cantidad', models.DecimalField(decimal_places=2, default=1, max_digits=10)),
                ('nota', models.CharField(blank=True, default='', max_length=250)),
                ('urgente', models.BooleanField(default=False)),
                ('estado', models.CharField(choices=[('PENDIENTE', 'Pendiente'), ('PEDIDO', 'Pedido al proveedor'), ('RECIBIDO', 'Recibido'), ('CANCELADO', 'Cancelado')], db_index=True, default='PENDIENTE', max_length=10)),
                ('orden_numero', models.CharField(blank=True, default='', help_text='Orden de trabajo que lo originó', max_length=30)),
                ('fecha_solicitud', models.DateTimeField(auto_now_add=True)),
                ('fecha_pedido', models.DateTimeField(blank=True, null=True)),
                ('fecha_recibido', models.DateTimeField(blank=True, null=True)),
                ('marca', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='solicitudes_reposicion', to='inventario.marca')),
                ('producto', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='solicitudes_reposicion', to='inventario.producto')),
                ('solicitado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Solicitud de reposición', 'verbose_name_plural': 'Solicitudes de reposición', 'ordering': ['-urgente', '-fecha_solicitud']},
        ),
    ]
