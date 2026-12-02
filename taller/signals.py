"""Avisa por WebSocket al monitor del taller cuando cambia algo que afecta el ranking."""
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

from .consumers import GRUPO_RANKING, grupo_trabajos


def _notificar(**kwargs):
    def enviar():
        try:
            layer = get_channel_layer()
            if layer is not None:
                async_to_sync(layer.group_send)(GRUPO_RANKING, {'type': 'ranking.update'})
        except Exception:
            # Si Redis no responde, jamás debe fallar el guardado de una orden o venta
            pass
    transaction.on_commit(enviar)


def _notificar_detalle(sender, instance, **kwargs):
    if getattr(instance, 'es_servicio', False):
        _notificar()


def _notificar_tecnicos(ids):
    ids = list(ids)
    if not ids:
        return

    def enviar():
        try:
            layer = get_channel_layer()
            if layer is not None:
                for i in ids:
                    async_to_sync(layer.group_send)(grupo_trabajos(i), {'type': 'trabajos.update'})
        except Exception:
            pass
    transaction.on_commit(enviar)


def _avisar_orden(orden_id):
    from .models import OrdenTrabajo
    try:
        ids = OrdenTrabajo.tecnicos_apoyo.through.objects.filter(
            ordentrabajo_id=orden_id).values_list('tecnico_id', flat=True)
        _notificar_tecnicos(ids)
    except Exception:
        pass


def _trabajos_orden(sender, instance, **kwargs):
    _avisar_orden(instance.pk)


def _trabajos_hijo(sender, instance, **kwargs):
    _avisar_orden(instance.orden_id)


def _trabajos_m2m(sender, instance, action, pk_set, reverse, **kwargs):
    if action not in ('post_add', 'post_remove', 'pre_clear', 'post_clear'):
        return
    if reverse:
        _notificar_tecnicos([instance.pk])
    else:
        if action == 'pre_clear':
            _avisar_orden(instance.pk)  # los que se van a quitar
        elif pk_set:
            _notificar_tecnicos(pk_set)
        _avisar_orden(instance.pk)


def conectar():
    from django.db.models.signals import post_save, post_delete
    from .models import OrdenTrabajo, ServicioOrden
    from ventas.models import Venta, DetalleVenta

    for modelo in (OrdenTrabajo, ServicioOrden):
        post_save.connect(_notificar, sender=modelo, dispatch_uid=f'rk_save_{modelo.__name__}')
        post_delete.connect(_notificar, sender=modelo, dispatch_uid=f'rk_del_{modelo.__name__}')
    from django.db.models.signals import m2m_changed
    from .models import RepuestoOrden
    post_save.connect(_trabajos_orden, sender=OrdenTrabajo, dispatch_uid='tr_save_orden')
    post_delete.connect(_trabajos_orden, sender=OrdenTrabajo, dispatch_uid='tr_del_orden')
    for modelo in (ServicioOrden, RepuestoOrden):
        post_save.connect(_trabajos_hijo, sender=modelo, dispatch_uid=f'tr_save_{modelo.__name__}')
        post_delete.connect(_trabajos_hijo, sender=modelo, dispatch_uid=f'tr_del_{modelo.__name__}')
    m2m_changed.connect(_trabajos_m2m, sender=OrdenTrabajo.tecnicos_apoyo.through, dispatch_uid='tr_m2m_apoyo')
    post_save.connect(_notificar, sender=Venta, dispatch_uid='rk_save_Venta')
    post_save.connect(_notificar_detalle, sender=DetalleVenta, dispatch_uid='rk_save_DetalleVenta')
