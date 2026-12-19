"""IA del taller: qué partes de la moto toca la orden, y qué repuestos le quedan a cada moto.

Principio: la IA solo PROPONE. Las partes salen siempre del árbol cargado (no inventa), y la
compatibilidad de repuestos se apoya en los datos guardados; lo deducido se marca "por confirmar".
Sin clave de Groq todo sigue funcionando con reglas (palabras clave), solo que menos flexible.
"""
import json
import logging
import unicodedata

from django.db.models import Q

from .models import ParteMoto
from .partes_data import PAQUETES

logger = logging.getLogger(__name__)


def _norm(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


def _clave_groq():
    try:
        from inventario.services.pdf_parser import _get_groq_key
        return _get_groq_key()
    except Exception:
        return ''


def _groq_json(prompt, max_tokens=600):
    """Llama a Groq pidiendo JSON. Devuelve dict o None (sin clave, error o respuesta rara)."""
    key = _clave_groq()
    if not key:
        return None
    try:
        import requests
        r = requests.post(
            'https://api.groq.com/openai/v1/chat/completions',
            headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
            json={'model': 'llama-3.3-70b-versatile', 'temperature': 0, 'max_tokens': max_tokens,
                  'messages': [{'role': 'user', 'content': prompt}],
                  'response_format': {'type': 'json_object'}},
            timeout=20)
        if r.status_code != 200:
            logger.warning('Groq respondió %s', r.status_code)
            return None
        return json.loads(r.json()['choices'][0]['message']['content'])
    except Exception as e:
        logger.warning('Groq falló: %s', e)
        return None


# ---------------------------------------------------------------- partes
def _por_reglas(texto):
    """Devuelve {codigo: motivo} usando paquetes y palabras clave del árbol."""
    t = _norm(texto)
    res = {}
    if not t.strip():
        return res
    existentes = {p.codigo: p for p in ParteMoto.objects.select_related('padre')}
    for nombre, paq in PAQUETES.items():
        if any(_norm(f) in t for f in paq['frases']):
            for c in paq['partes']:
                if c in existentes:
                    res.setdefault(c, f'Paquete: {nombre.replace("_", " ")}')
    for p in existentes.values():
        palabras = [_norm(w).strip() for w in (p.palabras_clave or '').split(',') if w.strip()]
        hit = next((w for w in palabras if len(w) >= 4 and w in t), None)
        if not hit:
            continue
        if p.padre_id is None:
            # Se nombró la zona completa ("sistema eléctrico"): se marcan todas sus partes
            for h in existentes.values():
                if h.padre_id == p.id:
                    res.setdefault(h.codigo, f'Zona: {p.nombre}')
        else:
            res.setdefault(p.codigo, f'Dijo: "{hit}"')
    return res


def sugerir_partes(texto, marca='', modelo=''):
    """-> {'partes': [{codigo, nombre, zona, motivo, fuente}], 'usada_ia': bool}"""
    partes = {p.codigo: p for p in ParteMoto.objects.select_related('padre')}
    elegidas = {c: {'motivo': m, 'fuente': 'reglas'} for c, m in _por_reglas(texto).items()}

    usada_ia = False
    if (texto or '').strip():
        catalogo = '\n'.join(f'{c}: {p.nombre}' + (f' (zona {p.padre.nombre})' if p.padre else ' [zona completa]')
                             for c, p in partes.items())
        prompt = (
            'Eres jefe de taller de motos. Un cliente pide esto para su moto'
            + (f' ({marca} {modelo})' if (marca or modelo) else '') + f': "{texto[:600]}".\n'
            'Elige SOLO de esta lista las partes que realmente hay que revisar o cambiar. '
            'Si pide una revisión de un sistema (eléctrico, frenos, motor...), incluye todas las partes de ese sistema. '
            'Si pide mantenimiento general, incluye las partes típicas de un mantenimiento completo. '
            'No inventes códigos. Responde SOLO JSON: {"partes":[{"codigo":"...","motivo":"máx 8 palabras"}]}\n'
            f'Lista:\n{catalogo}'
        )
        d = _groq_json(prompt)
        if d and isinstance(d.get('partes'), list):
            usada_ia = True
            for item in d['partes']:
                c = str((item or {}).get('codigo', '')).strip()
                if c in partes and partes[c].padre_id:           # solo partes, no zonas
                    elegidas.setdefault(c, {'motivo': str(item.get('motivo', ''))[:80] or 'Sugerido por IA', 'fuente': 'ia'})

    salida = [{
        'codigo': c, 'nombre': partes[c].nombre, 'zona': partes[c].padre.codigo if partes[c].padre else c,
        'motivo': v['motivo'], 'fuente': v['fuente'],
    } for c, v in elegidas.items() if c in partes]
    return {'partes': salida, 'usada_ia': usada_ia}


def arbol_partes():
    zonas = []
    for z in ParteMoto.objects.filter(padre__isnull=True).prefetch_related('hijos'):
        zonas.append({'codigo': z.codigo, 'nombre': z.nombre,
                      'hijos': [{'codigo': h.codigo, 'nombre': h.nombre, 'id': h.id} for h in z.hijos.all()],
                      'id': z.id})
    return zonas


# ---------------------------------------------------------------- repuestos y equivalencias
def _q_moto(marca, modelo, anio):
    """Filtro de compatibilidades que aplican a esta moto."""
    q = Q()
    marca, modelo = (marca or '').strip(), (modelo or '').strip()
    if marca:
        q &= Q(compatibilidades__marca_moto__iexact=marca)
    if modelo:
        # modelo vacío en la compatibilidad = todos los modelos de la marca
        q &= (Q(compatibilidades__modelo_moto='') | Q(compatibilidades__modelo_moto__iexact=modelo)
              | Q(compatibilidades__modelo_moto__icontains=modelo))
    if anio:
        q &= ((Q(compatibilidades__anio_desde__isnull=True) | Q(compatibilidades__anio_desde__lte=anio))
              & (Q(compatibilidades__anio_hasta__isnull=True) | Q(compatibilidades__anio_hasta__gte=anio)))
    return q


def _fila(p, motivo, confianza, compat=None):
    return {'id': p.id, 'codigo': p.codigo_unico, 'nombre': p.nombre, 'marca': p.marca.nombre if p.marca_id else '',
            'precio': float(p.precio_venta), 'stock': float(p.stock_actual), 'motivo': motivo,
            'confianza': confianza, 'compat': compat,
            'incluye_iva': bool(p.incluye_iva), 'es_editable': bool(p.es_editable)}


def repuestos_para_parte(parte_codigo, marca='', modelo='', anio=None, limite=8):
    """Repuestos del inventario relacionados con una parte, los que sirven a la moto primero."""
    from inventario.models import Producto
    parte = ParteMoto.objects.filter(codigo=parte_codigo).first()
    if not parte:
        return []
    palabras = [w.strip() for w in (parte.palabras_producto or '').split(',') if w.strip()]
    if not palabras:
        return []
    q = Q()
    for w in palabras:
        q |= Q(nombre__icontains=w)
    base = Producto.objects.filter(activo=True).filter(q).select_related('marca')
    ids_compat = set()
    if marca:
        ids_compat = set(base.filter(_q_moto(marca, modelo, anio)).values_list('id', flat=True))
    ids_confirmados = set()
    if marca:
        ids_confirmados = set(base.filter(_q_moto(marca, modelo, anio), compatibilidades__confirmado=True).values_list('id', flat=True))
    filas = []
    for p in base.distinct()[:60]:
        if p.id in ids_confirmados:
            compat, conf = 'SI', 'ALTA'
        elif p.id in ids_compat:
            compat, conf = 'PROBABLE', 'MEDIA'
        else:
            compat, conf = 'SIN_DATO', 'BAJA'
        filas.append(_fila(p, '', conf, compat))
    orden = {'SI': 0, 'PROBABLE': 1, 'SIN_DATO': 2}
    filas.sort(key=lambda f: (orden[f['compat']], -(f['stock'] > 0), -f['stock']))
    return filas[:limite]


def alternativas(producto_id, marca='', modelo='', anio=None, limite=8):
    """Si falta un repuesto: piezas equivalentes en stock, de la más a la menos segura."""
    from inventario.models import Producto
    p = Producto.objects.select_related('marca', 'categoria').filter(pk=producto_id).first()
    if not p:
        return []
    en_stock = Producto.objects.filter(activo=True, stock_actual__gt=0).exclude(pk=p.pk).select_related('marca')
    vistos, res = set(), []

    def agregar(qs, motivo, conf, compat=None):
        for x in qs[:limite]:
            if x.id not in vistos and len(res) < limite:
                vistos.add(x.id)
                res.append(_fila(x, motivo, conf, compat))

    # 1) Misma pieza: mismo código de fabricante
    if p.codigo_fabricante:
        agregar(en_stock.filter(codigo_fabricante__iexact=p.codigo_fabricante),
                'Misma pieza (mismo código de fabricante)', 'ALTA', 'SI')
    # 2) Marcada como compatible con esta moto, de la misma categoría
    if marca:
        qs = en_stock.filter(categoria=p.categoria).filter(_q_moto(marca, modelo, anio)).distinct()
        confirm = en_stock.filter(categoria=p.categoria).filter(_q_moto(marca, modelo, anio) & Q(compatibilidades__confirmado=True)).distinct()
        agregar(confirm, 'Confirmado: le queda a esta moto', 'ALTA', 'SI')
        agregar(qs, 'Marcado como compatible (por confirmar)', 'MEDIA', 'PROBABLE')
    # 3) Comparte moto compatible con el original (misma categoría): pista, no certeza
    motos = list(p.compatibilidades.values_list('marca_moto', 'modelo_moto'))
    if motos:
        q = Q()
        for mk, md in motos:
            q |= Q(compatibilidades__marca_moto__iexact=mk) & (Q(compatibilidades__modelo_moto__iexact=md) if md else Q())
        agregar(en_stock.filter(categoria=p.categoria).filter(q).distinct(),
                'Sirve para las mismas motos que el original (verificar medidas)', 'BAJA', 'SIN_DATO')
    return res


def sugerir_compatibilidad(producto):
    """La IA propone a qué motos le queda un producto (por su nombre). NO guarda nada."""
    prompt = (
        'Eres experto en repuestos de motos del mercado de Ecuador. Del siguiente repuesto, indica a qué motos '
        'sirve SOLO si estás razonablemente seguro por el nombre/código. Si no estás seguro, devuelve lista vacía; '
        'es preferible no sugerir a sugerir algo incorrecto.\n'
        f'Nombre: {producto.nombre}\nMarca: {producto.marca.nombre if producto.marca_id else ""}\n'
        f'Código: {producto.codigo_unico} {producto.codigo_fabricante}\nDescripción: {(producto.descripcion or "")[:300]}\n'
        'Responde SOLO JSON: {"motos":[{"marca":"HONDA","modelo":"CB190R","anio_desde":2016,"anio_hasta":null}]}'
    )
    d = _groq_json(prompt)
    if not d or not isinstance(d.get('motos'), list):
        return None
    salida = []
    for m in d['motos'][:12]:
        marca = str((m or {}).get('marca', '')).strip().upper()[:60]
        if not marca:
            continue
        def _anio(v):
            try:
                v = int(v)
                return v if 1960 <= v <= 2100 else None
            except (TypeError, ValueError):
                return None
        salida.append({'marca': marca, 'modelo': str(m.get('modelo', '')).strip().upper()[:80],
                       'anio_desde': _anio(m.get('anio_desde')), 'anio_hasta': _anio(m.get('anio_hasta'))})
    return salida
