"""
Aseo del baño: sorteo justo y control de cumplimiento.

Reglas:
  * El ciclo son 2 semanas (lunes a viernes = 10 días). Con 5 personas son 2 días exactos; con 4 salen 3, 3, 2, 2 y se compensa.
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
    """Lunes a viernes de dos semanas consecutivas (10 fechas). Los sábados no hay aseo."""
    return [lunes + timedelta(days=s * 7 + i) for s in range(2) for i in range(5)]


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


def _construir(cupos, fechas, libres, rng):
    """Arma una secuencia al azar respetando los días en que alguien no asiste. None si se atora."""
    restantes = dict(cupos)
    seq = {}
    # primero los días con menos gente disponible (p. ej. los sábados), así no se quedan sin nadie
    orden = sorted(range(len(fechas)),
                   key=lambda k: (sum(1 for i in restantes if fechas[k].weekday() not in libres.get(i, ())), rng.random()))
    for k in orden:
        wd = fechas[k].weekday()
        disp = [i for i, c in restantes.items() if c > 0 and wd not in libres.get(i, ())]
        if not disp:
            return None
        elegido = rng.choice(disp)
        seq[k] = elegido
        restantes[elegido] -= 1
    return [seq[k] for k in range(len(fechas))]


def sortear(cargas, fechas, rng=_rng, libres=None):
    """Devuelve (lista de ids por fecha, intentos). libres: {id: {weekday, ...}} días en que esa persona no asiste."""
    libres = {i: set(d) for i, d in (libres or {}).items()}
    cupos = repartir_cupos(cargas, len(fechas), rng)
    mejor, mejor_v, intentos = None, None, 0
    for intentos in range(1, MAX_INTENTOS + 1):
        seq = _construir(cupos, fechas, libres, rng)
        if seq is None:
            continue
        v = _violaciones(seq, fechas)
        if mejor is None or v < mejor_v:
            mejor, mejor_v = seq, v
        if v == 0:
            return mejor, intentos
    if mejor is None:   # los cupos parejos son imposibles con esas ausencias: se relajan
        mejor = []
        usados = Counter()
        for f in fechas:
            disp = [i for i in cargas if f.weekday() not in libres.get(i, ())]
            if not disp:
                raise ValueError(f'Nadie puede el {f:%d/%m}: todos marcaron que no asisten ese día.')
            menor = min(usados[i] for i in disp)
            e = rng.choice([i for i in disp if usados[i] == menor])
            usados[e] += 1
            mejor.append(e)
    return mejor, intentos


# ---------------------------------------------------------------- operaciones
def participantes_activos():
    return AseoParticipante.objects.filter(activo=True, usuario__is_active=True).select_related('usuario')


def desde_sugerida(ahora=None):
    """Hoy si todavía es temprano; si ya es tarde, mañana (el fin de semana salta al lunes)."""
    ahora = ahora or timezone.localtime()
    d = ahora.date() + (timedelta(days=1) if ahora.hour >= 14 else timedelta(0))
    while d.weekday() >= 5:         # sábado y domingo no hay aseo
        d += timedelta(days=1)
    return d


def proximo_ciclo(hoy=None):
    """Primer lunes (hoy o posterior, o el de esta semana si aún no tiene sorteo) sin turnos asignados."""
    hoy = hoy or timezone.localdate()
    lunes = lunes_de(hoy)
    if hoy.weekday() >= 5:          # fin de semana: el ciclo útil empieza el lunes
        lunes += timedelta(days=7)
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
    libres = {p.usuario_id: p.dias_libres or [] for p in parts}
    secuencia, intentos = sortear(cargas, fechas, libres=libres)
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


def _reasignar(turnos, restantes, motivo):
    """Reparte esos turnos entre quienes quedan: menor carga primero, sin vecinos seguidos y respetando días libres."""
    hoy = timezone.localdate()
    libres = {p.usuario_id: set(p.dias_libres or []) for p in restantes}
    cargas = {p.usuario_id: carga_de(p) + AseoTurno.objects.filter(
        asignado_id=p.usuario_id, estado=AseoTurno.PENDIENTE, fecha__gte=hoy).count() for p in restantes}
    for t in turnos:
        vecinos = set(AseoTurno.objects.filter(fecha__in=[t.fecha - timedelta(days=1), t.fecha + timedelta(days=1)])
                      .values_list('asignado_id', flat=True))
        aptos = [i for i in cargas if t.fecha.weekday() not in libres[i]]
        if not aptos:
            continue
        libres_vec = [i for i in aptos if i not in vecinos] or aptos
        menor = min(cargas[i] for i in libres_vec)
        elegido = _rng.choice([i for i in libres_vec if cargas[i] == menor])
        t.asignado_id = elegido
        t.nota = motivo
        t.save(update_fields=['asignado', 'nota'])
        cargas[elegido] += 1


@transaction.atomic
def quitar_participante(usuario):
    """Sale del sorteo; sus turnos futuros pendientes se re-sortean entre quienes quedan."""
    AseoParticipante.objects.filter(usuario=usuario).update(activo=False)
    restantes = list(participantes_activos())
    futuros = list(AseoTurno.objects.filter(asignado=usuario, estado=AseoTurno.PENDIENTE, fecha__gte=timezone.localdate()).order_by('fecha'))
    if futuros and restantes:
        _reasignar(futuros, restantes, f'Reasignado: {usuario} salió del sorteo')
    return len(futuros)


@transaction.atomic
def guardar_dias_libres(usuario, dias):
    """Define los días en que no asiste; si ya tenía turnos pendientes en esos días, se pasan a otra persona."""
    dias = sorted({int(d) for d in dias if str(d).isdigit() and 0 <= int(d) <= 4})
    p = AseoParticipante.objects.get(usuario=usuario)
    p.dias_libres = dias
    p.save(update_fields=['dias_libres'])
    if not dias:
        return 0
    afectados = [t for t in AseoTurno.objects.filter(asignado=usuario, estado=AseoTurno.PENDIENTE, fecha__gte=timezone.localdate())
                 if t.fecha.weekday() in dias]
    otros = [x for x in participantes_activos() if x.usuario_id != usuario.pk]
    if afectados and otros:
        _reasignar(afectados, otros, f'Reasignado: {usuario} no asiste ese día')
    return len(afectados)


@transaction.atomic
def anular_sorteo(sorteo, por, motivo=''):
    """Borra los turnos de un sorteo para poder repetirlo. Solo si nadie ha registrado aseo todavía.
    El sorteo queda en el historial marcado como anulado (no se pierde el rastro)."""
    if sorteo.anulado:
        raise ValueError('Ese sorteo ya está anulado.')
    if sorteo.turnos.filter(estado=AseoTurno.HECHO).exists():
        raise ValueError('No se puede anular: ya hay aseos registrados en ese sorteo.')
    n = sorteo.turnos.count()
    sorteo.turnos.all().delete()
    sorteo.anulado, sorteo.anulado_por, sorteo.motivo_anulacion = True, por, (motivo or 'Anulado por el administrador')[:200]
    sorteo.save(update_fields=['anulado', 'anulado_por', 'motivo_anulacion'])
    return n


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
    return user.is_superuser or getattr(user, 'tecnico', None) is None


def resumen(user, hoy=None):
    """Datos para los widgets del dashboard y del panel del técnico. None si no hay nada que mostrar."""
    hoy = hoy or timezone.localdate()
    es_admin = user.is_superuser
    if not es_admin and not AseoTurno.objects.exists():
        return None
    cerrar_vencidos(hoy)
    lunes = lunes_de(hoy)
    semana = list(AseoTurno.objects.filter(fecha__range=(lunes, lunes + timedelta(days=4))).select_related('asignado', 'hecho_por'))
    turno_hoy = next((t for t in semana if t.fecha == hoy), None)
    proximos = list(AseoTurno.objects.filter(fecha__gt=hoy).select_related('asignado')[:3])
    mio_pendiente = AseoTurno.objects.filter(asignado=user, fecha__gte=hoy, estado=AseoTurno.PENDIENTE).order_by('fecha').first()
    return {'hoy': hoy, 'turno_hoy': turno_hoy, 'semana': semana, 'proximos': proximos,
            'mio_pendiente': mio_pendiente, 'es_mi_turno_hoy': bool(turno_hoy and turno_hoy.asignado_id == user.pk),
            'es_admin': es_admin, 'puede_marcar': puede_marcar(user)}
