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
    """Clave de Groq: la de Configuración de tienda; si no hay, la variable de entorno GROQ_API_KEY."""
    try:
        from inventario.services.pdf_parser import _get_groq_key
        k = _get_groq_key()
        if k:
            return k
    except Exception:
        pass
    try:
        from django.conf import settings
        return (getattr(settings, 'GROQ_API_KEY', '') or '').strip()
    except Exception:
        return ''


ULTIMO_ERROR_IA = ''
_MODELOS_CACHE = {}


def _modelos_groq(key):
    """Modelos de chat que ESTA clave puede usar (se consulta a Groq y se guarda unos minutos)."""
    import time
    import requests
    c = _MODELOS_CACHE.get(key)
    if c and time.time() - c[0] < 600:
        return c[1]
    r = requests.get('https://api.groq.com/openai/v1/models', headers={'Authorization': f'Bearer {key}'}, timeout=15)
    r.raise_for_status()
    ids = [m['id'] for m in r.json().get('data', []) if m.get('active', True)]
    ids = [i for i in ids if not re.search(r'whisper|tts|guard|embed|orpheus|playai|distil-whisper', i, re.I)]
    _MODELOS_CACHE[key] = (time.time(), ids)
    return ids


def _ordenar_modelos(ids, web):
    pref = (['groq/compound', 'groq/compound-mini'] if web else []) + [
        'llama-3.3-70b-versatile', 'openai/gpt-oss-120b', 'llama-3.1-70b-versatile', 'qwen/qwen3-32b',
        'openai/gpt-oss-20b', 'llama-3.1-8b-instant']
    orden = [m for m in pref if m in ids]
    orden += [m for m in ids if m not in orden and not m.startswith('groq/compound')]
    return orden[:4]


def _groq_json(prompt, max_tokens=700, web=False):
    """Llama a Groq y devuelve un dict (la respuesta debe ser JSON). Elige solo un modelo que la clave tenga.
    web=True prefiere 'groq/compound', que busca en internet. El motivo del fallo queda en ULTIMO_ERROR_IA."""
    global ULTIMO_ERROR_IA
    ULTIMO_ERROR_IA = ''
    key = _clave_groq()
    if not key:
        ULTIMO_ERROR_IA = 'No hay clave de Groq guardada.'
        return None
    import requests
    try:
        modelos = _ordenar_modelos(_modelos_groq(key), web)
    except Exception as e:
        ULTIMO_ERROR_IA = f'No pude consultar los modelos de Groq con esa clave ({e}). Revisa que la clave sea válida.'
        return None
    if not modelos:
        ULTIMO_ERROR_IA = 'Esa clave de Groq no tiene ningún modelo de chat disponible.'
        return None
    errores = []
    for modelo in modelos:
        try:
            r = requests.post('https://api.groq.com/openai/v1/chat/completions',
                              headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                              json={'model': modelo, 'temperature': 0, 'max_tokens': max_tokens,
                                    'messages': [{'role': 'user', 'content': prompt}]},
                              timeout=60 if modelo.startswith('groq/compound') else 30)
        except Exception as e:
            ULTIMO_ERROR_IA = f'No se pudo conectar con Groq: {e}'
            return None
        if r.status_code == 200:
            try:
                txt = r.json()['choices'][0]['message']['content'] or ''
                m = re.search(r'\{.*\}', txt, re.S)
                return json.loads(m.group(0) if m else txt)
            except Exception:
                errores.append(f'{modelo}: respuesta ilegible')
                continue
        try:
            det = r.json().get('error', {}).get('message', '')
        except Exception:
            det = r.text[:120]
        errores.append(f'{modelo} {r.status_code}: {det}')
        if r.status_code in (401, 403):
            break
    ULTIMO_ERROR_IA = 'Groq respondió ' + ' | '.join(errores)
    logger.warning(ULTIMO_ERROR_IA)
    return None


# ---------------------------------------------------------------- partes
import re
from difflib import get_close_matches


def _kw_lista(texto):
    return [_norm(w).strip() for w in (texto or '').split(',') if _norm(w).strip()]


def _por_reglas(texto):
    """Diccionario de nombres: devuelve {codigo: motivo}. No necesita IA.

    - Las frases largas se buscan primero y "consumen" lo que entendieron
      (así "motor de arranque" no activa todo el Motor, ni "aceite de barras" el aceite del motor).
    - Tolera plurales, y errores de tipeo en palabras de 5 letras o más (ej. "estator" / "estatot").
    - Una zona nombrada completa ("sistema eléctrico") marca todas sus partes.
    """
    t = ' ' + _norm(texto) + ' '
    res = {}
    if not t.strip():
        return res
    partes = list(ParteMoto.objects.select_related('padre'))
    hijos_de = {}
    for p in partes:
        if p.padre_id:
            hijos_de.setdefault(p.padre_id, []).append(p)

    existentes = {p.codigo for p in partes}
    t0 = t

    # palabra clave -> [partes]  (una misma palabra puede ser de varias, ej. "llanta")
    indice = {}
    for p in partes:
        for kw in _kw_lista(p.palabras_clave):
            indice.setdefault(kw, []).append(p)

    def activar(p, motivo):
        if p.padre_id is None:
            for h in hijos_de.get(p.id, []):
                res.setdefault(h.codigo, f'Zona completa: {p.nombre}')
        else:
            res.setdefault(p.codigo, motivo)

    # 1) coincidencias exactas. Se reúnen todas y se queda la más larga cuando se pisan
    #    (así "aceite de barras" gana sobre "cambio de aceite", y "motor de arranque" sobre "motor").
    candidatos = []
    for kw in indice:
        patron = r'(?<![a-z0-9])' + re.escape(kw) + r'(?:s|es)?(?![a-z0-9])'
        for m in re.finditer(patron, t):
            candidatos.append((m.end() - m.start(), m.start(), m.end(), kw))
    candidatos.sort(key=lambda c: (-c[0], -c[1]))          # más largo primero; a igual largo, el más a la derecha
    ocupado = []
    for largo, ini, fin, kw in candidatos:
        if any(ini < f and fin > i for i, f in ocupado):
            continue
        ocupado.append((ini, fin))
        for p in indice[kw]:
            activar(p, f'Dijo "{kw}"')
    # paquetes (mantenimiento general, no enciende...): valen salvo que otra frase más larga los pise
    for nombre, paq in PAQUETES.items():
        for frase in paq['frases']:
            f = _norm(frase)
            m = re.search(r'(?<![a-z0-9])' + re.escape(f) + r'(?![a-z0-9])', t0)
            if not m:
                continue
            largo = m.end() - m.start()
            if any(ini < m.end() and fin > m.start() and ((fin - ini) > largo or ini != m.start()) for ini, fin in ocupado):
                continue
            for c in paq['partes']:
                if c in existentes:
                    res.setdefault(c, 'Paquete: ' + nombre.replace('_', ' '))
            break
    for ini, fin in ocupado:
        t = t[:ini] + ' ' * (fin - ini) + t[fin:]

    # 2) errores de tipeo: palabras sueltas parecidas a una palabra clave
    sueltas = [k for k in indice if ' ' not in k and len(k) >= 5]
    for palabra in set(re.findall(r'[a-z0-9]{5,}', t)):
        cerca = get_close_matches(palabra, sueltas, n=1, cutoff=0.84)
        if cerca:
            for p in indice[cerca[0]]:
                activar(p, f'Entendí "{palabra}" como "{cerca[0]}"')
    # Si dijo "delantero" o "trasero", se descarta el otro lado
    del_ = bool(re.search(r'delanter|adelante|frontal|de enfrente', t0))
    tras_ = bool(re.search(r'traser|atras|posterior', t0))
    if del_ != tras_:
        quitar = '_tras' if del_ else '_del'
        for c in [c for c in res if c.endswith(quitar)]:
            del res[c]
    return res


def sugerir_partes(texto, marca='', modelo=''):
    """-> {'partes': [{codigo, nombre, zona, motivo, fuente}], 'usada_ia': bool}"""
    partes = {p.codigo: p for p in ParteMoto.objects.select_related('padre')}
    elegidas = {c: {'motivo': m, 'fuente': 'reglas'} for c, m in _por_reglas(texto).items()}

    usada_ia = False
    hay_clave = bool(_clave_groq())
    if (texto or '').strip():
        catalogo = '\n'.join(
            f'{c}: {p.nombre}' + (f' (zona {p.padre.nombre})' if p.padre else ' [zona completa]')
            + (f' | también le dicen: {p.palabras_clave[:160]}' if p.padre and p.palabras_clave else '')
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
    return {'partes': salida, 'usada_ia': usada_ia, 'aviso_ia': ULTIMO_ERROR_IA if (hay_clave and not usada_ia) else ''}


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


def _compat_por_reglas(producto):
    """Sin IA: motos compatibles según (1) productos con el mismo código de fabricante, (2) modelos de moto
    que aparecen escritos en el nombre/descripción del producto (contra las motos de clientes y las
    compatibilidades ya registradas), (3) motos de las órdenes que usaron este producto."""
    from inventario.models import CompatibilidadProducto, Producto
    from clientes.models import Moto
    salida, vistos = [], set()

    def agregar(marca, modelo, desde=None, hasta=None, motivo=''):
        k = (str(marca).upper(), str(modelo).upper())
        if not k[0] or k in vistos or len(salida) >= 12:
            return
        vistos.add(k)
        salida.append({'marca': k[0], 'modelo': k[1], 'anio_desde': desde, 'anio_hasta': hasta, 'motivo': motivo})

    cod = (producto.codigo_fabricante or '').strip()
    if cod:
        for c in CompatibilidadProducto.objects.filter(producto__codigo_fabricante__iexact=cod).exclude(producto=producto)[:30]:
            agregar(c.marca_moto, c.modelo_moto, c.anio_desde, c.anio_hasta, f'Otro producto con el mismo código de fabricante ({cod})')

    texto = ' ' + _norm(' '.join([producto.nombre or '', producto.descripcion or '', producto.codigo_unico or ''])) + ' '
    conocidos = {}
    for c in CompatibilidadProducto.objects.values_list('marca_moto', 'modelo_moto').distinct()[:3000]:
        conocidos[(c[0], c[1])] = None
    for m in Moto.objects.select_related('marca').values_list('marca__nombre', 'modelo').distinct()[:3000]:
        conocidos[(m[0], m[1])] = None
    for marca, modelo in conocidos:
        mod = _norm(modelo).strip()
        if len(mod) < 3:
            continue
        if re.search(r'(?<![a-z0-9])' + re.escape(mod) + r'(?![a-z0-9])', texto):
            agregar(marca, modelo, motivo=f'El nombre del producto menciona "{modelo}"')
    try:
        from taller.models import OrdenTrabajo
        for o in OrdenTrabajo.objects.filter(repuestos_utilizados__producto=producto).select_related('moto__marca')[:20]:
            if o.moto_id:
                agregar(o.moto.marca.nombre, o.moto.modelo, motivo='Se usó en una orden de esta moto')
    except Exception:
        pass
    return salida


def sugerir_compatibilidad(producto):
    """Propone a qué motos le queda un producto. NO guarda nada.
    Primero con reglas (sin IA); si hay clave de Groq, la IA completa. Devuelve lista (puede ir vacía)."""
    salida = _compat_por_reglas(producto)
    ia = _compat_ia(producto)
    if ia:
        vistos = {(x['marca'], x['modelo']) for x in salida}
        for x in ia:
            if (x['marca'], x['modelo']) not in vistos:
                x['motivo'] = 'Sugerido por la IA'
                salida.append(x)
    return salida


def _compat_ia(producto):
    prompt = (
        'Eres experto en repuestos de motos del mercado de Ecuador. Del siguiente repuesto, indica a qué motos '
        'sirve SOLO si estás razonablemente seguro por el nombre/código. Si no estás seguro, devuelve lista vacía; '
        'es preferible no sugerir a sugerir algo incorrecto.\n'
        f'Nombre: {producto.nombre}\nMarca: {producto.marca.nombre if producto.marca_id else ""}\n'
        f'Código: {producto.codigo_unico} {producto.codigo_fabricante}\nDescripción: {(producto.descripcion or "")[:300]}\n'
        'Si puedes, busca en internet (catálogos de repuestos, foros de mecánica, fichas de compatibilidad) '
        'y usa el código de fabricante. Responde SOLO JSON: {"motos":[{"marca":"HONDA","modelo":"CB190R","anio_desde":2016,"anio_hasta":null}]}'
    )
    d = _groq_json(prompt, web=True)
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
