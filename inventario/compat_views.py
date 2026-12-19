"""Compatibilidad de repuestos con motos (a qué motos le queda cada producto)."""
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from .models import CompatibilidadProducto, Producto


def _anio(v):
    try:
        v = int(v)
        return v if 1960 <= v <= 2100 else None
    except (TypeError, ValueError):
        return None


def _fila(c):
    return {'id': c.id, 'marca': c.marca_moto, 'modelo': c.modelo_moto, 'anio_desde': c.anio_desde,
            'anio_hasta': c.anio_hasta, 'nota': c.nota, 'confirmado': c.confirmado, 'origen': c.origen}


def _body(request):
    try:
        return json.loads(request.body or '{}')
    except ValueError:
        return {}


@login_required
@require_GET
def api_compat_listar(request, producto_id):
    p = get_object_or_404(Producto, pk=producto_id)
    return JsonResponse({'success': True, 'codigo_fabricante': p.codigo_fabricante,
                         'compat': [_fila(c) for c in p.compatibilidades.all()]})


@login_required
@require_POST
def api_compat_agregar(request, producto_id):
    p = get_object_or_404(Producto, pk=producto_id)
    d = _body(request)
    marca = str(d.get('marca', '')).strip().upper()[:60]
    if not marca:
        return JsonResponse({'success': False, 'message': 'Escribe la marca de la moto.'})
    modelo = str(d.get('modelo', '')).strip().upper()[:80]
    desde, hasta = _anio(d.get('anio_desde')), _anio(d.get('anio_hasta'))
    if desde and hasta and desde > hasta:
        return JsonResponse({'success': False, 'message': 'El año inicial no puede ser mayor que el final.'})
    c, creada = CompatibilidadProducto.objects.get_or_create(
        producto=p, marca_moto=marca, modelo_moto=modelo, anio_desde=desde, anio_hasta=hasta,
        defaults={'nota': str(d.get('nota', ''))[:200], 'confirmado': bool(d.get('confirmado', True)),
                  'origen': 'IA' if d.get('origen') == 'IA' else 'MANUAL'})
    return JsonResponse({'success': True, 'creada': creada, 'fila': _fila(c)})


@login_required
@require_POST
def api_compat_confirmar(request, compat_id):
    c = get_object_or_404(CompatibilidadProducto, pk=compat_id)
    c.confirmado = not c.confirmado
    c.save(update_fields=['confirmado'])
    return JsonResponse({'success': True, 'fila': _fila(c)})


@login_required
@require_POST
def api_compat_eliminar(request, compat_id):
    get_object_or_404(CompatibilidadProducto, pk=compat_id).delete()
    return JsonResponse({'success': True})


@login_required
@require_POST
def api_compat_codigo_fabricante(request, producto_id):
    p = get_object_or_404(Producto, pk=producto_id)
    p.codigo_fabricante = str(_body(request).get('codigo', '')).strip().upper()[:80]
    # update_fields: no se toca nada más del producto (ni imágenes ni código de barras)
    p.save(update_fields=['codigo_fabricante'])
    return JsonResponse({'success': True, 'codigo_fabricante': p.codigo_fabricante})


@login_required
@require_POST
def api_compat_sugerir_ia(request, producto_id):
    """La IA propone motos compatibles. No guarda nada: la persona elige cuáles aceptar."""
    from taller.ia_partes import sugerir_compatibilidad
    p = get_object_or_404(Producto.objects.select_related('marca'), pk=producto_id)
    res = sugerir_compatibilidad(p)
    if res is None:
        return JsonResponse({'success': False, 'message': 'La IA no está disponible (revisa la clave de Groq en Configuración) o no respondió.'})
    return JsonResponse({'success': True, 'sugerencias': res})
