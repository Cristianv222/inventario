"""Egresos de caja desde el POS: cada salida queda a nombre del vendedor y resta de la caja diaria."""
import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from taller.consumos import ConsumoError, anotar_consumo, anular_consumo_obj
from taller.models import AdelantoTecnico, Tecnico
from .models import EgresoCaja

MONTO_MAX = Decimal('5000')


def _es_admin(u):
    return u.is_staff or u.is_superuser


def _json(request):
    try:
        return json.loads(request.body or '{}')
    except ValueError:
        return {}


def _dec(v):
    try:
        return Decimal(str(v).replace(',', '.')).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        return Decimal('0')


def refrescar_cierre(fecha):
    """Si el día de caja sigue abierto, recalcula sus totales para que el egreso se refleje al instante."""
    try:
        from reportes.models import CierreDiario
        c = CierreDiario.objects.filter(fecha=fecha).first()
        if c and c.estado == 'ABIERTO':
            c.calcular_totales()
            c.save()
    except Exception:       # la caja no debe impedir registrar el egreso
        pass


def _caja_cerrada(fecha):
    from reportes.models import CierreDiario
    return CierreDiario.objects.filter(fecha=fecha, estado__in=['CERRADO', 'REVISADO']).exists()


def _ser(e):
    return {
        'id': e.id, 'hora': timezone.localtime(e.fecha_hora).strftime('%H:%M'), 'fecha': e.fecha.strftime('%d/%m/%Y'),
        'vendedor': e.usuario.get_full_name() or str(e.usuario), 'tipo': e.tipo, 'tipo_txt': e.get_tipo_display(),
        'concepto': e.concepto, 'monto': float(e.monto), 'tecnico': e.tecnico.get_nombre_completo() if e.tecnico_id else '',
        'afecta_caja': e.afecta_caja, 'anulado': e.estado == EgresoCaja.ANULADO, 'motivo_anulacion': e.motivo_anulacion,
    }


@login_required
@require_GET
def api_egresos_hoy(request):
    """El vendedor ve los suyos de hoy; el administrador ve los de todos."""
    hoy = timezone.localdate()
    qs = EgresoCaja.objects.filter(fecha=hoy).select_related('usuario', 'tecnico')
    admin = _es_admin(request.user)
    if not admin:
        qs = qs.filter(usuario=request.user)
    items = [_ser(e) for e in qs]
    total = sum((Decimal(str(i['monto'])) for i in items if i['afecta_caja'] and not i['anulado']), Decimal('0'))
    return JsonResponse({'success': True, 'egresos': items, 'total_caja': float(total), 'es_admin': admin,
                         'caja_cerrada': _caja_cerrada(hoy)})


@login_required
@require_POST
def api_egreso_crear(request):
    d = _json(request)
    tipo = d.get('tipo')
    if tipo not in dict(EgresoCaja.TIPOS):
        return JsonResponse({'success': False, 'message': 'Elige el tipo de egreso.'}, status=400)
    hoy = timezone.localdate()
    if _caja_cerrada(hoy):
        return JsonResponse({'success': False, 'message': 'La caja de hoy ya está cerrada. Pide que la reabran para registrar egresos.'}, status=400)
    concepto = (d.get('concepto') or '').strip()
    if len(concepto) < 3:
        return JsonResponse({'success': False, 'message': 'Escribe en qué se gastó o qué se sacó (mínimo 3 letras).'}, status=400)

    tecnico = None
    if tipo in (EgresoCaja.TALLER, EgresoCaja.PRODUCTO_TALLER):
        tecnico = Tecnico.objects.filter(pk=d.get('tecnico_id'), activo=True).first() if str(d.get('tecnico_id') or '').isdigit() else None
        if not tecnico:
            return JsonResponse({'success': False, 'message': 'Elige el técnico al que se le anota.'}, status=400)

    try:
        with transaction.atomic():
            if tipo == EgresoCaja.PRODUCTO_TALLER:
                consumo = anotar_consumo(tecnico, d.get('producto_id'), d.get('cantidad'), d.get('precio_unitario'),
                                         f'Sacado del local (POS): {concepto}', request.user)
                e = EgresoCaja.objects.create(fecha=hoy, usuario=request.user, tipo=tipo, concepto=concepto,
                                              monto=consumo.total, tecnico=tecnico, consumo=consumo)
            else:
                monto = _dec(d.get('monto'))
                if monto <= 0 or monto > MONTO_MAX:
                    return JsonResponse({'success': False, 'message': f'El monto debe estar entre $0.01 y ${MONTO_MAX}.'}, status=400)
                adelanto = None
                if tipo == EgresoCaja.TALLER:
                    adelanto = AdelantoTecnico.objects.create(
                        tecnico=tecnico, monto=monto, descripcion=f'Sacado de caja (POS): {concepto}'[:255],
                        usuario_registro=request.user)
                e = EgresoCaja.objects.create(fecha=hoy, usuario=request.user, tipo=tipo, concepto=concepto,
                                              monto=monto, tecnico=tecnico, adelanto=adelanto)
    except ConsumoError as ex:
        return JsonResponse({'success': False, 'message': str(ex)}, status=400)

    refrescar_cierre(hoy)
    aviso = f' Quedó anotado a {tecnico.nombres} y se descuenta en su próxima liquidación.' if tecnico else ''
    return JsonResponse({'success': True, 'message': f'Egreso registrado.{aviso}', 'egreso': _ser(e)})


@login_required
@require_POST
def api_egreso_anular(request, egreso_id):
    if not _es_admin(request.user):
        return JsonResponse({'success': False, 'message': 'Solo un administrador puede anular un egreso.'}, status=403)
    d = _json(request)
    motivo = (d.get('motivo') or '').strip()
    if len(motivo) < 3:
        return JsonResponse({'success': False, 'message': 'Escribe el motivo de la anulación.'}, status=400)
    try:
        with transaction.atomic():
            e = EgresoCaja.objects.select_for_update().filter(pk=egreso_id).first()
            if not e:
                return JsonResponse({'success': False, 'message': 'Egreso no encontrado.'}, status=404)
            if e.estado == EgresoCaja.ANULADO:
                return JsonResponse({'success': False, 'message': 'Ese egreso ya está anulado.'}, status=400)
            if _caja_cerrada(e.fecha):
                return JsonResponse({'success': False, 'message': 'La caja de ese día está cerrada; reábrela primero.'}, status=400)
            if e.adelanto_id:
                a = e.adelanto
                if a.abonado > 0 or a.liquidado:
                    return JsonResponse({'success': False, 'message': 'No se puede anular: ya se descontó al técnico en una liquidación.'}, status=400)
                e.adelanto = None
                e.save(update_fields=['adelanto'])
                a.delete()
            if e.consumo_id:
                anular_consumo_obj(e.consumo_id, request.user)
            e.estado, e.anulado_por, e.anulado_en, e.motivo_anulacion = EgresoCaja.ANULADO, request.user, timezone.now(), motivo[:200]
            e.save()
    except ConsumoError as ex:
        return JsonResponse({'success': False, 'message': str(ex)}, status=400)
    refrescar_cierre(e.fecha)
    return JsonResponse({'success': True, 'message': 'Egreso anulado.'})
