from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('inventario', '0013_configuraciontienda_resend_api_key')]

    operations = [
        migrations.AddField(model_name='configuraciontienda', name='whatsapp_verify_token',
            field=models.CharField(blank=True, default='', help_text='Texto que tú inventas; el mismo va en Meta al configurar el webhook', max_length=120, verbose_name='WhatsApp: token de verificación del webhook')),
        migrations.AddField(model_name='configuraciontienda', name='whatsapp_access_token',
            field=models.CharField(blank=True, default='', max_length=600, verbose_name='WhatsApp: token de acceso permanente')),
        migrations.AddField(model_name='configuraciontienda', name='whatsapp_phone_id',
            field=models.CharField(blank=True, default='', max_length=60, verbose_name='WhatsApp: ID del número de teléfono')),
        migrations.AddField(model_name='configuraciontienda', name='whatsapp_waba_id',
            field=models.CharField(blank=True, default='', max_length=60, verbose_name='WhatsApp: ID de la cuenta de WhatsApp Business')),
        migrations.AddField(model_name='configuraciontienda', name='whatsapp_app_secret',
            field=models.CharField(blank=True, default='', max_length=120, verbose_name='WhatsApp: secreto de la app (firma de mensajes)')),
    ]
