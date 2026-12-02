"""Trabajos en taller: lo que el técnico ve de una orden en su panel (SOLO LECTURA, SIN PRECIOS).

El recepcionista elige en la orden qué técnicos la ven (campo `tecnicos_apoyo`). Los datos se
arman aquí, en el servidor, y NUNCA incluyen precios, subtotales, IVA ni totales: no es solo
ocultarlos en pantalla, simplemente no salen del servidor.
"""
from django.utils import timezone

from .models import OrdenTrabajo

# La orden aparece en el panel del técnico solo mientras está abierta.
ESTADOS_ABIERTOS = ['PENDIENTE', 'EN_PROCESO', 'ESPERANDO_REPUESTOS', 'ESPERANDO_APROBACION']

# Palabras que no pueden aparecer en las claves de lo que se envía al técnico (se usa en las pruebas).
CLAVES_PROHIBIDAS = ('precio', 'total', 'subtotal', 'iva', 'anticipo', 'saldo', 'costo', 'valor')


def ordenes_visibles(tecnico):
    """Órdenes abiertas que el recepcionista marcó para este técnico (solo los elegidos)."""
    return (OrdenTrabajo.objects
            .filter(tecnicos_apoyo=tecnico, estado__in=ESTADOS_ABIERTOS)
            .select_related('cliente', 'tecnico_principal')
            .prefetch_related('servicios__tipo_servicio', 'servicios__tecnico_asignado',
                              'repuestos_utilizados__producto')
            .order_by('-actualizado_en')
            .distinct())


def contar_trabajos(tecnico):
    return (OrdenTrabajo.objects
            .filter(tecnicos_apoyo=tecnico, estado__in=ESTADOS_ABIERTOS)
            .distinct().count())


def _fmt(dt, formato='%d/%m %H:%M'):
    return timezone.localtime(dt).strftime(formato) if dt else ''


def serializar_orden(o):
    """Datos de una orden para el técnico: sin precios y sin datos de contacto del cliente."""
    cliente = o.cliente.get_nombre_completo() if o.cliente_id else ''
    return {
        'id': o.pk,
        'numero': o.numero_orden,
        'estado': o.estado,
        'estado_label': o.get_estado_display(),
        'prioridad': o.prioridad,
        'prioridad_label': o.get_prioridad_display(),
        'ingreso': _fmt(o.fecha_ingreso),
        'prometida': _fmt(o.fecha_prometida),
        'actualizado': o.actualizado_en.isoformat() if o.actualizado_en else '',
        'actualizado_txt': _fmt(o.actualizado_en),
        'cliente': cliente,
        'responsable': o.tecnico_principal.get_nombre_completo() if o.tecnico_principal_id else '',
        'moto': {
            'marca': o.moto_marca or '',
            'modelo': o.moto_modelo or '',
            'placa': o.moto_placa or '',
            'color': o.moto_color or '',
            'cilindraje': o.moto_cilindraje or '',
            'km': o.kilometraje_entrada,
            'combustible': o.get_nivel_combustible_display() if o.nivel_combustible else '',
        },
        'motivo': o.motivo_ingreso or '',
        'diagnostico_inicial': o.diagnostico_inicial or '',
        'observaciones_cliente': o.observaciones_cliente or '',
        'observaciones_tecnico': o.observaciones_tecnico or '',
        'servicios': [{
            'nombre': s.nombre_servicio_personalizado or (s.tipo_servicio.nombre if s.tipo_servicio_id else 'Servicio'),
            'tecnico': s.tecnico_asignado.get_nombre_completo() if s.tecnico_asignado_id else '',
            'completado': bool(s.completado),
            'observaciones': s.observaciones or '',
        } for s in o.servicios.all()],
        'repuestos': [{
            'nombre': r.nombre_personalizado or r.producto.nombre,
            'codigo': getattr(r.producto, 'codigo_unico', '') or '',
            'cantidad': float(r.cantidad),
            'observaciones': r.observaciones or '',
        } for r in o.repuestos_utilizados.all()],
    }


def payload_trabajos(tecnico):
    """Lista de órdenes visibles para el técnico, lista para enviar como JSON."""
    return {
        'generado': timezone.localtime().strftime('%H:%M:%S'),
        'ordenes': [serializar_orden(o) for o in ordenes_visibles(tecnico)],
    }


def claves_prohibidas(dato, ruta=''):
    """Devuelve las claves de un dato (anidado) que parecen de dinero. Debe ser siempre una lista vacía."""
    malas = []
    if isinstance(dato, dict):
        for k, v in dato.items():
            if any(p in str(k).lower() for p in CLAVES_PROHIBIDAS):
                malas.append(f'{ruta}.{k}'.lstrip('.'))
            malas += claves_prohibidas(v, f'{ruta}.{k}')
    elif isinstance(dato, (list, tuple)):
        for i, v in enumerate(dato):
            malas += claves_prohibidas(v, f'{ruta}[{i}]')
    return malas
