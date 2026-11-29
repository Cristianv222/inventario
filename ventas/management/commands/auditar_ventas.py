"""Revisa que las ventas cuadren: cabecera = lineas, y XML del SRI = venta guardada.

Uso:
    python manage.py auditar_ventas                 # ventas de hoy
    python manage.py auditar_ventas --dias 7        # ultimos 7 dias
    python manage.py auditar_ventas --solo-problemas

Termina con codigo 1 si encuentra descuadres (sirve para automatizarlo).
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ventas.auditoria import problemas_venta, problemas_xml
from ventas.models import Venta


class Command(BaseCommand):
    help = 'Audita el cuadre de las ventas (cabecera, lineas y XML enviado al SRI).'

    def add_arguments(self, parser):
        parser.add_argument('--dias', type=int, default=0, help='0 = solo hoy, 7 = ultimos 7 dias, etc.')
        parser.add_argument('--solo-problemas', action='store_true', help='Muestra solo las ventas con descuadre.')

    def handle(self, *args, **opts):
        desde = timezone.localdate() - timedelta(days=opts['dias'])
        ventas = (Venta.objects.filter(estado='COMPLETADA', fecha_hora__date__gte=desde)
                  .select_related('usuario').order_by('fecha_hora'))
        total = 0
        con_problemas = 0
        for v in ventas:
            total += 1
            problemas = problemas_venta(v)
            estado_sri = '-'
            if hasattr(v, 'comprobante_electronico'):
                comp = v.comprobante_electronico
                estado_sri = f'{comp.estado}/amb{comp.ambiente}'
                problemas += problemas_xml(v, comp.xml_generado)
            hora = timezone.localtime(v.fecha_hora).strftime('%d/%m %H:%M')
            caj = v.usuario.usuario if v.usuario else '-'
            if problemas:
                con_problemas += 1
                self.stdout.write(self.style.ERROR(
                    f'{hora} | {v.numero_factura} | {caj} | total {v.total} | SRI {estado_sri} | DESCUADRE: ' + ' ; '.join(problemas)))
            elif not opts['solo_problemas']:
                self.stdout.write(f'{hora} | {v.numero_factura} | {caj} | total {v.total} | SRI {estado_sri} | OK')
        self.stdout.write('')
        self.stdout.write(f'Desde {desde}: {total} ventas revisadas, {con_problemas} con descuadre.')
        if con_problemas:
            raise SystemExit(1)
