"""Lee una foto de la etiqueta de un producto y devuelve código, nombre y precio SUGERIDOS.

Primero OCR local (Tesseract, la foto no sale del servidor). Si hay clave de Groq configurada,
solo el TEXTO leído se manda a la IA para ordenarlo; si falla, se usa un análisis simple por reglas.
"""
import io
import json
import re

CODIGO_RE = re.compile(r'\b\d{1,3}(?:[.\-]\d{2,4}){1,4}\b|\b[A-Z]{1,5}[-.]?\d{2,}[A-Z0-9\-.]*\b')
PRECIO_RE = re.compile(r'\$\s*(\d{1,5}(?:[.,]\d{1,2})?)')
RUIDO = ('VPMOTOS', 'VP MOTOS', 'POTENCIA SOBRE')


def _ocr(image_bytes):
    """OCR rápido: primero la foto derecha; solo si sale casi vacía se prueba girada.
    Cada lectura tiene un tiempo máximo para que el servidor nunca se quede colgado."""
    from PIL import Image, ImageEnhance, ImageOps
    import pytesseract

    base = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert('L')
    base.thumbnail((1500, 1500))
    base = ImageEnhance.Contrast(base).enhance(2.0)
    mejor = ''
    for giro in (0, 90, 270):
        img = base.rotate(giro, expand=True) if giro else base
        try:
            texto = pytesseract.image_to_string(img, lang='spa+eng', config='--psm 6', timeout=8)
        except Exception:
            continue
        if not mejor or _puntaje(texto) > _puntaje(mejor):
            mejor = texto
        if _puntaje(mejor) >= 60:      # ya se leyó bastante texto: no hace falta probar más giros
            break
    return mejor


def _puntaje(texto):
    return len(re.findall(r'[A-Za-z0-9]', texto)) + len(re.findall(r'\b[A-Za-z]{3,}\b', texto)) * 3


def _por_reglas(texto, codigo_hint=''):
    lineas = [l.strip() for l in texto.splitlines() if l.strip()]
    precio = ''
    m = PRECIO_RE.search(texto)
    if m:
        precio = m.group(1).replace(',', '.')
    codigo = codigo_hint or ''
    if not codigo:
        for l in lineas:
            c = CODIGO_RE.search(l)
            if c:
                codigo = c.group(0)
                break
    nombre_partes = []
    for l in lineas:
        mayus = l.upper()
        if any(r in mayus for r in RUIDO) or PRECIO_RE.search(l):
            continue
        if codigo and codigo in l and len(l) <= len(codigo) + 4:
            continue
        if len(re.findall(r'[A-Za-zÁÉÍÓÚÑ]', l)) >= 3:
            nombre_partes.append(l)
    return {'codigo': codigo, 'nombre': ' '.join(nombre_partes).strip(), 'precio': precio}


def _con_ia(texto, api_key, codigo_hint=''):
    import requests
    prompt = (
        'Este texto salió de un OCR de la etiqueta de un repuesto de moto (puede tener errores y estar desordenado). '
        'Devuelve SOLO un JSON {"codigo":"","nombre":"","precio":""}. '
        'codigo = el código impreso junto al código de barras; nombre = la descripción del repuesto en mayúsculas '
        '(une las líneas partidas, corrige errores evidentes de OCR, no inventes datos); '
        'precio = solo el número, con punto decimal. Ignora el nombre de la tienda (VPMOTOS). '
        'Si algo no aparece, déjalo vacío.\n'
        + (f'Código leído con el escáner: {codigo_hint}\n' if codigo_hint else '')
        + f'Texto:\n{texto[:1500]}'
    )
    r = requests.post(
        'https://api.groq.com/openai/v1/chat/completions',
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        json={'model': 'llama-3.3-70b-versatile', 'temperature': 0, 'max_tokens': 300,
              'messages': [{'role': 'user', 'content': prompt}],
              'response_format': {'type': 'json_object'}},
        timeout=20)
    if r.status_code != 200:
        return None
    d = json.loads(r.json()['choices'][0]['message']['content'])
    return {'codigo': str(d.get('codigo') or '').strip(),
            'nombre': str(d.get('nombre') or '').strip(),
            'precio': str(d.get('precio') or '').replace('$', '').replace(',', '.').strip()}


def leer_etiqueta(image_bytes, codigo_hint='', api_key=''):
    texto = _ocr(image_bytes)
    if not texto.strip():
        return {'ok': False, 'message': 'No pude leer texto en la foto. Acércate más, con buena luz y sin reflejos.'}
    datos = _por_reglas(texto, codigo_hint)
    usada_ia = False
    if api_key:
        try:
            ia = _con_ia(texto, api_key, codigo_hint)
            if ia and (ia['nombre'] or ia['precio']):
                datos = {'codigo': codigo_hint or ia['codigo'] or datos['codigo'],
                         'nombre': ia['nombre'] or datos['nombre'],
                         'precio': ia['precio'] or datos['precio']}
                usada_ia = True
        except Exception:
            pass
    if codigo_hint:
        datos['codigo'] = codigo_hint
    # El precio debe ser un número válido
    try:
        datos['precio'] = '%.2f' % float(datos['precio']) if datos['precio'] else ''
    except ValueError:
        datos['precio'] = ''
    return {'ok': True, 'usada_ia': usada_ia, **datos}
