from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError


class Sucursal(models.Model):
    """
    Sucursales de VPMOTOS
    Modelo estándar (simplificado de multitenant)
    """
    schema_name = models.CharField(max_length=63, unique=True, default='public')
    
    # Información básica
    codigo = models.CharField(
        max_length=10, 
        unique=True,
        help_text="Código único de la sucursal (ej: QUITO, CAYAMBE)"
    )
    nombre = models.CharField(
        max_length=100, 
        unique=True,
        verbose_name="Nombre de la sucursal"
    )
    nombre_corto = models.CharField(
        max_length=50,
        help_text="Nombre corto para mostrar en reportes y pantallas"
    )
    
    # Ubicación
    direccion = models.CharField(max_length=200)
    ciudad = models.CharField(max_length=100)
    provincia = models.CharField(max_length=100)
    telefono = models.CharField(max_length=20, blank=True, null=True)
    celular = models.CharField(max_length=20, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    
    # Datos fiscales
    ruc = models.CharField(
        max_length=13,
        blank=True,
        null=True,
        help_text="RUC de la sucursal si aplica"
    )
    nombre_comercial = models.CharField(
        max_length=200,
        blank=True,
        null=True
    )
    
    # Configuración
    es_principal = models.BooleanField(
        default=False,
        help_text="Marca esta sucursal como principal/matriz"
    )
    activa = models.BooleanField(default=True)
    
    # Configuración de numeración de documentos
    prefijo_facturas = models.CharField(
        max_length=5,
        blank=True,
        null=True,
        help_text="Prefijo para numeración de facturas (ej: 001)"
    )
    prefijo_ordenes = models.CharField(
        max_length=5,
        blank=True,
        null=True,
        help_text="Prefijo para numeración de órdenes (ej: OT-A)"
    )
    
    # Metadata
    fecha_apertura = models.DateField()
    fecha_cierre = models.DateField(blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _('Sucursal')
        verbose_name_plural = _('Sucursales')
        ordering = ['-es_principal', 'nombre']
        indexes = [
            models.Index(fields=['codigo']),
            models.Index(fields=['activa']),
            models.Index(fields=['es_principal']),
        ]
    
    def __str__(self):
        if self.es_principal:
            return f"{self.nombre} (Matriz)"
        return self.nombre
    
    def save(self, *args, **kwargs):
        # Validar que solo haya una sucursal principal
        if self.es_principal:
            Sucursal.objects.filter(es_principal=True).exclude(pk=self.pk).update(es_principal=False)
        
        # Si no hay ninguna sucursal principal, marcar esta como principal
        if not Sucursal.objects.filter(es_principal=True).exists():
            self.es_principal = True
        
        super().save(*args, **kwargs)
    
    def clean(self):
        """Validaciones del modelo"""
        # Validar que el código solo tenga letras, números y guiones
        import re
        if not re.match(r'^[A-Z0-9_-]+$', self.codigo):
            raise ValidationError({
                'codigo': 'El código solo puede contener letras mayúsculas, números, guiones y guiones bajos'
            })
        
        # Validar que la sucursal principal no pueda ser desactivada
        if not self.activa and self.es_principal:
            raise ValidationError({
                'activa': 'La sucursal principal no puede ser desactivada'
            })
    
    def get_usuarios_count(self):
        """Cuenta usuarios asignados a esta sucursal"""
        return self.usuarios.filter(activo=True).count()
    
    def get_direccion_completa(self):
        """Retorna la dirección completa"""
        return f"{self.direccion}, {self.ciudad}, {self.provincia}"
    
    @classmethod
    def get_sucursal_principal(cls):
        """Obtiene la sucursal principal/matriz"""
        return cls.objects.filter(es_principal=True, activa=True).first()
    
    @classmethod
    def get_sucursales_activas(cls):
        """Obtiene todas las sucursales activas"""
        return cls.objects.filter(activa=True)


class DominioSucursal(models.Model):
    """
    Dominios/subdominios (Mantenido por compatibilidad estructural)
    """
    domain = models.CharField(max_length=253, unique=True)
    tenant = models.ForeignKey(Sucursal, on_delete=models.CASCADE, related_name='dominios')
    is_primary = models.BooleanField(default=True)
    
    class Meta:
        verbose_name = _('Dominio de Sucursal')
        verbose_name_plural = _('Dominios de Sucursales')
    
    def __str__(self):
        return f"{self.domain} → {self.tenant.nombre}"



class ParametroSistema(models.Model):
    """Parámetros de configuración del sistema"""
    nombre = models.CharField(max_length=50, unique=True)
    valor = models.TextField()
    descripcion = models.TextField(blank=True, null=True)
    fecha_modificacion = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _('Parámetro del Sistema')
        verbose_name_plural = _('Parámetros del Sistema')
    
    def __str__(self):
        return f"{self.nombre}: {self.valor}"

# ============================================================
# ASEO DEL BAÑO — rol rotativo con sorteo justo
# ============================================================
from django.conf import settings as _settings


class AseoParticipante(models.Model):
    """Persona que entra al sorteo del aseo. La elige el administrador."""
    usuario = models.OneToOneField(_settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='aseo_participante')
    activo = models.BooleanField(default=True)
    carga_inicial = models.PositiveIntegerField(
        default=0,
        help_text='Turnos que se le cuentan al entrar, para no deberle el pasado a quien llega después.')
    dias_libres = models.JSONField(default=list, blank=True, help_text='Días de la semana en que NO asiste (0=lunes … 5=sábado).')
    agregado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Participante del aseo'
        verbose_name_plural = 'Participantes del aseo'

    def __str__(self):
        return str(self.usuario)


class AseoSorteo(models.Model):
    """Registro inalterable de cada sorteo: qué ciclo cubrió, quién lo lanzó y entre quiénes."""
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    creado_por = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    creado_en = models.DateTimeField(auto_now_add=True)
    participantes = models.JSONField(default=list, help_text='Quiénes entraron y cuánta carga llevaba cada uno.')
    intentos = models.PositiveIntegerField(default=1)
    anulado = models.BooleanField(default=False)
    motivo_anulacion = models.CharField(max_length=200, blank=True)
    anulado_por = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-fecha_inicio']
        verbose_name = 'Sorteo de aseo'
        verbose_name_plural = 'Sorteos de aseo'

    def __str__(self):
        return f'Aseo {self.fecha_inicio:%d/%m} – {self.fecha_fin:%d/%m/%Y}'


class AseoTurno(models.Model):
    PENDIENTE, HECHO, NO_HECHO = 'PENDIENTE', 'HECHO', 'NO_HECHO'
    ESTADOS = [(PENDIENTE, 'Pendiente'), (HECHO, 'Hecho'), (NO_HECHO, 'No se hizo')]

    sorteo = models.ForeignKey(AseoSorteo, on_delete=models.CASCADE, related_name='turnos')
    fecha = models.DateField(unique=True)
    asignado = models.ForeignKey(_settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='aseo_turnos')
    estado = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    hecho_por = models.ForeignKey(_settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='aseo_hechos')
    hecho_en = models.DateTimeField(null=True, blank=True)
    nota = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['fecha']
        verbose_name = 'Turno de aseo'
        verbose_name_plural = 'Turnos de aseo'

    def __str__(self):
        return f'{self.fecha:%d/%m/%Y} · {self.asignado}'
