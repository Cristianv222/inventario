from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('taller', '0017_permiso_reabrir_orden')]

    operations = [
        migrations.AddField(
            model_name='ordentrabajo',
            name='posicion_manual',
            field=models.PositiveIntegerField(blank=True, db_index=True, null=True),
        ),
    ]
