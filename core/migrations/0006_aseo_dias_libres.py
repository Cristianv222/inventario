from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('core', '0005_aseo')]

    operations = [
        migrations.AddField(
            model_name='aseoparticipante',
            name='dias_libres',
            field=models.JSONField(blank=True, default=list, help_text='Días de la semana en que NO asiste (0=lunes … 5=sábado).'),
        ),
    ]
