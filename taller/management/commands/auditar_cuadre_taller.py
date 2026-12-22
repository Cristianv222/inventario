from datetime import datetime
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import Sum
from django.utils import timezone

from taller.models import OrdenTrabajo, ServicioOrden


class Command(BaseCommand):
    help = ('Cuadra el taller: por cada orden completada/entregada en el rango compara el total guardado contra '
            'servicios + repuestos reales, y muestra quién se lleva la mano de obra. --arreglar corrige los totales.')

    def add_arguments(self, parser):
        parser.add_argument('--desde', help='AAAA-MM-DD (por defecto hoy)')
        parser.add_argument('--hasta', help='AAAA-MM-DD (por defecto hoy)')
        parser.add_argument('--arreglar', action='store_true', help='Recalcula los totales guardados que no cuadran')

    def handle(self, *a, **o):
        hoy = timezone.localdate()
        f = lambda s: datetime.strptime(s, '%Y-%m-%d').date() if s else hoy
        desde, hasta = f(o['desde']), f(o['hasta'])
        ordenes = OrdenTrabajo.objects.filter(estado__in=['COMPLETADO', 'ENTREGADO'],
                                              fecha_completado__date__range=[desde, hasta]).order_by('fecha_completado')
        D = Decimal
        tot_guardado = tot_real = tot_mo_tec = tot_mo_sin = tot_rep = D('0')
        malas = 0
        self.stdout.write(f'Órdenes completadas {desde} a {hasta}: {ordenes.count()}\n')
        for ot in ordenes:
            mo = ot.servicios.aggregate(t=Sum('precio_servicio'))['t'] or D('0')
            rep = ot.repuestos_utilizados.aggregate(t=Sum('subtotal'))['t'] or D('0')
            mo_tec = ot.servicios.filter(tecnico_asignado__isnull=False).aggregate(t=Sum('precio_servicio'))['t'] or D('0')
            real = mo + rep
            marca = ''
            if abs(real - (ot.precio_total or D('0'))) > D('0.009'):
                malas += 1
                marca = f'  <-- NO CUADRA (guardado {ot.precio_total})'
                if o['arreglar']:
                    ot.actualizar_precios()
                    marca += ' [corregida]'
            sin_t = mo - mo_tec
            self.stdout.write(f'{ot.numero_orden}: mano de obra {mo} (con técnico {mo_tec}, sin técnico {sin_t}) + repuestos {rep} = {real}{marca}')
            tot_guardado += ot.precio_total or D('0'); tot_real += real
            tot_mo_tec += mo_tec; tot_mo_sin += sin_t; tot_rep += rep
        self.stdout.write('\n--- TOTALES ---')
        self.stdout.write(f'Total guardado en las órdenes (lo que usa el dashboard): {tot_guardado}')
        self.stdout.write(f'Total real (servicios + repuestos):                      {tot_real}')
        self.stdout.write(f'  mano de obra con técnico (lo que ven los técnicos):    {tot_mo_tec}')
        self.stdout.write(f'  mano de obra SIN técnico:                              {tot_mo_sin}')
        self.stdout.write(f'  repuestos:                                             {tot_rep}')
        self.stdout.write(f'Órdenes con total guardado incorrecto: {malas}')
