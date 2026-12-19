from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [('inventario', '0014_configuraciontienda_whatsapp')]

    operations = [
        migrations.AddField(
            model_name='producto', name='codigo_fabricante',
            field=models.CharField(blank=True, db_index=True, default='', max_length=80, verbose_name='Código del fabricante (OEM)'),
        ),
        migrations.CreateModel(
            name='CompatibilidadProducto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('marca_moto', models.CharField(max_length=60)),
                ('modelo_moto', models.CharField(blank=True, default='', help_text='Vacío = todos los modelos de la marca', max_length=80)),
                ('anio_desde', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('anio_hasta', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('nota', models.CharField(blank=True, default='', max_length=200)),
                ('confirmado', models.BooleanField(default=False, help_text='Una persona verificó que sí le queda')),
                ('origen', models.CharField(choices=[('MANUAL', 'Manual'), ('IA', 'Sugerido por IA'), ('ORDEN', 'Confirmado en una orden')], default='MANUAL', max_length=10)),
                ('fecha', models.DateTimeField(auto_now_add=True)),
                ('producto', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='compatibilidades', to='inventario.producto')),
            ],
            options={'verbose_name': 'Compatibilidad de producto', 'verbose_name_plural': 'Compatibilidades de productos', 'ordering': ['marca_moto', 'modelo_moto']},
        ),
        migrations.AddIndex(
            model_name='compatibilidadproducto',
            index=models.Index(fields=['marca_moto', 'modelo_moto'], name='inventario__marca_m_idx'),
        ),
    ]
