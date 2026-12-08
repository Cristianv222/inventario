from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import aseo
from .models import AseoParticipante, AseoSorteo, AseoTurno


def _es_admin(u):
    return u.is_superuser          # solo el super administrador gestiona: sorteo, anular, participantes, días libres


@login_required
def aseo_panel(request):
    aseo.cerrar_vencidos()
    User = get_user_model()
    activos = list(aseo.participantes_activos())
    ids = {p.usuario_id for p in activos}
    hoy = timezone.localdate()
    # conteo por persona: lo que ha hecho vs lo que le tocó
    filas = []
    for p in activos:
        u = p.usuario_id
        filas.append({
            'p': p, 'carga': aseo.carga_de(p),
            'hechos': AseoTurno.objects.filter(hecho_por_id=u, estado=AseoTurno.HECHO).count(),
            'fallados': AseoTurno.objects.filter(asignado_id=u, estado=AseoTurno.NO_HECHO).count(),
            'proximo': AseoTurno.objects.filter(asignado_id=u, fecha__gte=hoy, estado=AseoTurno.PENDIENTE).order_by('fecha').first(),
        })
    proximo = aseo.proximo_ciclo(hoy)
    turnos = AseoTurno.objects.filter(fecha__gte=aseo.lunes_de(hoy) - timedelta(days=14)).select_related('asignado', 'hecho_por')
    return render(request, 'core/aseo.html', {
        'active_page': 'aseo', 'es_admin': _es_admin(request.user), 'puede_marcar': aseo.puede_marcar(request.user), 'hoy': hoy,
        'filas': filas, 'turnos': turnos, 'sorteos': AseoSorteo.objects.all()[:10],
        'candidatos': User.objects.filter(is_active=True).exclude(pk__in=ids).order_by('nombre', 'apellido') if _es_admin(request.user) else [],
        'dias_semana': [(0, 'Lun'), (1, 'Mar'), (2, 'Mié'), (3, 'Jue'), (4, 'Vie')], 'proximo_ciclo': proximo, 'desde_sugerida': aseo.desde_sugerida(), 'proximo_fin': proximo + timedelta(days=aseo.DIAS_CICLO - 3),
        'todos': aseo.participantes_activos().select_related('usuario'),
    })


def _solo_admin(request):
    if not _es_admin(request.user):
        messages.error(request, 'Solo un administrador puede hacer esto.')
        return False
    return True


@login_required
@require_POST
def aseo_agregar(request):
    if not _solo_admin(request):
        return redirect('core:aseo')
    ids = request.POST.getlist('usuarios')
    User = get_user_model()
    n = 0
    for u in User.objects.filter(pk__in=ids, is_active=True):
        aseo.agregar_participante(u)
        n += 1
    messages.success(request, f'{n} persona(s) agregada(s). Entran al próximo sorteo con la carga promedio del grupo.' if n else 'No se eligió a nadie.')
    return redirect('core:aseo')


@login_required
@require_POST
def aseo_quitar(request, usuario_id):
    if not _solo_admin(request):
        return redirect('core:aseo')
    u = get_object_or_404(get_user_model(), pk=usuario_id)
    n = aseo.quitar_participante(u)
    messages.success(request, f'{u} salió del sorteo.' + (f' Sus {n} turno(s) pendientes se re-sortearon entre los demás.' if n else ''))
    return redirect('core:aseo')


@login_required
@require_POST
def aseo_sortear(request):
    if not _solo_admin(request):
        return redirect('core:aseo')
    try:
        try:
            desde = date.fromisoformat(request.POST.get('desde', ''))
        except ValueError:
            desde = None
        if desde and desde.weekday() >= 5:
            raise ValueError('Sábado y domingo no hay aseo; elige un día de lunes a viernes.')
        s = aseo.lanzar_sorteo(aseo.proximo_ciclo(desde or timezone.localdate()), request.user, desde)
        messages.success(request, f'Sorteo realizado: {s}. Ya no se puede modificar.')
    except ValueError as e:
        messages.error(request, str(e))
    return redirect('core:aseo')


@login_required
@require_POST
def aseo_marcar(request, turno_id):
    t = get_object_or_404(AseoTurno, pk=turno_id)
    accion = request.POST.get('accion', 'hecho')
    if not aseo.puede_marcar(request.user):
        messages.error(request, 'Solo el vendedor o un administrador registra el aseo.')
    elif t.fecha > timezone.localdate():
        messages.error(request, 'Ese día todavía no llega.')
    elif accion == 'no_hecho':
        aseo.marcar_hecho(t, None, hecho=False, nota=request.POST.get('nota', ''))
        messages.success(request, 'Marcado como no hecho; le cuenta a quien le tocaba.')
    else:
        quien = t.asignado
        cubre = request.POST.get('cubrio')
        if cubre:
            quien = get_object_or_404(get_user_model(), pk=cubre)
        aseo.marcar_hecho(t, quien, nota=request.POST.get('nota', '') or ('' if quien.pk == t.asignado_id else f'Lo cubrió {quien}'))
        messages.success(request, '¡Aseo registrado!')
    return redirect(request.POST.get('next') or 'core:aseo')


@login_required
@require_POST
def aseo_dias(request, usuario_id):
    if not _solo_admin(request):
        return redirect('core:aseo')
    u = get_object_or_404(get_user_model(), pk=usuario_id)
    if not AseoParticipante.objects.filter(usuario=u).exists():
        messages.error(request, 'Esa persona no está en el sorteo.')
        return redirect('core:aseo')
    n = aseo.guardar_dias_libres(u, request.POST.getlist('dias'))
    messages.success(request, f'Días que no asiste {u}: guardado.' + (f' {n} turno(s) pendientes se pasaron a otra persona.' if n else ''))
    return redirect('core:aseo')


@login_required
@require_POST
def aseo_anular(request, sorteo_id):
    if not _solo_admin(request):
        return redirect('core:aseo')
    s = get_object_or_404(AseoSorteo, pk=sorteo_id)
    try:
        n = aseo.anular_sorteo(s, request.user, request.POST.get('motivo', ''))
        messages.success(request, f'Sorteo anulado ({n} turnos borrados). Ya puedes sortear de nuevo.')
    except ValueError as e:
        messages.error(request, str(e))
    return redirect('core:aseo')
