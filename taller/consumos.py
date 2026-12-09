"""Operaciones sobre lo que un técnico se lleva "a cuenta" (reutilizadas por el taller y por el POS)."""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F

from inventario.models import MovimientoInventario, Producto
from .models import ConsumoTecnico


class ConsumoError(Exception):
    pass


def anotar_consumo(tecnico, producto_id, cantidad, precio=None, descripcion='', usuario=None):
    """Descuenta stock y deja el producto como deuda del técnico. Devuelve el ConsumoTecnico."""
    try:
        cantidad = Decimal(str(cantidad or '0'))
    except (InvalidOperation, ValueError):
        cantidad = Decimal('0')
    if cantidad <= 0:
        raise ConsumoError('La cantidad debe ser mayor a 0.')
    with transaction.atomic():
        producto = Producto.objects.select_for_update().filter(pk=producto_id, activo=True).first()
        if not producto:
            raise ConsumoError('Producto no encontrado o inactivo.')
        if producto.stock_actual < cantidad:
            raise ConsumoError(f'Stock insuficiente de "{producto.nombre}": hay {producto.stock_actual}.')
        try:
            precio = Decimal(str(precio)) if precio not in (None, '') else producto.precio_venta
        except (InvalidOperation, ValueError):
            precio = producto.precio_venta
        if precio < 0:
            raise ConsumoError('El precio no es válido.')
        total = (cantidad * precio).quantize(Decimal('0.01'))
        usuario = usuario if getattr(usuario, 'is_authenticated', False) else None
        consumo = ConsumoTecnico.objects.create(
            tecnico=tecnico, producto=producto, cantidad=cantidad, precio_unitario=precio, total=total,
            descripcion=(descripcion or '').strip(), usuario_registro=usuario)
        stock_ant = producto.stock_actual
        # update() para no disparar la señal de "ajuste automático": el movimiento se registra aquí
        Producto.objects.filter(pk=producto.pk).update(stock_actual=F('stock_actual') - cantidad)
        MovimientoInventario.objects.create(
            producto=producto, usuario=usuario, tipo_movimiento='SALIDA', cantidad=cantidad,
            stock_anterior=stock_ant, stock_nuevo=stock_ant - cantidad, precio_unitario=precio,
            motivo=f'Consumo a cuenta del técnico {tecnico.get_nombre_completo()}',
            referencia=f'CONSUMO-TEC-{consumo.pk}')
    return consumo


def anular_consumo_obj(consumo_id, usuario=None):
    """Anula un consumo aún no descontado y devuelve el producto al stock."""
    with transaction.atomic():
        c = ConsumoTecnico.objects.select_for_update().select_related('tecnico').filter(pk=consumo_id).first()
        if not c:
            raise ConsumoError('Consumo no encontrado.')
        if c.anulado:
            raise ConsumoError('Este consumo ya está anulado.')
        if c.abonado > 0 or c.liquidado:
            raise ConsumoError('No se puede anular: ya fue descontado (total o parcialmente) en un pago.')
        prod = Producto.objects.select_for_update().get(pk=c.producto_id)
        stock_ant = prod.stock_actual
        Producto.objects.filter(pk=prod.pk).update(stock_actual=F('stock_actual') + c.cantidad)
        MovimientoInventario.objects.create(
            producto=prod, usuario=usuario if getattr(usuario, 'is_authenticated', False) else None,
            tipo_movimiento='ENTRADA', cantidad=c.cantidad, stock_anterior=stock_ant, stock_nuevo=stock_ant + c.cantidad,
            precio_unitario=c.precio_unitario,
            motivo=f'Anulación de consumo a cuenta de {c.tecnico.get_nombre_completo()}',
            referencia=f'CONSUMO-TEC-{c.pk}-ANULADO')
        c.anulado = True
        c.save(update_fields=['anulado'])
    return c
