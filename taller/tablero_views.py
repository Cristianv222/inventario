"""Tablero para ordenar a mano las órdenes abiertas (arrastrar y soltar)."""
import json

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import OrdenTrabajo

ESTADOS_ABIERTOS = ['PENDIENTE', 'EN_PROCESO', 'ESPERANDO_REPUESTOS', 'ESPERANDO_APROBACION']


def puede_ordenar(user):
    """Lo ordena quien administra el taller o atiende en mostrador; los técnicos solo lo ven."""
    return user.is_superuser or user.is_staff or getattr(user, 'tecnico', None) is None


def abiertas_ordenadas():
    """Órdenes abiertas: primero las nuevas sin colocar (arriba), luego tu orden manual."""
    return (OrdenTrabajo.objects.filter(estado__in=ESTADOS_ABIERTOS)
            .select_related('cliente', 'tecnico_principal')
            .order_by(F('posicion_manual').asc(nulls_first=True), '-fecha_ingreso'))


@login_required
def tablero_ordenes(request):
    ordenes = list(abiertas_ordenadas())
    ahora = timezone.now()
    for o in ordenes:
        o.dias_espera = (ahora - o.fecha_ingreso).days
    return render(request, 'taller/tablero_ordenes.html', {
        'ordenes': ordenes, 'puede_ordenar': puede_ordenar(request.user),
        'cuenta': {e: sum(1 for o in ordenes if o.estado == e) for e in ESTADOS_ABIERTOS},
    })


@login_required
@require_POST
def reordenar_ordenes(request):
    if not puede_ordenar(request.user):
        return JsonResponse({'success': False, 'message': 'No tienes permiso para reordenar.'}, status=403)
    try:
        ids = [int(x) for x in json.loads(request.body or '{}').get('ids', [])]
    except (ValueError, TypeError):
        return JsonResponse({'success': False, 'message': 'Datos inválidos.'}, status=400)
    if not ids or len(ids) != len(set(ids)):
        return JsonResponse({'success': False, 'message': 'Lista de órdenes inválida.'}, status=400)
    validos = set(OrdenTrabajo.objects.filter(pk__in=ids, estado__in=ESTADOS_ABIERTOS).values_list('pk', flat=True))
    with transaction.atomic():
        for pos, oid in enumerate(ids, start=1):
            if oid in validos:
                OrdenTrabajo.objects.filter(pk=oid).update(posicion_manual=pos)
    return JsonResponse({'success': True, 'guardadas': len(validos)})
