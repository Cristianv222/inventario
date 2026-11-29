from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ventas', '0007_detalleventa_comision_liquidada_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='venta',
            name='moto_marca',
            field=models.CharField(blank=True, default='', max_length=60),
        ),
        migrations.AddField(
            model_name='venta',
            name='moto_modelo',
            field=models.CharField(blank=True, default='', max_length=60),
        ),
        migrations.AddField(
            model_name='venta',
            name='moto_color',
            field=models.CharField(blank=True, default='', max_length=40),
        ),
    ]
