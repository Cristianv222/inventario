from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [('taller', '0018_ordentrabajo_posicion_manual')]

    operations = [
        migrations.CreateModel(
            name='ParteMoto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('codigo', models.SlugField(max_length=40, unique=True)),
                ('nombre', models.CharField(max_length=80)),
                ('palabras_clave', models.TextField(blank=True, default='', help_text='Cómo lo dice el cliente, separado por comas')),
                ('palabras_producto', models.CharField(blank=True, default='', help_text='Qué buscar en el inventario para esta parte, separado por comas', max_length=200)),
                ('orden', models.PositiveSmallIntegerField(default=0)),
                ('padre', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='hijos', to='taller.partemoto')),
            ],
            options={'verbose_name': 'Parte de la moto', 'verbose_name_plural': 'Partes de la moto', 'ordering': ['orden', 'nombre']},
        ),
        migrations.AddField(
            model_name='ordentrabajo', name='partes_moto',
            field=models.ManyToManyField(blank=True, related_name='ordenes', to='taller.partemoto', verbose_name='Partes de la moto a trabajar'),
        ),
    ]
