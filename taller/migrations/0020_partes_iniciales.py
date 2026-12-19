from django.db import migrations


def cargar(apps, schema_editor):
    """Carga el árbol de partes solo si no existe (no pisa lo que ya editaste)."""
    from taller.partes_data import ZONAS
    Parte = apps.get_model('taller', 'ParteMoto')
    for i, (cod, nombre, palabras, hijos) in enumerate(ZONAS):
        zona, _ = Parte.objects.get_or_create(codigo=cod, defaults={'nombre': nombre, 'palabras_clave': palabras, 'orden': i})
        for j, (hcod, hnombre, hpal, hprod) in enumerate(hijos):
            Parte.objects.get_or_create(codigo=hcod, defaults={'nombre': hnombre, 'padre': zona, 'palabras_clave': hpal,
                                                               'palabras_producto': hprod, 'orden': j})


class Migration(migrations.Migration):

    dependencies = [('taller', '0019_partemoto')]

    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
