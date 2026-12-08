# apps/hardware_integration/printers/label_printer.py

import logging
from .printer_service import PrinterService
from ..models import RegistroImpresion, ConfiguracionCodigoBarras
from django.utils import timezone

logger = logging.getLogger(__name__)

import os
from functools import lru_cache
from django.conf import settings


@lru_cache(maxsize=8)
def _logo_zpl_graphic(alto_dots):
    """Convierte el logo de la tienda a un gráfico ZPL (^GFA) en blanco y negro.

    Devuelve (ancho_dots, comando_gfa) o None si no se puede (la etiqueta cae al nombre en texto).
    El logo es blanco sobre transparente: se usa la transparencia como tinta para que salga negro.
    """
    try:
        from PIL import Image
        base = getattr(settings, 'BASE_DIR', '.')
        ruta = None
        for candidato in ('static/logo_vp.png', 'static/img/logo_vp.png'):
            c = os.path.join(str(base), candidato)
            if os.path.exists(c):
                ruta = c
                break
        if not ruta:
            return None
        img = Image.open(ruta).convert('RGBA')
        alfa = img.split()[3]
        caja = alfa.point(lambda v: 255 if v > 40 else 0).getbbox()
        if not caja:
            return None
        alfa = alfa.crop(caja)
        ancho = max(8, int(alfa.width * alto_dots / alfa.height))
        ancho -= ancho % 8                      # ZPL exige múltiplos de 8 puntos de ancho
        ancho = max(ancho, 8)
        alfa = alfa.resize((ancho, alto_dots), Image.LANCZOS)
        bn = alfa.point(lambda v: 0 if v > 90 else 255).convert('1')   # 0 = tinta (negro)
        bytes_fila = ancho // 8
        datos = bytes(b ^ 0xFF for b in bn.tobytes())                  # en ZPL 1 = tinta
        total = bytes_fila * alto_dots
        return ancho, f"^GFA,{total},{total},{bytes_fila},{datos.hex().upper()}"
    except Exception:
        logger.exception('No se pudo preparar el logo para la etiqueta')
        return None



class LabelPrinter:
    """Servicio para imprimir etiquetas de códigos de barras"""
    
    @staticmethod
    @staticmethod
    @staticmethod
    @staticmethod
    @staticmethod
    @staticmethod
    @staticmethod
    def generar_zpl_producto(producto, configuracion=None, impresora=None):
        """Genera comandos ZPL para un producto"""
        if impresora:
            ancho_mm = impresora.ancho_etiqueta or 50
            alto_mm  = impresora.alto_etiqueta or 30
        else:
            ancho_mm, alto_mm = 50, 30

        pw = int(ancho_mm * 8)
        ll = int(alto_mm  * 8)

        try:
            from core.models import Sucursal
            s = Sucursal.objects.filter(es_principal=True).first()
            empresa = s.nombre_comercial or s.nombre if s else "VPMOTOS"
        except:
            empresa = "VPMOTOS"

        nombre = producto.nombre
        codigo = producto.codigo_unico
        precio = f"${producto.precio_venta:,.2f}"

        n1 = nombre[:30]
        n2 = nombre[30:60] if len(nombre) > 30 else ""

        zpl = ["^XA", "^CI28", f"^PW{pw}", f"^LL{ll}"]

        # 1. LOGO centrado arriba (si no se puede cargar, el nombre de la empresa en texto)
        logo_alto = 44
        logo = _logo_zpl_graphic(logo_alto)
        if logo:
            logo_ancho, gfa = logo
            logo_x = max(0, (pw - logo_ancho) // 2)
            zpl.append(f"^FO{logo_x},4{gfa}^FS")
        else:
            zpl.append(f"^FO0,8^A0N,26,24^FB{pw},1,0,C,0^FD{empresa}^FS")

        # 2. PRECIO debajo del logo, a la derecha (más abajo que antes)
        zpl.append(f"^FO0,54^A0N,30,28^FB{pw - 8},1,0,R,0^FD{precio}^FS")

        # 3. CODIGO DE BARRAS centrado
        bar_h = 50
        bar_y = 90
        # CODE128: ~11 modulos por char x 2 dots = 22 dots/char + overhead
        bar_w = len(codigo) * 22 + 60
        bar_x = max(0, (pw - bar_w) // 2)
        zpl.append(f"^FO{bar_x},{bar_y}^BY2,2.0,{bar_h}^BCN,{bar_h},Y,N,N^FD{codigo}^FS")

        # 4. NOMBRE centrado abajo con ^FB
        nombre_y = ll - 44 if not n2 else ll - 60
        zpl.append(f"^FO0,{nombre_y}^A0N,20,18^FB{pw},1,0,C,0^FD{n1}^FS")
        if n2:
            zpl.append(f"^FO0,{nombre_y+22}^A0N,20,18^FB{pw},1,0,C,0^FD{n2}^FS")

        zpl.append("^XZ")
        return "\n".join(zpl)

    def imprimir_etiqueta_producto(producto, cantidad=1, impresora=None, usuario=None):
        """Imprime etiquetas para un producto"""
        try:
            if not impresora:
                from ..models import Impresora
                impresora = Impresora.objects.filter(tipo_impresora='ETIQUETAS', estado='ACTIVA').first()
            
            if not impresora:
                return False, "No se encontró una impresora de etiquetas activa"
            
            zpl = LabelPrinter.generar_zpl_producto(producto, impresora=impresora)
            
            # Optimización: Usar ^PQ dentro del ZPL para cantidad si es posible,
            # pero dado que el service puede estar enviando a un agente de red,
            # mantendremos el comando de impresión del service.
            
            # Si el ZPL soporta cantidad nativa (^PQ), lo insertamos
            if "^XZ" in zpl:
                zpl = zpl.replace("^XZ", f"^PQ{cantidad}^XZ")
            
            from ..api.agente_views import crear_trabajo_impresion
            zpl_hex = zpl.encode('utf-8').hex()
            trabajo_id = crear_trabajo_impresion(
                usuario=usuario,
                impresora_nombre=impresora.nombre_driver or impresora.nombre,
                comandos_hex=zpl_hex,
                tipo='ETIQUETA',
                prioridad=2,
                abrir_gaveta=False
            )
            success = True
            msg = f'Trabajo creado: {trabajo_id}'

            # Registrar actividad
            RegistroImpresion.objects.create(
                impresora=impresora,
                producto=producto,
                usuario=usuario,
                tipo_documento='ETIQUETA',
                estado='EXITOSO' if success else 'ERROR',
                numero_documento=f"ETIQ-{producto.codigo_unico}",
                contenido_resumen=f"Etiqueta para {producto.nombre} (x{cantidad})",
                tiempo_procesamiento=0
            )
            
            return success, msg
                
        except Exception as e:
            logger.error(f"Error al imprimir etiquetas: {e}")
            return False, str(e)
