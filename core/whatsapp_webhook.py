"""Webhook de WhatsApp Business (Meta Cloud API).

GET  -> verificación que hace Meta al guardar la URL (compara el token de verificación).
POST -> mensajes entrantes y estados de entrega. Por ahora solo se registran; el bot se conecta después.
"""
import hashlib
import hmac
import json
import logging
import os

from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt

logger = logging.getLogger('whatsapp')


def _config():
    """Credenciales de WhatsApp guardadas en la base de datos (Configuración de tienda)."""
    try:
        from inventario.models import ConfiguracionTienda
        return ConfiguracionTienda.get_configuracion()
    except Exception:
        return None


def _valor(campo, env):
    c = _config()
    return (getattr(c, campo, '') if c else '') or os.environ.get(env, '')


def _firma_valida(request):
    """Si hay secreto de la app configurado, exige que el POST venga firmado por Meta."""
    secreto = _valor('whatsapp_app_secret', 'WHATSAPP_APP_SECRET')
    if not secreto:
        return True          # aún sin configurar: se acepta (solo en la etapa de pruebas)
    recibida = request.headers.get('X-Hub-Signature-256', '')
    esperada = 'sha256=' + hmac.new(secreto.encode(), request.body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(recibida, esperada)


@csrf_exempt
def webhook(request):
    if request.method == 'GET':
        token = _valor('whatsapp_verify_token', 'WHATSAPP_VERIFY_TOKEN')
        if (token and request.GET.get('hub.mode') == 'subscribe'
                and hmac.compare_digest(request.GET.get('hub.verify_token', ''), token)):
            return HttpResponse(request.GET.get('hub.challenge', ''), content_type='text/plain')
        return HttpResponseForbidden('Token de verificación inválido')

    if request.method == 'POST':
        if not _firma_valida(request):
            return HttpResponseForbidden('Firma inválida')
        try:
            payload = json.loads(request.body or '{}')
        except ValueError:
            return HttpResponse(status=400)
        logger.info('WhatsApp webhook: %s', json.dumps(payload, ensure_ascii=False)[:2000])
        return HttpResponse('ok')          # Meta exige 200 rápido; si no, reintenta

    return HttpResponse(status=405)
