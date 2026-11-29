"""Pantalla de Admin: Auditoría de ventas (cuadre guardado / SRI / desfase histórico de IVA)."""
import csv
from datetime import datetime, timedelta
from decimal import Decimal

from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from usuarios.decorators import admin_requerido

from .auditoria import estimar_desfase_iva, problemas_venta, problemas_xml
from .models import Venta

MAX_DIAS = 62          # para que la pantalla siga siendo rápida
MAX_FILAS = 500
ESTADOS_SRI_MALOS = ('ERROR', 'RECHAZADO', 'DEVUELTO')


def _fecha(valor, defecto):
    try:
        return datetime.strptime(valor, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return defecto


def _comprobante(venta):
    try:
        return venta.comprobante_electronico
    except Exception:
        return None


@admin_requerido
def auditoria_ventas(request):
    hoy = timezone.localdate()
    hasta = _fecha(request.GET.get('hasta'), hoy)
    desde = _fecha(request.GET.get('desde'), hasta - timedelta(days=6))
    if desde > hasta:
        desde, hasta = hasta, desde
    aviso = ''
    if (hasta - desde).days > MAX_DIAS:
        desde = hasta - timedelta(days=MAX_DIAS)
        aviso = f'El rango máximo es de {MAX_DIAS} días; se ajustó la fecha de inicio.'

    # Sin filtros enviados (primera vez): mostrar solo las ventas con problemas
    solo_problemas = (request.GET.get('solo_problemas') == '1') if 'desde' in request.GET else True

    ventas = (Venta.objects
              .filter(estado='COMPLETADA', fecha_hora__date__gte=desde, fecha_hora__date__lte=hasta)
              .select_related('usuario', 'cliente', 'comprobante_electronico')
              .prefetch_related('detalleventa_set__producto')
              .order_by('-fecha_hora'))

    filas = []
    k = {'revisadas': 0, 'descuadre': 0, 'desfase': 0, 'sri_malo': 0, 'sin_factura': 0, 'total_desfase': Decimal('0')}
    for v in ventas:
        k['revisadas'] += 1
        comp = _comprobante(v)
        p_venta = problemas_venta(v)
        p_xml = problemas_xml(v, comp.xml_generado) if comp else []
        dif, productos = estimar_desfase_iva(v)

        if p_venta or p_xml:
            k['descuadre'] += 1
        if dif > 0:
            k['desfase'] += 1
            k['total_desfase'] += dif
        if comp is None:
            k['sin_factura'] += 1
        elif comp.estado in ESTADOS_SRI_MALOS:
            k['sri_malo'] += 1

        tiene_problema = bool(p_venta or p_xml or dif > 0)
        if solo_problemas and not tiene_problema:
            continue
        filas.append({
            'venta': v,
            'hora': timezone.localtime(v.fecha_hora),
            'cajero': v.usuario.usuario if v.usuario else '-',
            'cliente': v.cliente.get_nombre_completo() if v.cliente else 'CONSUMIDOR FINAL',
            'comp': comp,
            'sri_estado': comp.estado if comp else 'SIN FACTURA',
            'sri_ambiente': ('Producción' if comp.ambiente == 2 else 'Pruebas') if comp else '-',
            'problemas_venta': p_venta,
            'problemas_xml': p_xml,
            'desfase': dif,
            'productos_desfase': productos,
            'tiene_problema': tiene_problema,
        })

    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="auditoria_ventas_{desde}_{hasta}.csv"'
        resp.write('\ufeff')   # para que Excel respete los acentos
        w = csv.writer(resp, delimiter=';')
        w.writerow(['fecha', 'hora', 'factura', 'cajero', 'cliente', 'total_guardado', 'estado_sri', 'ambiente_sri',
                    'clave_acceso', 'desfase_iva_estimado', 'productos_con_desfase', 'descuadres'])
        for f in filas:
            v = f['venta']
            w.writerow([f['hora'].strftime('%d/%m/%Y'), f['hora'].strftime('%H:%M'), v.numero_factura, f['cajero'],
                        f['cliente'], v.total, f['sri_estado'], f['sri_ambiente'],
                        (f['comp'].clave_acceso if f['comp'] else '') or '', f['desfase'],
                        ' / '.join(f['productos_desfase']), ' | '.join(f['problemas_venta'] + f['problemas_xml'])])
        return resp

    return render(request, 'ventas/auditoria_ventas.html', {
        'active_page': 'admin',
        'desde': desde, 'hasta': hasta, 'solo_problemas': solo_problemas, 'aviso': aviso,
        'k': k, 'filas': filas[:MAX_FILAS], 'recortado': len(filas) > MAX_FILAS, 'max_filas': MAX_FILAS,
    })
