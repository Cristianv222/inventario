"""Auditoría de cuadre de ventas.

Objetivo: que lo COBRADO, lo GUARDADO, lo IMPRESO y lo ENVIADO AL SRI sean siempre el mismo valor.

- problemas_venta(venta): la cabecera de la venta debe cuadrar con la suma de sus líneas.
- problemas_xml(venta, xml): el XML de la factura electrónica debe coincidir con la venta y ser
  internamente consistente (las mismas reglas que el SRI usa para rechazar).
- auditar_venta(venta, total_pantalla): deja UNA línea de log por venta (fácil de buscar con grep
  "AUDITORIA_VENTA") y devuelve la lista de problemas encontrados.

El ticket y la factura PDF se arman desde lo guardado, así que si lo guardado cuadra, ellos también.
"""
import logging
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

logger = logging.getLogger('ventas.auditoria')

TOL = Decimal('0.01')        # tolerancia de redondeo general
TOL_IVA = Decimal('0.02')    # tolerancia para el IVA por línea (redondeos de base y tarifa)
CERO = Decimal('0')


def _dec(valor):
    try:
        return Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _nombre(linea):
    try:
        return str(linea.get_nombre_item())[:30]
    except Exception:
        return '?'


def problemas_venta(venta):
    """Problemas de cuadre entre la cabecera de una venta y sus líneas (lista de textos)."""
    lineas = list(venta.detalleventa_set.all())
    if not lineas:
        return ['la venta no tiene lineas']

    problemas = []
    s_sub = sum((l.subtotal for l in lineas), CERO)
    s_iva = sum((l.iva for l in lineas), CERO)
    s_desc = sum((l.descuento for l in lineas), CERO)

    if abs(venta.subtotal - s_sub) > TOL:
        problemas.append(f'subtotal de la venta {venta.subtotal} no coincide con la suma de lineas {s_sub}')
    if abs(venta.iva - s_iva) > TOL:
        problemas.append(f'IVA de la venta {venta.iva} no coincide con la suma de lineas {s_iva}')
    if abs(venta.descuento - s_desc) > TOL:
        problemas.append(f'descuento de la venta {venta.descuento} no coincide con la suma de lineas {s_desc}')
    esperado = s_sub + s_iva - s_desc
    if abs(venta.total - esperado) > TOL:
        problemas.append(f'total de la venta {venta.total} no coincide con subtotal+IVA-descuento de las lineas {esperado}')

    for l in lineas:
        # El nombre solo se consulta si hay problema (evita consultas extra en la pantalla de auditoria)
        if abs(l.total - (l.subtotal + l.iva - l.descuento)) > TOL:
            problemas.append(f'linea "{_nombre(l)}": total {l.total} no es subtotal+IVA-descuento')
        if l.iva_porcentaje and l.iva_porcentaje > 0:
            iva_esperado = (l.subtotal - l.descuento) * l.iva_porcentaje / Decimal('100')
            if abs(l.iva - iva_esperado) > TOL_IVA:
                problemas.append(f'linea "{_nombre(l)}": IVA {l.iva} no corresponde a la tarifa {l.iva_porcentaje}%')
        elif l.iva and l.iva > 0:
            problemas.append(f'linea "{_nombre(l)}": tiene IVA {l.iva} con tarifa 0%')
    return problemas


def totales_xml(xml_texto):
    """Lee los totales de una factura electrónica (texto XML). Devuelve un dict o lanza ValueError."""
    if isinstance(xml_texto, str):
        xml_texto = xml_texto.encode('utf-8')
    try:
        raiz = ET.fromstring(xml_texto)
    except ET.ParseError as e:
        raise ValueError(f'XML ilegible: {e}')
    info = raiz.find('infoFactura')
    if info is None:
        raise ValueError('el XML no tiene infoFactura')

    def num(elemento, nombre):
        valor = _dec(elemento.findtext(nombre))
        if valor is None:
            raise ValueError(f'el XML no tiene un valor valido en {nombre}')
        return valor

    impuestos_total = CERO
    for ti in info.findall('totalConImpuestos/totalImpuesto'):
        impuestos_total += num(ti, 'valor')

    detalle_sin_imp = CERO
    detalle_iva = CERO
    for det in raiz.findall('detalles/detalle'):
        detalle_sin_imp += num(det, 'precioTotalSinImpuesto')
        for imp in det.findall('impuestos/impuesto'):
            detalle_iva += num(imp, 'valor')

    return {
        'totalSinImpuestos': num(info, 'totalSinImpuestos'),
        'totalDescuento': num(info, 'totalDescuento'),
        'propina': _dec(info.findtext('propina')) or CERO,
        'importeTotal': num(info, 'importeTotal'),
        'iva_total': impuestos_total,
        'detalle_sin_impuesto': detalle_sin_imp,
        'detalle_iva': detalle_iva,
    }


def problemas_xml(venta, xml_texto):
    """Problemas entre el XML de la factura electrónica y la venta guardada (lista de textos).

    Si la lista NO está vacía, ese XML no debe enviarse al SRI.
    """
    if not xml_texto:
        return []          # aun no hay XML: nada que comparar
    try:
        t = totales_xml(xml_texto)
    except ValueError as e:
        return [str(e)]

    problemas = []
    if abs(t['importeTotal'] - venta.total) > TOL:
        problemas.append(f'el XML dice total {t["importeTotal"]} y la venta guardada dice {venta.total}')
    if abs(t['totalSinImpuestos'] - venta.subtotal) > TOL:
        problemas.append(f'el XML dice subtotal {t["totalSinImpuestos"]} y la venta guardada dice {venta.subtotal}')
    # Consistencia interna: importeTotal = totalSinImpuestos - descuento + IVA + propina
    interno = t['totalSinImpuestos'] - t['totalDescuento'] + t['iva_total'] + t['propina']
    if abs(t['importeTotal'] - interno) > TOL_IVA:
        problemas.append(f'el XML no cuadra consigo mismo: total {t["importeTotal"]} y subtotal-descuento+IVA da {interno}')
    if abs(t['detalle_sin_impuesto'] - t['totalSinImpuestos']) > TOL_IVA:
        problemas.append(f'las lineas del XML suman {t["detalle_sin_impuesto"]} y el XML declara subtotal {t["totalSinImpuestos"]}')
    if abs(t['detalle_iva'] - t['iva_total']) > TOL_IVA:
        problemas.append(f'el IVA de las lineas del XML suma {t["detalle_iva"]} y el XML declara {t["iva_total"]}')
    return problemas


def estimar_desfase_iva(venta):
    """Estima el dinero cobrado de más que NO quedó registrado por el error antiguo de IVA.

    El error: el POS cobraba el precio de lista completo, pero para productos con "Incluye IVA"
    apagado el sistema guardaba ese precio dividido entre 1,15 (sin IVA y sin la diferencia).
    Devuelve (diferencia_estimada, [nombres de productos]). Si la venta no tiene el error: (0, []).
    """
    dif = CERO
    productos = []
    for l in venta.detalleventa_set.all():
        p = l.producto
        if p is None or l.es_servicio or p.incluye_iva:
            continue
        neto = (p.precio_venta / Decimal('1.15')).quantize(TOL)
        if abs(l.precio_unitario - neto) > TOL_IVA or l.precio_unitario == p.precio_venta:
            continue
        if l.descuento and l.descuento > 0:
            dif += (l.subtotal - l.descuento) * Decimal('0.15')
        else:
            dif += p.precio_venta * l.cantidad - l.subtotal
        productos.append(p.nombre[:30])
    return dif.quantize(TOL), productos


def auditar_venta(venta, total_pantalla=None):
    """Deja una línea de log por venta y devuelve los problemas de cuadre de lo guardado.

    No bloquea nada por sí sola: quien la llama decide qué hacer con la lista.
    """
    try:
        problemas = problemas_venta(venta)
        lineas = venta.detalleventa_set.count()
        pantalla = _dec(total_pantalla) if total_pantalla is not None else None
        if pantalla is not None and abs(pantalla - venta.total) > TOL * (lineas + 1):
            problemas.append(f'la pantalla del POS mostro {pantalla} y se guardo {venta.total}')
        base = (f'AUDITORIA_VENTA|venta={venta.pk}|factura={venta.numero_factura}|lineas={lineas}'
                f'|subtotal={venta.subtotal}|iva={venta.iva}|descuento={venta.descuento}|total_guardado={venta.total}'
                f'|total_pantalla={pantalla if pantalla is not None else "-"}')
        if problemas:
            logger.error(base + '|ESTADO=DESCUADRE|' + ' ; '.join(problemas))
        else:
            logger.info(base + '|ESTADO=OK')
        return problemas
    except Exception as e:      # la auditoria nunca debe romper una venta
        logger.error(f'AUDITORIA_VENTA|venta={getattr(venta, "pk", "?")}|ESTADO=ERROR_AL_AUDITAR|{e}')
        return []
