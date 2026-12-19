from django.db import migrations


def sincronizar(apps, schema_editor):
    """Actualiza el árbol y el diccionario de nombres (sinónimos). Crea lo que falte y pone al día
    nombre, zona y palabras de lo que ya existía. No borra nada: las órdenes ya guardadas siguen igual."""
    from taller.partes_data import ZONAS
    Parte = apps.get_model('taller', 'ParteMoto')
    for i, (cod, nombre, frases, hijos) in enumerate(ZONAS):
        zona, _ = Parte.objects.update_or_create(codigo=cod, defaults={'nombre': nombre, 'palabras_clave': frases, 'orden': i, 'padre': None})
        for j, (hcod, hnombre, hpal, hprod) in enumerate(hijos):
            Parte.objects.update_or_create(codigo=hcod, defaults={
                'nombre': hnombre, 'padre': zona, 'palabras_clave': hpal, 'palabras_producto': hprod, 'orden': j})


class Migration(migrations.Migration):

    dependencies = [('taller', '0020_partes_iniciales')]

    operations = [migrations.RunPython(sincronizar, migrations.RunPython.noop)]
