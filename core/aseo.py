"""
Aseo del baño: sorteo justo y control de cumplimiento.

Reglas:
  * El ciclo son 2 semanas (lunes a sábado = 12 días). Con 4 personas son 3 días exactos para cada una.
  * Si los días no se dividen parejo (3, 5, 7 personas...), los días sobrantes se sortean solo entre
    quienes llevan MENOS turnos acumulados, así el reparto se compensa ciclo tras ciclo.
  * Una vez sorteado queda fijo: nadie lo repite ni lo edita.
  * Nadie limpia dos días seguidos y los sábados no se juntan en la misma persona.
"""
import random
from collections import Counter
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import AseoParticipante, AseoSorteo, AseoTurno

DIAS_CICLO = 14          # 2 semanas, de lunes a lunes
MAX_INTENTOS = 5000
_rng = random.SystemRandom()   # azar del sistema operativo: nadie puede predecirlo ni manipularlo


def lunes_de(d):
    return d - timedelta(days=d.weekday())


def dias_del_ciclo(lunes):
    """Lunes a sábado de dos semanas consecutivas (12 fechas)."""
    return [lunes + timedelta(days=s * 7 + i) for s in range(2) for i in range(6)]


def carga_de(participante):
    """Turnos que de verdad le 'pesan': los que limpió + los que le tocaron y no hizo."""
    u = participante.usuario_id
    hechos = AseoTurno.objects.filter(estado=AseoTurno.HECHO, hecho_por_id=u).count()
    fallados = AseoTurno.objects.filter(estado=AseoTurno.NO_HECHO, asignado_id=u).count()
    return participante.carga_inicial + hechos + fallados


# ---------------------------------------------------------------- algoritmo puro
def repartir_cupos(cargas, total_dias, rng=_rng):
    """cargas: {id: carga}. Devuelve {id: cupo}. Todos reciben total//n; los sobrantes van a los de menor carga."""
    ids = list(cargas)
    n = len(ids)
    base, extra = divmod(total_dias, n)
    cupos = {i: base for i in ids}
    if extra:
        # menor carga primero; empate roto al azar
        orden = sorted(ids, key=lambda i: (cargas[i], rng.random()))
        for i in orden[:extra]:
            cupos[i] += 1
    return cupos


def _violaciones(secuencia, fechas):
    v = 0
    for a, b in zip(secuencia, secuencia[1:]):
        if a == b:
            v += 10                               # dos días seguidos
    sabados = [p for p, f in zip(secuencia, fechas) if f.weekday() == 5]
    for p, c in Counter(sabados).items():
        if c > 1 and len(set(secuencia)) >= len(sabados):
            v += 3 * (c - 1)                      # sábados repetidos pudiendo evitarlo
    return v


def sortear(cargas, fechas, rng=_rng):
    """Devuelve (lista de ids por fecha, intentos)."""
    cupos = repartir_cupos(cargas, len(fechas), rng)
    bolsa = [i for i, c in cupos.items() for _ in range(c)]
    mejor, mejor_v = None, None
    for intento in range(1, MAX_INTENTOS + 1):
        rng.shuffle(bolsa)
        v = _violaciones(bolsa, fechas)
        if mejor is None or v < mejor_v:
            mejor, mejor_v = list(bolsa), v
        if v == 0:
            return mejor, intento
    return mejor, MAX_INTENTOS


# ---------------------------------------------------------------- operaciones
def participantes_activos():
    return AseoParticipante.objects.filter(activo=True, usuario__is_active=True).select_related('usuario')


def desde_sugerida(ahora=None):
    """Hoy si todavía es temprano; si ya es tarde, mañana (y el domingo salta al lunes)."""
    ahora = ahora or timezone.localtime()
    d = ahora.date() + (timedelta(days=1) if ahora.hour >= 14 else timedelta(0))
    return d + timedelta(days=1) if d.weekday() == 6 else d


def proximo_ciclo(hoy=None):
    """Primer lunes (hoy o posterior, o el de esta semana si aún no tiene sorteo) sin turnos asignados."""
    hoy = hoy or timezone.localdate()
    lunes = lunes_de(hoy)
    if hoy.weekday() == 6:          # domingo: el ciclo útil empieza mañana
        lunes += timedelta(days=1)
    while AseoTurno.objects.filter(fecha__range=(lunes, lunes + timedelta(days=DIAS_CICLO - 1))).exists():
        lunes += timedelta(days=DIAS_CICLO)
    return lunes


@transaction.atomic
def lanzar_sorteo(lunes, por, desde=None):
    parts = list(participantes_activos())
    if not parts:
        raise ValueError('Agrega al menos un participante antes de sortear.')
    if lunes.weekday() != 0:
        raise ValueError('El ciclo debe empezar un lunes.')
    completas = dias_del_ciclo(lunes)
    if AseoTurno.objects.filter(fecha__in=completas).exists():
        raise ValueError('Ese ciclo ya fue sorteado. Un sorteo no se puede repetir.')
    # Si el ciclo ya empezó (p. ej. hoy es martes), los días pasados no se sortean: nadie carga con ellos.
    desde = max(desde or timezone.localdate(), timezone.localdate())
    fechas = [f for f in completas if f >= desde]
    if not fechas:
        raise ValueError('Ese ciclo ya terminó.')

    cargas = {p.usuario_id: carga_de(p) for p in parts}
    secuencia, intentos = sortear(cargas, fechas)
    sorteo = AseoSorteo.objects.create(
        fecha_inicio=fechas[0], fecha_fin=fechas[-1], creado_por=por, intentos=intentos,
        participantes=[{'id': p.usuario_id, 'nombre': str(p.usuario), 'carga': cargas[p.usuario_id]} for p in parts])
    AseoTurno.objects.bulk_create([AseoTurno(sorteo=sorteo, fecha=f, asignado_id=uid) for f, uid in zip(fechas, secuencia)])
    return sorteo


@transaction.atomic
def agregar_participante(usuario):
    """Entra con la carga promedio del grupo: no debe nada del pasado ni arranca con ventaja."""
    activos = list(participantes_activos().exclude(usuario=usuario))
    cargas = [carga_de(p) for p in activos]
    base = round(sum(cargas) / len(cargas)) if cargas else 0
    obj, creado = AseoParticipante.objects.get_or_create(usuario=usuario, defaults={'carga_inicial': base})
    if not creado:
        # vuelve: se le cuenta lo que ya traía con el promedio actual para que no quede por debajo del grupo
        obj.activo = True
        obj.carga_inicial = max(obj.carga_inicial, base - (carga_de(obj) - obj.carga_inicial))
        obj.save(update_fields=['activo', 'carga_inicial'])
    return obj


@transaction.atomic
def quitar_participante(usuario):
    """Sale del sorteo; sus turnos futuros pendientes se re-sortean entre quienes quedan (los de menor carga primero)."""
    AseoParticipante.objects.filter(usuario=usuario).update(activo=False)
    restantes = list(participantes_activos())
    futuros = list(AseoTurno.objects.filter(asignado=usuario, estado=AseoTurno.PENDIENTE, fecha__gte=timezone.localdate()).order_by('fecha'))
    if not futuros or not restantes:
        return len(futuros)
    cargas = {p.usuario_id: carga_de(p) + AseoTurno.objects.filter(
        asignado_id=p.usuario_id, estado=AseoTurno.PENDIENTE, fecha__gte=timezone.localdate()).count() for p in restantes}
    for t in futuros:
        vecinos = set(AseoTurno.objects.filter(fecha__in=[t.fecha - timedelta(days=1), t.fecha + timedelta(days=1)])
                      .values_list('asignado_id', flat=True))
        libres = [i for i in cargas if i not in vecinos] or list(cargas)
        menor = min(cargas[i] for i in libres)
        elegido = _rng.choice([i for i in libres if cargas[i] == menor])
        t.asignado_id = elegido
        t.nota = f'Reasignado: {usuario} salió del sorteo'
        t.save(update_fields=['asignado', 'nota'])
        cargas[elegido] += 1
    return len(futuros)


def marcar_hecho(turno, quien, hecho=True, nota=''):
    turno.estado = AseoTurno.HECHO if hecho else AseoTurno.NO_HECHO
    turno.hecho_por = quien if hecho else None
    turno.hecho_en = timezone.now()
    if nota:
        turno.nota = nota[:200]
    turno.save()


def cerrar_vencidos(hoy=None):
    """Turnos de días anteriores que nadie marcó pasan a 'No se hizo' (cuentan como suyos)."""
    hoy = hoy or timezone.localdate()
    return AseoTurno.objects.filter(estado=AseoTurno.PENDIENTE, fecha__lt=hoy).update(estado=AseoTurno.NO_HECHO)


def puede_marcar(user):
    """Solo el vendedor (cualquier usuario que no sea técnico) y los administradores registran el aseo."""
    return user.is_staff or user.is_superuser or getattr(user, 'tecnico', None) is None


def resumen(user, hoy=None):
    """Datos para los widgets del dashboard y del panel del técnico. None si no hay nada que mostrar."""
    hoy = hoy or timezone.localdate()
    es_admin = user.is_staff or user.is_superuser
    if not es_admin and not AseoTurno.objects.exists():
        return None
    cerrar_vencidos(hoy)
    lunes = lunes_de(hoy)
    semana = list(AseoTurno.objects.filter(fecha__range=(lunes, lunes + timedelta(days=5))).select_related('asignado', 'hecho_por'))
    turno_hoy = next((t for t in semana if t.fecha == hoy), None)
    proximos = list(AseoTurno.objects.filter(fecha__gt=hoy).select_related('asignado')[:3])
    mio_pendiente = AseoTurno.objects.filter(asignado=user, fecha__gte=hoy, estado=AseoTurno.PENDIENTE).order_by('fecha').first()
    return {'hoy': hoy, 'turno_hoy': turno_hoy, 'semana': semana, 'proximos': proximos,
            'mio_pendiente': mio_pendiente, 'es_mi_turno_hoy': bool(turno_hoy and turno_hoy.asignado_id == user.pk),
            'es_admin': es_admin, 'puede_marcar': puede_marcar(user)}
