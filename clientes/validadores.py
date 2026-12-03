"""Validación de identificaciones ecuatorianas (cédula / RUC / pasaporte).

Regla: el FORMATO es obligatorio (10 dígitos cédula, 13 dígitos RUC, provincia válida, etc.).
El dígito verificador (módulo 10) NO bloquea: existen cédulas y RUC reales, sobre todo antiguos,
que no lo cumplen. En ese caso se deja guardar pero con una ADVERTENCIA para que se confirme el
número (el SRI puede rechazar la factura si el número no existe).
"""


def _provincia_ok(txt):
    p = int(txt[:2])
    return 1 <= p <= 24 or p == 30


def checksum_cedula(cedula):
    """Algoritmo oficial (módulo 10) sobre los 10 dígitos de una cédula."""
    if len(cedula) != 10 or not cedula.isdigit():
        return False
    suma = 0
    for i in range(9):
        v = int(cedula[i]) * (2 if i % 2 == 0 else 1)
        suma += v - 9 if v >= 10 else v
    dv = (10 - suma % 10) % 10
    return dv == int(cedula[9])


def evaluar(tipo, identificacion):
    """Devuelve {'valido', 'advertencia', 'mensaje', 'tipo'}.

    `tipo` puede corregirse solo por la longitud: 13 dígitos es un RUC y 10 una cédula,
    aunque se haya elegido el otro tipo en la lista."""
    ident = (identificacion or '').strip()
    tipo = tipo or 'CEDULA'

    if tipo in ('CEDULA', 'RUC') and ident.isdigit():
        if len(ident) == 13:
            tipo = 'RUC'
        elif len(ident) == 10:
            tipo = 'CEDULA'

    def res(valido, mensaje, advertencia=False):
        return {'valido': valido, 'advertencia': advertencia, 'mensaje': mensaje, 'tipo': tipo}

    if tipo == 'PASAPORTE':
        if len(ident) < 6:
            return res(False, 'El pasaporte debe tener al menos 6 caracteres')
        return res(True, 'Pasaporte válido')

    if tipo == 'CEDULA':
        if not ident.isdigit() or len(ident) != 10:
            return res(False, 'La cédula debe tener 10 dígitos (si tiene 13 es un RUC)')
        if not _provincia_ok(ident):
            return res(False, 'Cédula inválida: los 2 primeros dígitos no son una provincia válida')
        if not checksum_cedula(ident):
            return res(True, 'El dígito verificador no coincide. Confirma el número con el documento del cliente '
                             '(si es erróneo, el SRI puede rechazar la factura)', advertencia=True)
        return res(True, 'Cédula válida')

    if tipo == 'RUC':
        if not ident.isdigit() or len(ident) != 13:
            return res(False, 'El RUC debe tener 13 dígitos')
        if ident[10:] == '000':
            return res(False, 'RUC inválido: el establecimiento (últimos 3 dígitos) no puede ser 000')
        if not _provincia_ok(ident):
            return res(False, 'RUC inválido: los 2 primeros dígitos no son una provincia válida')
        tercero = int(ident[2])
        if tercero < 6:
            if not checksum_cedula(ident[:10]):
                return res(True, 'El dígito verificador no coincide. Confirma el RUC con el documento del cliente '
                                 '(si es erróneo, el SRI puede rechazar la factura)', advertencia=True)
            return res(True, 'RUC válido')
        if tercero in (6, 9):
            return res(True, 'RUC válido')
        return res(False, 'RUC inválido: el tercer dígito no corresponde a un tipo de contribuyente')

    return res(True, 'Identificación aceptada')
