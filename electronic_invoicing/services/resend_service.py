# apps/electronic_invoicing/services/resend_service.py

import resend
import os
import logging
import base64
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

logger = logging.getLogger(__name__)

def _get_ngrok_url():
    """Tries to fetch the public ngrok URL from the local ngrok API in development"""
    try:
        import requests
        r = requests.get('http://ngrok:4040/api/tunnels', timeout=1)
        if r.status_code == 200:
            data = r.json()
            for t in data.get('tunnels', []):
                if t.get('proto') == 'https':
                    return t.get('public_url')
    except Exception:
        pass
    return None

class ResendInvoicingService:
    """
    Servicio para el envío de comprobantes electrónicos a través de la API de Resend
    Solución para servidores con puertos SMTP bloqueados.
    """
    
    @staticmethod
    def _get_resend_api_key(provided_key=None):
        """Obtiene la clave de Resend API exclusivamente desde la Base de Datos o el parámetro provisto"""
        if provided_key and str(provided_key).strip():
            return str(provided_key).strip()
            
        try:
            from inventario.models import ConfiguracionTienda
            cfg = ConfiguracionTienda.get_configuracion()
            if cfg and cfg.resend_api_key and cfg.resend_api_key.strip():
                return cfg.resend_api_key.strip()
        except Exception as e:
            logger.error(f"Error consultando resend_api_key en BD: {e}")

        # Respaldo: variable de entorno RESEND_API_KEY (.env.prod) si la BD no tiene clave
        return (getattr(settings, 'RESEND_API_KEY', None) or os.environ.get('RESEND_API_KEY') or '').strip()

    @staticmethod
    def enviar_comprobante(comprobante):
        """
        Envía el XML y PDF de un comprobante autorizado al correo del cliente.
        """
        venta = comprobante.venta
        cliente = venta.cliente

        # 0) Consumidor final: no hay a quién enviar, jamás se llama a Resend
        ident = (getattr(cliente, 'identificacion', '') or '').strip() if cliente else ''
        if not cliente or ident == '9999999999999' or ident.startswith('9999999999'):
            comprobante.email_enviado = False
            comprobante.email_mensaje = "Consumidor final: no se envía correo"
            comprobante.save(update_fields=['email_enviado', 'email_mensaje'])
            return False

        # 1) Sin correo registrado: NO se envía, pero se deja constancia clara
        #    en el monitor (para que agreguen el correo y reenvíen).
        if not cliente or not cliente.email:
            logger.warning(f"Venta {venta.numero_factura} no tiene un cliente con email válido")
            comprobante.email_enviado = False
            comprobante.email_mensaje = "Sin correo registrado"
            comprobante.save(update_fields=['email_enviado', 'email_mensaje'])
            return False

        # 2) API Key de Resend desde la Base de Datos
        api_key = ResendInvoicingService._get_resend_api_key()
        if not api_key:
            logger.error("API Key de Resend no configurada en la Base de Datos")
            comprobante.email_enviado = False
            comprobante.email_mensaje = "Falta configurar la API de correo (Resend)."
            comprobante.save(update_fields=['email_enviado', 'email_mensaje'])
            return False

        resend.api_key = api_key

        attachments = []
        
        # 1. Adjuntar PDF RIDE
        if comprobante.pdf_ride:
            try:
                pdf_path = comprobante.pdf_ride.path
                if os.path.exists(pdf_path):
                    with open(pdf_path, "rb") as f:
                        # Resend SDK espera el contenido codificado en base64
                        pdf_bytes = f.read()
                        attachments.append({
                            "filename": f"Factura_{venta.numero_factura}.pdf",
                            "content": base64.b64encode(pdf_bytes).decode('utf-8')
                        })
                else:
                    logger.error(f"El archivo PDF no existe físicamente: {pdf_path}")
            except Exception as e:
                logger.error(f"Error al leer PDF para adjunto: {str(e)}")

        # 2. Adjuntar XML Autorizado
        if comprobante.xml_autorizado:
            try:
                # Convertir el string XML a bytes y luego a base64
                xml_bytes = comprobante.xml_autorizado.encode('utf-8')
                attachments.append({
                    "filename": f"Factura_{venta.numero_factura}.xml",
                    "content": base64.b64encode(xml_bytes).decode('utf-8')
                })
            except Exception as e:
                logger.error(f"Error al codificar XML para adjunto: {str(e)}")

        # 3. Preparar y enviar el correo
        try:
            # Usar remitente desde settings
            from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', "david.vasquez@vp-motos.com")
            
            # Usar API Key desde settings preferiblemente
            resend.api_key = api_key

            # Renderizar HTML interactivo
            public_base_url = None
            if settings.DEBUG:
                public_base_url = _get_ngrok_url()
            if not public_base_url:
                public_base_url = getattr(settings, 'PUBLIC_BASE_URL', os.getenv('PUBLIC_BASE_URL', 'http://localhost:8001'))

            context = {
                'public_base_url': public_base_url.rstrip('/'),
                'cliente_nombre': cliente.get_nombre_completo(),
                'numero_factura': venta.numero_factura,
                'fecha_emision': venta.fecha_hora.strftime('%d/%m/%Y %H:%M'),
                'total': venta.total,
                'year': timezone.now().year
            }
            html_content = render_to_string('electronic_invoicing/emails/factura_electronica.html', context)

            params = {
                "from": from_email,
                "to": [cliente.email],
                "subject": f"Tu Factura Electrónica VPMotos - {venta.numero_factura}",
                "html": html_content,
                "attachments": attachments
            }
            
            logger.info(f"Intentando enviar email a {cliente.email}...")
            email_response = resend.Emails.send(params)
            logger.info(f"Email enviado exitosamente: {email_response}")
            
            # Guardar éxito en base de datos
            comprobante.email_enviado = True
            comprobante.email_mensaje = f"Enviado (ID: {email_response.get('id', '?')})"
            comprobante.save()

            # Resend avisa del rebote después: se verifica solo, sin que nadie abra el monitor
            try:
                from ..tasks import verificar_estado_correo, _ESPERAS_VERIFICACION
                verificar_estado_correo.apply_async(args=[str(comprobante.pk), 0],
                                                    countdown=_ESPERAS_VERIFICACION[0])
            except Exception as e:
                logger.warning(f"No se pudo programar la verificación del correo: {e}")

            return True
            
        except Exception as e:
            logger.error(f"Error crítico al enviar correo: {str(e)}")
            
            # Guardar error en base de datos para visibilidad
            comprobante.email_enviado = False
            comprobante.email_mensaje = str(e)
            comprobante.save()
            
            return False


    # ------------------------------------------------------------------
    # Estado real del correo (Resend avisa del rebote DESPUÉS del envío)
    # ------------------------------------------------------------------
    @staticmethod
    def _id_correo(comprobante):
        import re
        m = re.search(r'ID: ([0-9a-fA-F-]{36})', comprobante.email_mensaje or '')
        return m.group(1) if m else None

    @staticmethod
    def sincronizar_estado(comprobante, api_key=None):
        """Pregunta a Resend qué pasó con el correo y actualiza el comprobante.

        Devuelve el estado final ('entregado', 'rebotado', 'spam') o None si sigue pendiente."""
        import requests
        email_id = ResendInvoicingService._id_correo(comprobante)
        if not email_id:
            return None
        api_key = api_key or ResendInvoicingService._get_resend_api_key()
        if not api_key:
            return None
        try:
            r = requests.get(f'https://api.resend.com/emails/{email_id}',
                             headers={'Authorization': f'Bearer {api_key}'}, timeout=5)
            if r.status_code != 200:
                return None
            evento = (r.json().get('last_event') or '').lower()
        except Exception as e:
            logger.warning(f"No se pudo consultar el estado del correo {email_id}: {e}")
            return None

        if evento in ('delivered', 'opened', 'clicked'):
            comprobante.email_enviado = True
            comprobante.email_mensaje = f"Entregado (ID: {email_id})"
            estado = 'entregado'
        elif evento in ('bounced', 'suppressed', 'failed'):
            comprobante.email_enviado = False
            comprobante.email_mensaje = (f"Rebotó (ID: {email_id}): el destinatario rechazó el correo "
                                         f"(la dirección no existe o es inválida). Corrígela en el cliente y reenvía.")
            estado = 'rebotado'
        elif evento == 'complained':
            comprobante.email_enviado = False
            comprobante.email_mensaje = f"Marcado como spam por el cliente (ID: {email_id})"
            estado = 'spam'
        else:
            return None  # 'sent', 'delivery_delayed', etc.: aún no hay resultado final
        comprobante.save(update_fields=['email_enviado', 'email_mensaje'])
        return estado

    @staticmethod
    def sincronizar_pendientes(limite=15):
        """Revisa los correos enviados que aún no tienen resultado (para el monitor)."""
        from django.utils import timezone as tz
        import datetime
        from ..models import ComprobanteElectronico
        api_key = ResendInvoicingService._get_resend_api_key()
        if not api_key:
            return 0
        desde = tz.now() - datetime.timedelta(days=7)
        pendientes = (ComprobanteElectronico.objects
                      .filter(email_enviado=True, email_mensaje__startswith='Enviado',
                              fecha_registro__gte=desde)
                      .order_by('-fecha_registro')[:limite])
        cambios = 0
        for c in pendientes:
            if ResendInvoicingService.sincronizar_estado(c, api_key):
                cambios += 1
        return cambios
