"""API de las notas de venta ("burbujas" del POS)."""
import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET

from clientes.models import Cliente
from .models import NotaVenta

MAX_LINEAS = 200


def _num(v, default=0.0):
    try:
        return float(Decimal(str(v)))
    except (InvalidOperation, TypeError, ValueError):
        return default


def _limpiar_lineas(lineas):
    """Deja solo los datos que el POS necesita para armar el carrito (nada de HTML ni claves extra)."""
    limpias = []
    for l in (lineas or [])[:MAX_LINEAS]:
        if not isinstance(l, dict) or l.get('type') not in ('product', 'service'):
            continue
        try:
            cantidad = max(1, min(999, int(l.get('quantity') or 1)))
        except (TypeError, ValueError):
            cantidad = 1
        limpias.append({
            'type': l['type'],
            'id': l.get('id'),
            'code': str(l.get('code') or '')[:60],
            'name': str(l.get('name') or '')[:200],
            'price': round(_num(l.get('price')), 4),
            'quantity': cantidad,
            'incluye_iva': bool(l.get('incluye_iva')) if l.get('incluye_iva') is not None else None,
            'es_personalizable': bool(l.get('es_personalizable')),
            'es_editable': bool(l.get('es_editable')),
            'category': str(l.get('category') or '')[:80],
            'technician_id': l.get('technician_id'),
            'technician_name': str(l.get('technician_name') or '')[:120] or None,
        })
    return limpias


def _resumen(n):
    return {
        'id': n.id,
        'nombre': n.nombre_corto,
        'estado': n.estado,
        'items': n.cantidad_items,
        'total': float(n.total_referencial),
        'cliente': n.cliente_nombre,
        'usuario': (getattr(n.usuario, 'nombre', '') or str(n.usuario or '')) if n.usuario_id else '',
        'actualizado': n.actualizado_en.isoformat(),
    }


def _detalle(n):
    d = _resumen(n)
    d.update({
        'titulo': n.titulo,
        'cliente_id': n.cliente_id,
        'cliente_identificacion': n.cliente_identificacion,
        'moto_marca': n.moto_marca,
        'moto_modelo': n.moto_modelo,
        'moto_color': n.moto_color,
        'lineas': n.lineas or [],
    })
    return d


def _json(request):
    try:
        return json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return {}


@login_required
@require_GET
def api_notas_lista(request):
    notas = (NotaVenta.objects.filter(estado__in=[NotaVenta.ESTADO_ABIERTA, NotaVenta.ESTADO_TRASLADADA])
             .select_related('usuario').order_by('creado_en'))
    return JsonResponse({'success': True, 'notas': [_resumen(n) for n in notas]})


@login_required
@require_POST
def api_nota_crear(request):
    nota = NotaVenta.objects.create(usuario=request.user)
    return JsonResponse({'success': True, 'nota': _detalle(nota)})


@login_required
@require_GET
def api_nota_detalle(request, nota_id):
    try:
        nota = NotaVenta.objects.select_related('usuario').get(pk=nota_id)
    except NotaVenta.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'La nota no existe.'}, status=404)
    return JsonResponse({'success': True, 'nota': _detalle(nota)})


@login_required
@require_POST
def api_nota_guardar(request, nota_id):
    try:
        nota = NotaVenta.objects.get(pk=nota_id)
    except NotaVenta.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'La nota no existe.'}, status=404)
    if nota.estado != NotaVenta.ESTADO_ABIERTA:
        return JsonResponse({'success': False, 'message': 'Esta nota ya no está abierta.'}, status=409)

    d = _json(request)
    if 'titulo' in d:
        nota.titulo = str(d.get('titulo') or '')[:120].strip()
    for campo, largo in (('moto_marca', 60), ('moto_modelo', 60), ('moto_color', 40), ('cliente_nombre', 200), ('cliente_identificacion', 30)):
        if campo in d:
            setattr(nota, campo, str(d.get(campo) or '')[:largo].strip())
    if 'cliente_id' in d:
        cid = d.get('cliente_id')
        nota.cliente = Cliente.objects.filter(pk=cid).first() if cid else None
        if not nota.cliente:
            nota.cliente_nombre = ''
            nota.cliente_identificacion = ''
    if 'lineas' in d:
        nota.lineas = _limpiar_lineas(d.get('lineas'))
    nota.save()
    return JsonResponse({'success': True, 'nota': _resumen(nota)})


@login_required
@require_POST
def api_nota_estado(request, nota_id):
    """Cambia el estado: TRASLADADA (se llevó al carrito), ABIERTA (reabrir) o DESCARTADA."""
    try:
        nota = NotaVenta.objects.get(pk=nota_id)
    except NotaVenta.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'La nota no existe.'}, status=404)
    nuevo = _json(request).get('estado')
    permitidos = {
        NotaVenta.ESTADO_ABIERTA: (NotaVenta.ESTADO_TRASLADADA,),
        NotaVenta.ESTADO_TRASLADADA: (NotaVenta.ESTADO_ABIERTA,),
    }
    if nuevo == NotaVenta.ESTADO_DESCARTADA and nota.estado in (NotaVenta.ESTADO_ABIERTA, NotaVenta.ESTADO_TRASLADADA):
        pass
    elif nuevo not in permitidos.get(nota.estado, ()):
        return JsonResponse({'success': False, 'message': 'Cambio de estado no permitido.'}, status=409)
    nota.estado = nuevo
    nota.save(update_fields=['estado', 'actualizado_en'])
    return JsonResponse({'success': True, 'nota': _resumen(nota)})
