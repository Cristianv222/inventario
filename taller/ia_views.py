"""Endpoints JSON para la moto con partes y la ayuda de IA en la orden de trabajo."""
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from . import ia_partes


def _anio(v):
    try:
        v = int(v)
        return v if 1960 <= v <= 2100 else None
    except (TypeError, ValueError):
        return None


@login_required
@require_GET
def api_arbol_partes(request):
    return JsonResponse({'zonas': ia_partes.arbol_partes()})


@login_required
@require_POST
def api_sugerir_partes(request):
    try:
        d = json.loads(request.body or '{}')
    except ValueError:
        d = {}
    res = ia_partes.sugerir_partes(d.get('texto', ''), d.get('marca', ''), d.get('modelo', ''))
    return JsonResponse({'success': True, **res})


@login_required
@require_GET
def api_repuestos_parte(request):
    g = request.GET
    filas = ia_partes.repuestos_para_parte(g.get('parte', ''), g.get('marca', ''), g.get('modelo', ''), _anio(g.get('anio')))
    return JsonResponse({'success': True, 'repuestos': filas})


@login_required
@require_GET
def api_alternativas(request):
    g = request.GET
    filas = ia_partes.alternativas(g.get('producto'), g.get('marca', ''), g.get('modelo', ''), _anio(g.get('anio')))
    return JsonResponse({'success': True, 'alternativas': filas})
