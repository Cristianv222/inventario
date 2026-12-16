"""
Django settings for vpmotos project.
CONFIGURACIÓN MULTI-SUCURSAL CON DJANGO-TENANTS
"""

from pathlib import Path
import os
import dj_database_url
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-24ps2o^$&m@47b$evbyo5#&by5+y_^fd4-p761zv@h#niikhtn')

DEBUG = os.environ.get('DEBUG', 'True').lower() == 'true'

# ============================================================
# ALLOWED HOSTS
# ============================================================
ALLOWED_HOSTS = ['localhost', '127.0.0.1', 'web', '.ngrok-free.app', '.ngrok.io', '.ngrok-free.dev']

if os.environ.get('ALLOWED_HOSTS'):
    env_hosts = os.environ.get('ALLOWED_HOSTS')
    if env_hosts == '*':
        ALLOWED_HOSTS = ['*']
    else:
        additional_hosts = [host.strip() for host in env_hosts.split(',') if host.strip()]
        ALLOWED_HOSTS.extend(additional_hosts)

if 'RAILWAY_ENVIRONMENT' in os.environ:
    ALLOWED_HOSTS.extend(['*.railway.app', '*.up.railway.app'])

# ============================================================
# CSRF TRUSTED ORIGINS
# ============================================================
CSRF_TRUSTED_ORIGINS = [
    'http://localhost:8000',
    'http://localhost:8001',
    'http://127.0.0.1:8000',
    'http://127.0.0.1:8001',
    'https://*.ngrok-free.app',
    'https://*.ngrok.io',
    'https://*.ngrok-free.dev',
]

if os.environ.get('CSRF_TRUSTED_ORIGINS'):
    extra = [h.strip() for h in os.environ.get('CSRF_TRUSTED_ORIGINS').split(',')]
    CSRF_TRUSTED_ORIGINS.extend(extra)

# NPM maneja SSL, necesitamos confiar en el proxy
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True
USE_X_FORWARDED_PORT = True

# ============================================================
# APPS DEFINITION
# ============================================================
INSTALLED_APPS = [
    'daphne',
    'channels',
    'django.contrib.contenttypes',
    'django.contrib.humanize',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'widget_tweaks',
    'core.apps.CoreConfig',
    'usuarios.apps.UsuariosConfig',
    'inventario.apps.InventarioConfig',
    'clientes.apps.ClientesConfig',
    'ventas.apps.VentasConfig',
    'taller.apps.TallerConfig',
    'compras.apps.ComprasConfig',
    'reportes.apps.ReportesConfig',
    'hardware_integration.apps.HardwareIntegrationConfig',
    'crispy_forms',
    'crispy_bootstrap5',
    'rest_framework',
    'rest_framework.authtoken',
    'electronic_invoicing.apps.ElectronicInvoicingConfig',
    'finanzas.apps.FinanzasConfig',
]

# ============================================================
# MIDDLEWARE
# ============================================================
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'usuarios.middleware.ForzarCambioPasswordMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.middleware.role_middleware.RoleMiddleware',
    'core.middleware.session_timeout_middleware.MidnightLogoutMiddleware',
]

ROOT_URLCONF = 'vpmotos.urls'

# ============================================================
# TEMPLATES
# ============================================================
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.sucursal_actual',
            ],
        },
    },
]

WSGI_APPLICATION = 'vpmotos.wsgi.application'

# ============================================================
# DATABASE
# ============================================================
if 'DATABASE_URL' in os.environ:
    DATABASES = {
        'default': dj_database_url.parse(
            os.environ.get('DATABASE_URL'),
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
    DATABASES['default']['ENGINE'] = 'django.db.backends.postgresql'
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME'),
            'USER': os.environ.get('DB_USER'),
            'PASSWORD': os.environ.get('DB_PASSWORD'),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
        }
    }


# ============================================================
# PASSWORD VALIDATION
# ============================================================
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ============================================================
# INTERNATIONALIZATION
# ============================================================
LANGUAGE_CODE = 'es-ec'
TIME_ZONE = 'America/Guayaquil'
USE_I18N = True
USE_TZ = True

# ============================================================
# STATIC & MEDIA FILES
# ============================================================
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

SITE_URL = os.environ.get('PUBLIC_BASE_URL', 'http://localhost:8001')

if not DEBUG:
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# ============================================================
# DEFAULT PRIMARY KEY
# ============================================================
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ============================================================
# CRISPY FORMS
# ============================================================
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# ============================================================
# CUSTOM USER MODEL
# ============================================================
AUTH_USER_MODEL = 'usuarios.Usuario'

# ============================================================
# VPMOTOS CONFIGURATION
# ============================================================
VPMOTOS_SETTINGS = {
    'COMPANY_NAME': os.environ.get('COMPANY_NAME', 'VPMOTOS - High Voltage'),
    'COMPANY_ADDRESS': os.environ.get('COMPANY_ADDRESS', 'Ecuador Pichincha Cayambe Panamericana E35'),
    'COMPANY_PHONE': os.environ.get('COMPANY_PHONE', '0961278095'),
    'COMPANY_EMAIL': os.environ.get('COMPANY_EMAIL', 'info@vp-motos.com'),
    'COMPANY_TAX_ID': os.environ.get('COMPANY_TAX_ID', '0401234567001'),
    'IVA_PERCENTAGE': float(os.environ.get('IVA_PERCENTAGE', '15.0')),
    'DEFAULT_CURRENCY': os.environ.get('DEFAULT_CURRENCY', 'USD'),
    'MANUAL_SERVICE_PIN': os.environ.get('MANUAL_SERVICE_PIN', '1234'),
}

# ============================================================
# AUTHENTICATION
# ============================================================
LOGIN_URL = 'usuarios:login'
LOGIN_REDIRECT_URL = 'core:dashboard'
LOGOUT_REDIRECT_URL = 'usuarios:login'

# ============================================================
# SECURITY (PRODUCCIÓN)
# ============================================================
if not DEBUG:
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    # SECURE_SSL_REDIRECT = True  # NPM maneja SSL, no activar
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_REFERRER_POLICY = 'same-origin'

if DEBUG:
    print("SETTINGS RELOADED! DEBUG IS", DEBUG, flush=True)
# Clave secreta estática para la API de la Tienda Web (sin necesidad de login)
WEB_API_KEY = os.getenv('WEB_API_KEY', 'vpm_live_secret_key_984102983719827398127398')

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'hardware_integration.auth.CustomTokenAuthentication',
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
}

from datetime import timedelta

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=7),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ROTATE_REFRESH_TOKENS': True,
    'AUTH_HEADER_TYPES': ('Bearer', 'JWT'),
}

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
]

# ============================================================
# CHANNELS & WS CONFIGURATION
# ============================================================
ASGI_APPLICATION = 'vpmotos.asgi.application'

CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            "hosts": [os.environ.get('REDIS_URL', 'redis://localhost:6379/0')],
        },
    },
}

# CACHES CONFIGURATION (EL ESCUDO DE RAM)
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': os.environ.get('REDIS_URL', 'redis://localhost:6379/0').replace('/0', '/1'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        }
    }
}

# ============================================================
# CELERY CONFIGURATION
# ============================================================
CELERY_BROKER_URL = os.environ.get('REDIS_URL', f"redis://{os.environ.get('REDIS_HOST', 'localhost')}:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60  # 30 minutos

# ============================================================
# EMAIL CONFIGURATION (RESEND)
# ============================================================
RESEND_API_KEY = os.environ.get('RESEND_API_KEY')

ANYMAIL = {
    "RESEND_API_KEY": RESEND_API_KEY,
}

EMAIL_BACKEND = "anymail.backends.resend.EmailBackend"
DEFAULT_FROM_EMAIL = "VPMotos <david.vasquez@vp-motos.com>"
SERVER_EMAIL = "david.vasquez@vp-motos.com"

# ============================================================
# GROQ AI CONFIGURATION
# ============================================================
GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '')

# ============================================================
# FINANZAS (ERP) — MOTOR CONTABLE
# ============================================================
# Generación automática de asientos contables desde ventas/gastos.
# Apagado por defecto: mientras sea False, la app finanzas NO altera el
# comportamiento del sistema. Activar solo tras probar en un entorno de prueba.
FINANZAS_CONTABILIDAD_AUTO = os.environ.get(
    'FINANZAS_CONTABILIDAD_AUTO', 'False'
).lower() == 'true'

# Proveedor de IA por entorno: 'claude' en producción; 'groq'/'gemini'/'ollama'
# en desarrollo. La capa de IA (finanzas/services/ai) lo lee de aquí.
AI_PROVIDER = os.environ.get('AI_PROVIDER', 'groq')

# ============================================================
# LOG DE AUDITORIA DE VENTAS (cuadre cobrado = guardado = impreso = enviado al SRI)
# Se ve con:  docker compose logs web | grep AUDITORIA
# ============================================================
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,   # no cambia el comportamiento de los demas loggers
    'formatters': {
        'simple': {'format': '%(asctime)s %(levelname)s %(message)s'},
    },
    'handlers': {
        'consola': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
    },
    'loggers': {
        'ventas.auditoria': {'handlers': ['consola'], 'level': 'INFO', 'propagate': False},
        'whatsapp': {'handlers': ['consola'], 'level': 'INFO', 'propagate': False},
    },
}
