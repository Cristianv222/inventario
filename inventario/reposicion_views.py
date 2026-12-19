"""Reposición: lista de productos que hay que pedir al proveedor, agrupada por marca."""
import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Marca, Producto, SolicitudReposicion

ABIERTOS = ('PENDIENTE', 'PEDIDO')


def _dec(v, defecto=None):
    try:
        d = Decimal(str(v).replace(',', '.'))
        return d if d >= 0 else defecto
    except (InvalidOperation, ValueError, TypeError):
        return defecto


def _body(request):
    try:
        return json.loads(request.body or '{}')
    except ValueError:
        return {}


@login_required
def lista_reposicion(request):
    estado = request.GET.get('estado', 'abiertos')
    qs = SolicitudReposicion.objects.select_related('marca', 'producto', 'solicitado_por')
    if estado == 'abiertos':
        qs = qs.filter(estado__in=ABIERTOS)
    elif estado in dict(SolicitudReposicion.ESTADO_CHOICES):
        qs = qs.filter(estado=estado)
    grupos = {}
    for s in qs:
        grupos.setdefault(s.nombre_marca, []).append(s)
    return render(request, 'inventario/reposicion_lista.html', {
        'active_page': 'inventario',
        'grupos': sorted(grupos.items(), key=lambda kv: kv[0]),
        'estado': estado,
        'total': sum(len(v) for v in grupos.values()),
        'pendientes': SolicitudReposicion.objects.filter(estado='PENDIENTE').count(),
        'pedidos': SolicitudReposicion.objects.filter(estado='PEDIDO').count(),
        'estados': SolicitudReposicion.ESTADO_CHOICES,
    })


@login_required
@require_GET
def api_reposicion_buscar(request):
    q = request.GET.get('q', '').strip()
    if len(q) < 2:
        return JsonResponse({'productos': []})
    ps = (Producto.objects.filter(activo=True)
          .filter(Q(nombre__icontains=q) | Q(codigo_unico__icontains=q))
          .select_related('marca')[:15])
    return JsonResponse({'productos': [
        {'id': p.id, 'nombre': p.nombre, 'codigo': p.codigo_unico, 'marca': p.marca.nombre if p.marca_id else '',
         'marca_id': p.marca_id, 'stock': float(p.stock_actual)} for p in ps]})


@login_required
@require_GET
def api_reposicion_marcas(request):
    return JsonResponse({'marcas': list(Marca.objects.order_by('nombre').values('id', 'nombre'))})


@login_required
@require_POST
def api_reposicion_crear(request):
    """Recepción avisa que algo se acaba: producto, marca y stock actual. Cuánto pedir lo decide otra persona."""
    d = _body(request)
    producto = Producto.objects.select_related('marca').filter(pk=d.get('producto_id')).first() if d.get('producto_id') else None
    nombre = (producto.nombre if producto else str(d.get('nombre', '')).strip())[:200]
    if not nombre:
        return JsonResponse({'success': False, 'message': 'Indica qué producto hay que pedir.'})
    marca = producto.marca if producto and producto.marca_id else Marca.objects.filter(pk=d.get('marca_id')).first()
    marca_texto = '' if marca else str(d.get('marca_texto', '')).strip()[:80]
    if not marca and not marca_texto:
        return JsonResponse({'success': False, 'message': 'Indica la marca del producto, para saber a quién pedírselo.'})
    stock = _dec(d.get('stock'), None)
    if stock is None:
        return JsonResponse({'success': False, 'message': 'Indica el stock actual (cuántos quedan). Si no queda ninguno, pon 0.'})
    nota = str(d.get('nota', '')).strip()[:250]
    orden = str(d.get('orden', '')).strip()[:30]

    # Si ya hay una solicitud pendiente del mismo producto, solo se actualiza (no se duplica)
    if producto:
        existente = SolicitudReposicion.objects.filter(producto=producto, estado='PENDIENTE').first()
    else:
        existente = SolicitudReposicion.objects.filter(producto__isnull=True, nombre_producto__iexact=nombre, estado='PENDIENTE').first()
    if existente:
        existente.stock_reportado = stock
        if d.get('urgente'):
            existente.urgente = True
        extra = ' | '.join(x for x in [nota, ('Orden ' + orden) if orden else ''] if x)
        if extra and extra not in existente.nota:
            existente.nota = (existente.nota + ' | ' + extra if existente.nota else extra)[:250]
        existente.save()
        return JsonResponse({'success': True, 'sumada': True, 'id': existente.id,
                             'message': 'Ya estaba en la lista de pedidos: se actualizó el stock.'})
    s = SolicitudReposicion.objects.create(
        producto=producto, nombre_producto=nombre, marca=marca, marca_texto=marca_texto,
        stock_reportado=stock, cantidad=1, nota=nota, urgente=bool(d.get('urgente')), orden_numero=orden,
        solicitado_por=request.user)
    return JsonResponse({'success': True, 'sumada': False, 'id': s.id, 'message': 'Agregado a la lista de pedidos.'})


@login_required
@require_POST
def api_reposicion_estado(request):
    d = _body(request)
    estado = d.get('estado')
    if estado not in dict(SolicitudReposicion.ESTADO_CHOICES):
        return JsonResponse({'success': False, 'message': 'Estado inválido.'})
    ids = [int(i) for i in d.get('ids', []) if str(i).isdigit()]
    ahora = timezone.now()
    n = 0
    for s in SolicitudReposicion.objects.filter(pk__in=ids):
        s.estado = estado
        if estado == 'PEDIDO':
            s.fecha_pedido = ahora
        elif estado == 'RECIBIDO':
            s.fecha_recibido = ahora
        s.save()
        n += 1
    return JsonResponse({'success': True, 'actualizadas': n})
