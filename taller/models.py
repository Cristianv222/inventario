from django.db import models
from django.utils.translation import gettext_lazy as _
from django.contrib.auth.models import User
from django.utils import timezone
from django.db.models import Sum, Avg, Count, Q
from decimal import Decimal
from datetime import timedelta
import uuid

# ================== MODELOS DE CONFIGURACIÓN ==================

class EspecialidadTecnica(models.Model):
    """Especialidades técnicas que pueden tener los técnicos"""
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(blank=True, null=True)
    activa = models.BooleanField(default=True)
    
    class Meta:
        verbose_name = _('Especialidad Técnica')
        verbose_name_plural = _('Especialidades Técnicas')
        ordering = ['nombre']
    
    def __str__(self):
        return self.nombre


class CategoriaServicio(models.Model):
    """Categorías de servicios técnicos"""
    nombre = models.CharField(max_length=100, unique=True)
    codigo = models.CharField(max_length=20, unique=True)
    descripcion = models.TextField(blank=True, null=True)
    color = models.CharField(
        max_length=7, 
        default='#007bff', 
        help_text="Color en formato hexadecimal"
    )
    activa = models.BooleanField(default=True)
    requiere_diagnostico = models.BooleanField(default=False)
    tiempo_estimado_horas = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        blank=True, 
        null=True
    )
    
    class Meta:
        verbose_name = _('Categoría de Servicio')
        verbose_name_plural = _('Categorías de Servicios')
        ordering = ['nombre']
    
    def __str__(self):
        return self.nombre
    
    def get_servicios_activos(self):
        """Obtener servicios activos de esta categoría"""
        return self.tipos_servicio.filter(activo=True)


# ================== MODELOS DE PERSONAL ==================

class Tecnico(models.Model):
    """Técnicos que trabajan en el taller"""
    TIPO_IDENTIFICACION_CHOICES = [
        ('CEDULA', 'Cédula'),
        ('RUC', 'RUC'),
        ('PASAPORTE', 'Pasaporte'),
    ]
    
    ESTADO_CHOICES = [
        ('ACTIVO', 'Activo'),
        ('INACTIVO', 'Inactivo'),
        ('VACACIONES', 'En Vacaciones'),
        ('LICENCIA', 'En Licencia'),
    ]
    
    # Información básica
    codigo = models.CharField(
        max_length=20, 
        unique=True, 
        help_text="Código único del técnico"
    )
    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    identificacion = models.CharField(max_length=20, unique=True)
    tipo_identificacion = models.CharField(
        max_length=20, 
        choices=TIPO_IDENTIFICACION_CHOICES,
        default='CEDULA'
    )
    
    # Información de contacto
    telefono = models.CharField(max_length=20, blank=True, null=True)
    celular = models.CharField(max_length=20, blank=True, null=True)
    email = models.EmailField(max_length=100, blank=True, null=True)
    direccion = models.CharField(max_length=200, blank=True, null=True)
    fecha_nacimiento = models.DateField(blank=True, null=True, verbose_name=_('Fecha de Nacimiento'))
    
    # Información laboral
    fecha_ingreso = models.DateField()
    fecha_salida = models.DateField(blank=True, null=True)
    estado = models.CharField(
        max_length=20, 
        choices=ESTADO_CHOICES, 
        default='ACTIVO'
    )
    especialidades = models.ManyToManyField(
        EspecialidadTecnica, 
        blank=True,
        related_name='tecnicos'
    )
    porcentaje_comision = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        default=0, 
        help_text="Porcentaje de comisión por servicios"
    )
    salario_base = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        blank=True,
        null=True
    )

    # Esquema de pago (puede tener comisión, salario, o ambos)
    PERIODICIDAD_CHOICES = [
        ('SEMANAL', 'Semanal'),
        ('QUINCENAL', 'Quincenal'),
        ('MENSUAL', 'Mensual'),
    ]
    gana_comision = models.BooleanField(default=True, help_text='Recibe comisión por servicios')
    gana_salario = models.BooleanField(default=False, help_text='Recibe un salario fijo')
    periodicidad_salario = models.CharField(
        max_length=10, choices=PERIODICIDAD_CHOICES, default='MENSUAL', blank=True,
    )

    # Otros campos
    foto = models.ImageField(upload_to='tecnicos/', blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    usuario = models.OneToOneField(
        'usuarios.Usuario', 
        on_delete=models.SET_NULL, 
        blank=True, 
        null=True
    )
    activo = models.BooleanField(default=True)
    
    class Meta:
        verbose_name = _('Técnico')
        verbose_name_plural = _('Técnicos')
        ordering = ['nombres', 'apellidos']
    
    def __str__(self):
        return f"{self.get_nombre_completo()} ({self.codigo})"
    
    def save(self, *args, **kwargs):
        if not self.codigo:
            # Generar código único
            self.codigo = self._generar_codigo_unico()
        super().save(*args, **kwargs)
    
    def _generar_codigo_unico(self):
        """Generar código único para el técnico"""
        while True:
            codigo = f"TEC-{uuid.uuid4().hex[:6].upper()}"
            if not Tecnico.objects.filter(codigo=codigo).exists():
                return codigo
    
    def get_nombre_completo(self):
        """Obtener nombre completo del técnico"""
        return f"{self.nombres} {self.apellidos}"
    
    def get_ordenes_activas(self):
        """Obtiene las órdenes de trabajo activas del técnico"""
        return self.ordenes_asignadas.filter(
            estado__in=['PENDIENTE', 'EN_PROCESO', 'ESPERANDO_REPUESTOS']
        ).count()
    
    def get_estadisticas_mes(self, mes=None, año=None):
        """Obtiene estadísticas completas del técnico por mes"""
        if not mes:
            mes = timezone.now().month
        if not año:
            año = timezone.now().year
        
        # Órdenes del mes
        ordenes = OrdenTrabajo.objects.filter(
            servicios__tecnico_asignado=self,
            fecha_ingreso__month=mes,
            fecha_ingreso__year=año
        ).distinct()
        
        # Estadísticas
        stats = {
            'total_ordenes': ordenes.count(),
            'ordenes_completadas': ordenes.filter(estado='COMPLETADO').count(),
            'ordenes_entregadas': ordenes.filter(estado='ENTREGADO').count(),
            # mano de obra de los servicios que hizo ESTE técnico (no el total de la orden)
            'total_facturado': ServicioOrden.objects.filter(
                tecnico_asignado=self,
                orden__in=ordenes,
                orden__estado__in=['COMPLETADO', 'ENTREGADO']
            ).aggregate(total=Sum('precio_servicio'))['total'] or 0,
            'promedio_evaluacion': 0,
            'total_servicios': 0,
            'comision_estimada': 0
        }
        
        # Calcular promedio de evaluaciones
        evaluaciones = EvaluacionServicio.objects.filter(
            orden__in=ordenes,
            calificacion_tecnico__isnull=False
        )
        if evaluaciones.exists():
            stats['promedio_evaluacion'] = evaluaciones.aggregate(
                promedio=Avg('calificacion_tecnico')
            )['promedio'] or 0
        
        # Total de servicios realizados
        stats['total_servicios'] = ServicioOrden.objects.filter(
            orden__in=ordenes,
            tecnico_asignado=self
        ).count()
        
        # Comisión estimada
        if self.porcentaje_comision > 0:
            stats['comision_estimada'] = stats['total_facturado'] * (self.porcentaje_comision / 100)
        
        return stats
    
    def get_servicios_mes(self):
        """Alias para get_estadisticas_mes sin parámetros"""
        return self.get_estadisticas_mes()
    
    @property
    def esta_disponible(self):
        """Verificar si el técnico está disponible"""
        return self.estado == 'ACTIVO' and self.activo


# ================== MODELOS DE SERVICIOS ==================

class TipoServicio(models.Model):
    """Tipos de servicios ofrecidos en el taller"""
    NIVEL_DIFICULTAD_CHOICES = [
        ('BASICO', 'Básico'),
        ('INTERMEDIO', 'Intermedio'),
        ('AVANZADO', 'Avanzado'),
        ('EXPERTO', 'Experto'),
    ]
    
    # Información básica
    categoria = models.ForeignKey(
        CategoriaServicio, 
        on_delete=models.CASCADE, 
        related_name='tipos_servicio'
    )
    nombre = models.CharField(max_length=100)
    codigo = models.CharField(max_length=20, unique=True)
    descripcion = models.TextField(blank=True, null=True)
    
    # ✅ CAMBIO 1: Solo un campo de precio
    precio = models.DecimalField(
        max_digits=10, 
        decimal_places=2,
        help_text="Precio total del servicio (sin IVA)"
    )
    
    # El precio se guarda SIN IVA. Si el servicio "incluye IVA", al cobrar se agrega 15% encima
    # (en la orden de trabajo y en el POS). La comisión del técnico se calcula siempre sobre el
    # precio sin IVA, porque el IVA no es ingreso del taller (se paga al SRI).
    incluye_iva = models.BooleanField(
        default=False,
        help_text="Agregar 15% de IVA sobre el precio base al cobrar este servicio"
    )

    # Configuración
    activo = models.BooleanField(default=True)
    tiempo_estimado_horas = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        help_text="Tiempo estimado en horas",
        blank=True,
        null=True
    )
    requiere_repuestos = models.BooleanField(default=False)
    requiere_especialidad = models.ForeignKey(
        EspecialidadTecnica, 
        on_delete=models.SET_NULL, 
        blank=True, 
        null=True
    )
    nivel_dificultad = models.CharField(
        max_length=200, 
        choices=NIVEL_DIFICULTAD_CHOICES, 
        default='BASICO'
    )
    es_personalizable = models.BooleanField(
        default=False,
        help_text="Si se marca, el nombre y precio serán editables al seleccionar este servicio"
    )
    
    # Metadata
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _('Tipo de Servicio')
        verbose_name_plural = _('Tipos de Servicios')
        ordering = ['categoria__nombre', 'nombre']
    
    def __str__(self):
        return f"{self.categoria.nombre} - {self.nombre}"
    
    def get_precio_total(self):
        """Precio base del servicio (sin IVA)"""
        return self.precio

    def get_valor_iva(self):
        """IVA (15%) que se agrega al precio base, si el servicio lo incluye"""
        if not self.incluye_iva:
            return Decimal('0.00')
        return (self.precio * Decimal('0.15')).quantize(Decimal('0.01'))

    def get_precio_con_iva(self):
        return (self.precio + self.get_valor_iva()).quantize(Decimal('0.01'))
    
    def puede_realizar_tecnico(self, tecnico):
        """Verifica si un técnico puede realizar este servicio"""
        if not self.requiere_especialidad:
            return True
        return self.requiere_especialidad in tecnico.especialidades.all()
    
    def get_tecnicos_calificados(self):
        """Obtiene técnicos calificados para este servicio"""
        if not self.requiere_especialidad:
            return Tecnico.objects.filter(estado='ACTIVO', activo=True)
        return Tecnico.objects.filter(
            estado='ACTIVO',
            activo=True,
            especialidades=self.requiere_especialidad
        )


# ================== MODELO PRINCIPAL: ORDEN DE TRABAJO ==================

class ParteMoto(models.Model):
    """Árbol de partes de la moto (zona > parte). Las zonas se dibujan en el SVG de la orden."""
    codigo = models.SlugField(max_length=40, unique=True)
    nombre = models.CharField(max_length=80)
    padre = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='hijos')
    palabras_clave = models.TextField(blank=True, default='', help_text='Cómo lo dice el cliente, separado por comas')
    palabras_producto = models.CharField(max_length=200, blank=True, default='',
                                         help_text='Qué buscar en el inventario para esta parte, separado por comas')
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['orden', 'nombre']
        verbose_name = 'Parte de la moto'
        verbose_name_plural = 'Partes de la moto'

    def __str__(self):
        return self.nombre


class OrdenTrabajo(models.Model):
    """Órdenes de trabajo del taller"""
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente'),
        ('EN_PROCESO', 'En Proceso'),
        ('ESPERANDO_REPUESTOS', 'Esperando Repuestos'),
        ('ESPERANDO_APROBACION', 'Esperando Aprobación'),
        ('COMPLETADO', 'Completado'),
        ('ENTREGADO', 'Entregado'),
        ('CANCELADO', 'Cancelado'),
    ]
    
    PRIORIDAD_CHOICES = [
        ('BAJA', 'Baja'),
        ('NORMAL', 'Normal'),
        ('ALTA', 'Alta'),
        ('URGENTE', 'Urgente'),
    ]
    
    NIVEL_COMBUSTIBLE_CHOICES = [
        ('VACIO', 'Vacío'),
        ('1/4', '1/4 de tanque'),
        ('1/2', '1/2 tanque'),
        ('3/4', '3/4 de tanque'),
        ('LLENO', 'Lleno'),
    ]
    
    # Información básica
    numero_orden = models.CharField(max_length=20, unique=True)
    cliente = models.ForeignKey(
        'clientes.Cliente', 
        on_delete=models.PROTECT, 
        related_name='ordenes_trabajo'
    )
    
    # Información de la motocicleta (como texto)
    moto_marca = models.CharField(max_length=100, verbose_name="Marca")
    moto_modelo = models.CharField(max_length=100, verbose_name="Modelo")
    moto_cilindraje = models.CharField(
        max_length=50, 
        blank=True, 
        null=True, 
        verbose_name="Cilindraje"
    )
    moto_color = models.CharField(
        max_length=50, 
        blank=True, 
        null=True, 
        verbose_name="Color"
    )
    moto_placa = models.CharField(max_length=20, verbose_name="Placa")
    moto_año = models.CharField(
        max_length=4,
        blank=True,
        null=True,
        verbose_name="Año"
    )
    
    # Asignación de técnicos
    tecnico_principal = models.ForeignKey(
        Tecnico, 
        on_delete=models.PROTECT, 
        related_name='ordenes_asignadas'
    )
    tecnicos_apoyo = models.ManyToManyField(
        Tecnico, 
        blank=True, 
        related_name='ordenes_apoyo'
    )
    
    # Fechas importantes
    fecha_ingreso = models.DateTimeField(auto_now_add=True)
    fecha_prometida = models.DateTimeField(blank=True, null=True)
    fecha_completado = models.DateTimeField(blank=True, null=True)
    fecha_entrega = models.DateTimeField(blank=True, null=True)
    
    # Detalles del servicio
    motivo_ingreso = models.TextField(
        help_text="Motivo por el que ingresa la moto"
    )
    diagnostico_inicial = models.TextField(blank=True, null=True)
    partes_moto = models.ManyToManyField('taller.ParteMoto', blank=True, related_name='ordenes',
                                         verbose_name='Partes de la moto a trabajar')
    diagnostico_final = models.TextField(blank=True, null=True)
    trabajo_realizado = models.TextField(blank=True, null=True)
    observaciones_tecnico = models.TextField(blank=True, null=True)
    observaciones_cliente = models.TextField(blank=True, null=True)
    
    # Estado y prioridad
    estado = models.CharField(
        max_length=25, 
        choices=ESTADO_CHOICES, 
        default='PENDIENTE'
    )
    prioridad = models.CharField(
        max_length=20, 
        choices=PRIORIDAD_CHOICES, 
        default='NORMAL'
    )
    # Orden manual en el tablero de pendientes (se arrastra). Sin valor = orden nueva, aparece arriba.
    posicion_manual = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    
    # Información técnica
    kilometraje_entrada = models.PositiveIntegerField(blank=True, null=True)
    kilometraje_salida = models.PositiveIntegerField(blank=True, null=True)
    nivel_combustible = models.CharField(
        max_length=20, 
        choices=NIVEL_COMBUSTIBLE_CHOICES, 
        blank=True, 
        null=True
    )
    
    # Precios y facturación
    precio_mano_obra = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0
    )
    precio_repuestos = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0
    )
    precio_total = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0
    )
    anticipo = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0
    )
    saldo_pendiente = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0
    )
    
    # Control
    usuario_creacion = models.ForeignKey(
        'usuarios.Usuario', 
        on_delete=models.PROTECT, 
        related_name='ordenes_creadas'
    )
    facturado = models.BooleanField(default=False)
    # Comisión del técnico: marca si este trabajo ya fue incluido en un pago.
    comision_liquidada = models.BooleanField(default=False)
    pago_comision = models.ForeignKey(
        'taller.PagoTecnico', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='trabajos',
    )
    venta = models.ForeignKey(
        'ventas.Venta',
        on_delete=models.SET_NULL,
        blank=True, 
        null=True
    )
    
    # Metadata
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _('Orden de Trabajo')
        verbose_name_plural = _('Órdenes de Trabajo')
        ordering = ['-fecha_ingreso']
        permissions = [
            ('reabrir_ordentrabajo', 'Permitir reabrir órdenes de trabajo'),
        ]
        indexes = [
            models.Index(fields=['numero_orden']),
            models.Index(fields=['estado']),
            models.Index(fields=['fecha_ingreso']),
            models.Index(fields=['cliente']),
        ]
    
    def __str__(self):
        return f"{self.numero_orden} - {self.moto_placa} ({self.cliente.nombres})"
    
    def save(self, *args, **kwargs):
        # Generar número de orden si no existe
        if not self.numero_orden:
            self.numero_orden = self._generar_numero_orden()
        
        # Calcular saldo pendiente
        self.saldo_pendiente = self.precio_total - self.anticipo
        
        # Actualizar fechas según estado
        if self.estado == 'COMPLETADO' and not self.fecha_completado:
            self.fecha_completado = timezone.now()
        
        if self.estado == 'ENTREGADO' and not self.fecha_entrega:
            self.fecha_entrega = timezone.now()
        
        super().save(*args, **kwargs)
    
    def _generar_numero_orden(self):
        """Generar número de orden único"""
        año = timezone.now().year
        mes = timezone.now().month
        
        # Obtener el último número del mes
        ultima_orden = OrdenTrabajo.objects.filter(
            fecha_ingreso__year=año,
            fecha_ingreso__month=mes
        ).order_by('-numero_orden').first()
        
        if ultima_orden and ultima_orden.numero_orden.startswith(f"OT-{año}{mes:02d}"):
            # Extraer el número secuencial
            try:
                ultimo_numero = int(ultima_orden.numero_orden.split('-')[-1])
                siguiente_numero = ultimo_numero + 1
            except ValueError:
                siguiente_numero = 1
        else:
            siguiente_numero = 1
        
        return f"OT-{año}{mes:02d}-{siguiente_numero:04d}"
    
    def get_tiempo_transcurrido(self):
        """Obtiene el tiempo transcurrido desde el ingreso"""
        if self.fecha_completado:
            return self.fecha_completado - self.fecha_ingreso
        return timezone.now() - self.fecha_ingreso
    
    def get_dias_transcurridos(self):
        """Obtiene los días transcurridos"""
        tiempo = self.get_tiempo_transcurrido()
        return tiempo.days
    
    def actualizar_precios(self):
        """Actualiza los precios basado en servicios y repuestos"""
        # Calcular total de servicios
        servicios_total = self.servicios.aggregate(
            total=Sum('precio_servicio')
        )['total'] or Decimal('0.00')
        
        # Calcular total de repuestos
        repuestos_total = self.repuestos_utilizados.aggregate(
            total=Sum('subtotal')
        )['total'] or Decimal('0.00')
        
        # Actualizar precios
        self.precio_mano_obra = servicios_total
        self.precio_repuestos = repuestos_total
        self.precio_total = self.precio_mano_obra + self.precio_repuestos
        self.saldo_pendiente = self.precio_total - self.anticipo
        
        self.save(update_fields=[
            'precio_mano_obra', 'precio_repuestos', 
            'precio_total', 'saldo_pendiente'
        ])

    def puede_completarse(self):
        """Verifica si la orden puede marcarse como completada"""
        return (
            self.estado in ['PENDIENTE', 'EN_PROCESO'] and
            self.servicios.exists()
        )
    
    def puede_entregarse(self):
        """Verifica si la orden puede entregarse"""
        return (
            self.estado == 'COMPLETADO' and
            self.saldo_pendiente <= 0
        )
    
    def marcar_completada(self, usuario=None):
        """Marca la orden como completada"""
        if self.puede_completarse():
            self.estado = 'COMPLETADO'
            self.fecha_completado = timezone.now()
            self.save()
            
            # Crear seguimiento
            if usuario:
                SeguimientoOrden.objects.create(
                    orden=self,
                    usuario=usuario,
                    estado_anterior=self.estado,
                    estado_nuevo='COMPLETADO',
                    observaciones='Orden marcada como completada'
                )
            return True
        return False
    
    def marcar_entregada(self, usuario=None):
        """Marca la orden como entregada"""
        if self.puede_entregarse():
            self.estado = 'ENTREGADO'
            self.fecha_entrega = timezone.now()
            self.save()
            
            # Crear seguimiento
            if usuario:
                SeguimientoOrden.objects.create(
                    orden=self,
                    usuario=usuario,
                    estado_anterior='COMPLETADO',
                    estado_nuevo='ENTREGADO',
                    observaciones='Orden entregada al cliente'
                )
            return True
        return False
    
    def get_resumen_moto(self):
        """Obtiene un resumen de la información de la moto"""
        partes = [self.moto_marca, self.moto_modelo]
        if self.moto_cilindraje:
            partes.append(self.moto_cilindraje)
        return ' '.join(partes)
    
    def get_color_prioridad(self):
        """Retorna el color según la prioridad"""
        colores = {
            'BAJA': '#28a745',      # Verde
            'NORMAL': '#17a2b8',    # Azul
            'ALTA': '#ffc107',      # Amarillo
            'URGENTE': '#dc3545',   # Rojo
        }
        return colores.get(self.prioridad, '#6c757d')
    
    def get_porcentaje_completado(self):
        """Calcula el porcentaje de servicios completados"""
        total_servicios = self.servicios.count()
        if total_servicios == 0:
            return 0
        
        servicios_completados = self.servicios.filter(completado=True).count()
        return int((servicios_completados / total_servicios) * 100)

    # --- IVA (15%) de la orden, con las MISMAS reglas del POS:
    #   - REPUESTOS: el precio del producto ya es FINAL (trae el IVA adentro si el producto tiene
    #     "Incluye IVA"). El IVA no se suma: solo se separa para mostrarlo, igual que el POS.
    #   - SERVICIOS: el precio es la base; si el servicio tiene "incluye IVA" se SUMA 15% encima.
    # Lo guardado (precio_mano_obra, precio_repuestos, precio_total) son los precios tal cual se ingresan.
    def _repuestos_con_iva_incluido(self):
        total = Decimal('0')
        for r in self.repuestos_utilizados.select_related('producto'):
            if r.producto.incluye_iva:
                total += r.subtotal or Decimal('0')
        return total

    @property
    def iva_repuestos(self):
        """IVA que YA viene incluido en el precio de los repuestos (solo para mostrar)."""
        final = self._repuestos_con_iva_incluido()
        return (final - final / Decimal('1.15')).quantize(Decimal('0.01'))

    @property
    def base_repuestos(self):
        """Repuestos sin el IVA incluido (el 'Subtotal productos' del POS)."""
        return ((self.precio_repuestos or Decimal('0')) - self.iva_repuestos).quantize(Decimal('0.01'))

    @property
    def iva_servicios(self):
        base = self.servicios.filter(aplica_iva=True).aggregate(t=Sum('precio_servicio'))['t'] or Decimal('0')
        return (base * Decimal('0.15')).quantize(Decimal('0.01'))

    @property
    def mano_obra_con_iva(self):
        return ((self.precio_mano_obra or Decimal('0')) + self.iva_servicios).quantize(Decimal('0.01'))

    @property
    def repuestos_con_iva(self):
        # El precio de los repuestos ya es final: no se le suma nada.
        return (self.precio_repuestos or Decimal('0')).quantize(Decimal('0.01'))

    @property
    def subtotal_sin_iva(self):
        return ((self.precio_mano_obra or Decimal('0')) + self.base_repuestos).quantize(Decimal('0.01'))

    @property
    def total_con_iva(self):
        return (self.mano_obra_con_iva + self.repuestos_con_iva).quantize(Decimal('0.01'))

    @property
    def saldo_con_iva(self):
        return (self.total_con_iva - self.anticipo).quantize(Decimal('0.01'))

    def get_subtotal_servicios(self):
        return self.precio_mano_obra

    def get_subtotal_repuestos(self):
        return self.base_repuestos          # sin el IVA incluido

    def get_subtotal(self):
        return self.subtotal_sin_iva        # sin IVA: subtotal + IVA = total

    def get_porcentaje_iva(self):
        return Decimal('15.00') if self.get_valor_iva() > 0 else Decimal('0.00')

    def get_valor_iva(self):
        return (self.iva_servicios + self.iva_repuestos).quantize(Decimal('0.01'))

    def generar_cotizacion_data(self):
        return {
            'orden': self,
            'servicios': self.servicios.all(),
            'repuestos': self.repuestos_utilizados.all(),
            'totales': {
                'subtotal_servicios': self.get_subtotal_servicios(),
                'subtotal_repuestos': self.get_subtotal_repuestos(),
                'subtotal': self.get_subtotal(),
                'porcentaje_iva': self.get_porcentaje_iva(),
                'valor_iva': self.get_valor_iva(),
                'total': self.total_con_iva
            }
        }

# ================== MODELOS RELACIONADOS CON ORDENES ==================

class ServicioOrden(models.Model):
    """Servicios específicos incluidos en una orden de trabajo"""
    orden = models.ForeignKey(
        OrdenTrabajo, 
        on_delete=models.CASCADE, 
        related_name='servicios'
    )
    tipo_servicio = models.ForeignKey(
        TipoServicio, 
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )
    nombre_servicio_personalizado = models.CharField(
        max_length=200, 
        blank=True, 
        null=True,
        help_text="Nombre personalizado para servicios genéricos"
    )
    tecnico_asignado = models.ForeignKey(
        Tecnico, 
        on_delete=models.PROTECT, 
        blank=True, 
        null=True
    )
    
    # ✅ CAMBIO 3: Solo un campo de precio
    precio_servicio = models.DecimalField(
        max_digits=10, 
        decimal_places=2,
        help_text="Precio del servicio en esta orden"
    )
    
    # Copia del "incluye IVA" del servicio al agregarlo a la orden: así, si después se cambia
    # el servicio en el catálogo, las órdenes ya creadas no cambian de precio.
    # None = orden anterior a esta función (se trata como sin IVA).
    aplica_iva = models.BooleanField(null=True, blank=True, default=None)

    # Control de tiempo
    tiempo_estimado = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        help_text="Tiempo estimado en horas"
    )
    tiempo_real = models.DecimalField(
        max_digits=5, 
        decimal_places=2, 
        blank=True, 
        null=True, 
        help_text="Tiempo real empleado"
    )
    fecha_inicio = models.DateTimeField(blank=True, null=True)
    fecha_fin = models.DateTimeField(blank=True, null=True)
    
    # Estado del servicio
    completado = models.BooleanField(default=False)
    observaciones = models.TextField(blank=True, null=True)
    requiere_aprobacion = models.BooleanField(default=False)
    aprobado_cliente = models.BooleanField(default=True)
    
    # Metadata
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _('Servicio de Orden')
        verbose_name_plural = _('Servicios de Orden')
        ordering = ['tipo_servicio__nombre']
    
    def __str__(self):
        return f"{self.orden.numero_orden} - {self.tipo_servicio.nombre}"
    
    @property
    def precio_total(self):
        """Nombre antiguo del precio (sin IVA). Varias pantallas aún lo leen: sin esto salían vacías."""
        return self.precio_servicio

    @property
    def precio_con_iva(self):
        return (self.precio_servicio or Decimal('0')) + self.iva_valor

    @property
    def con_iva(self):
        return bool(self.aplica_iva)

    @property
    def iva_valor(self):
        if not self.con_iva:
            return Decimal('0.00')
        return ((self.precio_servicio or Decimal('0')) * Decimal('0.15')).quantize(Decimal('0.01'))

    def save(self, *args, **kwargs):
        if self.pk is None and self.aplica_iva is None:
            self.aplica_iva = bool(self.tipo_servicio and self.tipo_servicio.incluye_iva)
        # Establecer precio por defecto si no está definido y hay tipo de servicio
        if not self.precio_servicio:
            if self.tipo_servicio:
                self.precio_servicio = self.tipo_servicio.precio
            else:
                self.precio_servicio = Decimal('0.00')
        
        if not self.tiempo_estimado:
            horas = self.tipo_servicio.tiempo_estimado_horas if self.tipo_servicio else None
            # Si el servicio no tiene tiempo definido, usar 0.50 h (la columna no admite null)
            self.tiempo_estimado = horas if horas else Decimal('0.50')
        
        # El técnico de cada servicio se elige explícitamente. Ya NO se asigna en silencio el técnico
        # responsable de la orden: ese es solo de referencia y no recibe comisión por servicios de otros.
        
        super().save(*args, **kwargs)
        
        # Actualizar precios de la orden
        self.orden.actualizar_precios()
    
    def delete(self, *args, **kwargs):
        orden = self.orden
        resultado = super().delete(*args, **kwargs)
        orden.actualizar_precios()   # el total de la orden debe bajar al quitar el servicio
        return resultado

    def iniciar_servicio(self):
        """Marca el inicio del servicio"""
        if not self.fecha_inicio:
            self.fecha_inicio = timezone.now()
            self.save()
            return True
        return False
    
    def finalizar_servicio(self):
        """Marca el fin del servicio"""
        if self.fecha_inicio and not self.fecha_fin:
            self.fecha_fin = timezone.now()
            self.completado = True
            
            # Calcular tiempo real
            tiempo_transcurrido = self.fecha_fin - self.fecha_inicio
            self.tiempo_real = Decimal(tiempo_transcurrido.total_seconds() / 3600)
            
            self.save()
            return True
        return False


class RepuestoOrden(models.Model):
    """Repuestos utilizados en una orden de trabajo"""
    orden = models.ForeignKey(
        OrdenTrabajo, 
        on_delete=models.CASCADE, 
        related_name='repuestos_utilizados'
    )
    producto = models.ForeignKey(
        'inventario.Producto', 
        on_delete=models.PROTECT
    )
    nombre_personalizado = models.CharField(max_length=200, blank=True, null=True)
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    servicio_asociado = models.ForeignKey(
        ServicioOrden, 
        on_delete=models.SET_NULL, 
        blank=True, 
        null=True
    )
    observaciones = models.TextField(blank=True, null=True)
    
    # Metadata
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = _('Repuesto de Orden')
        verbose_name_plural = _('Repuestos de Orden')
        ordering = ['producto__nombre']
    
    def __str__(self):
        nombre = self.nombre_personalizado or self.producto.nombre
        return f"{self.orden.numero_orden} - {nombre} x{self.cantidad}"
    
    def save(self, *args, **kwargs):
        # Calcular subtotal
        self.subtotal = self.cantidad * self.precio_unitario
        super().save(*args, **kwargs)
        
        # Actualizar precios de la orden
        self.orden.actualizar_precios()
    
    def delete(self, *args, **kwargs):
        orden = self.orden
        resultado = super().delete(*args, **kwargs)
        orden.actualizar_precios()   # el total de la orden debe bajar al quitar el repuesto
        return resultado

    def get_subtotal_con_iva(self):
        """Calcula el subtotal con IVA"""
        return self.subtotal * Decimal('1.15')  # 15% IVA


class SeguimientoOrden(models.Model):
    """Seguimiento de cambios en las órdenes de trabajo"""
    orden = models.ForeignKey(
        OrdenTrabajo, 
        on_delete=models.CASCADE, 
        related_name='seguimientos'
    )
    usuario = models.ForeignKey(
        'usuarios.Usuario', 
        on_delete=models.PROTECT
    )
    fecha_hora = models.DateTimeField(auto_now_add=True)
    estado_anterior = models.CharField(
        max_length=25, 
        choices=OrdenTrabajo.ESTADO_CHOICES, 
        blank=True, 
        null=True
    )
    estado_nuevo = models.CharField(
        max_length=25, 
        choices=OrdenTrabajo.ESTADO_CHOICES
    )
    observaciones = models.TextField(blank=True, null=True)
    
    class Meta:
        verbose_name = _('Seguimiento de Orden')
        verbose_name_plural = _('Seguimientos de Órdenes')
        ordering = ['-fecha_hora']
    
    def __str__(self):
        return f"{self.orden.numero_orden} - {self.estado_nuevo} ({self.fecha_hora.strftime('%d/%m/%Y %H:%M')})"


# ================== MODELOS DE CITAS Y EVALUACIONES ==================

class CitaTaller(models.Model):
    """Citas programadas para el taller"""
    ESTADO_CHOICES = [
        ('PROGRAMADA', 'Programada'),
        ('CONFIRMADA', 'Confirmada'),
        ('EN_CURSO', 'En Curso'),
        ('COMPLETADA', 'Completada'),
        ('CANCELADA', 'Cancelada'),
        ('NO_ASISTIO', 'No Asistió'),
    ]
    
    cliente = models.ForeignKey(
        'clientes.Cliente', 
        on_delete=models.CASCADE, 
        related_name='citas_taller'
    )
    moto_descripcion = models.CharField(
        max_length=200,
        blank=True,  # CORREGIDO: Permitir valores en blanco
        null=True,   # CORREGIDO: Permitir valores nulos
        help_text="Marca, modelo y placa de la moto"
    )
    tecnico_preferido = models.ForeignKey(
        Tecnico, 
        on_delete=models.SET_NULL, 
        blank=True, 
        null=True
    )
    
    fecha_hora = models.DateTimeField()
    duracion_estimada = models.PositiveIntegerField(
        default=60, 
        help_text="Duración estimada en minutos"
    )
    
    motivo = models.TextField(help_text="Motivo de la cita")
    observaciones = models.TextField(blank=True, null=True)
    
    estado = models.CharField(
        max_length=20, 
        choices=ESTADO_CHOICES, 
        default='PROGRAMADA'
    )
    
    # Recordatorios
    recordatorio_enviado = models.BooleanField(default=False)
    fecha_recordatorio = models.DateTimeField(blank=True, null=True)
    
    # Control
    usuario_creacion = models.ForeignKey(
        'usuarios.Usuario', 
        on_delete=models.PROTECT
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    orden_trabajo = models.OneToOneField(
        OrdenTrabajo, 
        on_delete=models.SET_NULL, 
        blank=True, 
        null=True
    )
    
    class Meta:
        verbose_name = _('Cita de Taller')
        verbose_name_plural = _('Citas de Taller')
        ordering = ['fecha_hora']
    
    def __str__(self):
        return f"{self.cliente.nombres} - {self.fecha_hora.strftime('%d/%m/%Y %H:%M')}"
    
    def puede_crear_orden(self):
        """Verifica si se puede crear una orden de trabajo desde esta cita"""
        return (
            self.estado in ['CONFIRMADA', 'EN_CURSO'] and 
            not self.orden_trabajo
        )
    
    def esta_proxima(self):
        """Verifica si la cita está próxima (dentro de 24 horas)"""
        ahora = timezone.now()
        return (
            self.fecha_hora > ahora and 
            self.fecha_hora <= ahora + timedelta(hours=24)
        )
    
    def enviar_recordatorio(self):
        """Marca que se envió el recordatorio"""
        self.recordatorio_enviado = True
        self.fecha_recordatorio = timezone.now()
        self.save()


class EvaluacionServicio(models.Model):
    """Evaluaciones de servicio por parte de los clientes"""
    orden = models.OneToOneField(
        OrdenTrabajo, 
        on_delete=models.CASCADE, 
        related_name='evaluacion'
    )
    
    # Calificaciones
    calificacion_general = models.PositiveIntegerField(
        choices=[(i, i) for i in range(1, 6)], 
        help_text="Calificación de 1 a 5"
    )
    calificacion_tecnico = models.PositiveIntegerField(
        choices=[(i, i) for i in range(1, 6)], 
        blank=True, 
        null=True
    )
    calificacion_tiempo = models.PositiveIntegerField(
        choices=[(i, i) for i in range(1, 6)], 
        blank=True, 
        null=True
    )
    calificacion_precio = models.PositiveIntegerField(
        choices=[(i, i) for i in range(1, 6)], 
        blank=True, 
        null=True
    )
    
    comentarios = models.TextField(blank=True, null=True)
    recomendaria = models.BooleanField(default=True)
    
    fecha_evaluacion = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = _('Evaluación de Servicio')
        verbose_name_plural = _('Evaluaciones de Servicio')
        ordering = ['-fecha_evaluacion']
    
    def __str__(self):
        return f"{self.orden.numero_orden} - {self.calificacion_general} estrellas"
    
    def get_promedio_calificacion(self):
        """Calcula el promedio de todas las calificaciones"""
        calificaciones = [self.calificacion_general]
        
        if self.calificacion_tecnico:
            calificaciones.append(self.calificacion_tecnico)
        if self.calificacion_tiempo:
            calificaciones.append(self.calificacion_tiempo)
        if self.calificacion_precio:
            calificaciones.append(self.calificacion_precio)
        
        return sum(calificaciones) / len(calificaciones)

# ================== CUENTA DEL TÉCNICO (comisiones / adelantos / pagos) ==================

class PagoTecnico(models.Model):
    """Liquidación semanal de comisión de un técnico.

    Cubre una semana laboral (Lunes–Sábado). Al liquidar se marcan como
    pagados todos los servicios (DetalleVenta + OrdenTrabajo) de esa semana
    y se descuentan los adelantos pendientes.
    monto_pagado = comision_bruta − adelantos_descontados
    """
    tecnico = models.ForeignKey(
        'taller.Tecnico', on_delete=models.CASCADE, related_name='pagos',
    )
    # Semana que cubre este pago (Lunes a Sábado)
    semana_inicio = models.DateField(null=True, blank=True, help_text='Lunes de la semana liquidada')
    semana_fin    = models.DateField(null=True, blank=True, help_text='Sábado de la semana liquidada')

    fecha = models.DateTimeField(auto_now_add=True)
    comision_bruta = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    adelantos_descontados = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    consumos_descontados = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    TIPO_CHOICES = [('COMISION', 'Comisión'), ('SALARIO', 'Salario')]
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES, default='COMISION')
    salario_bruto = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    monto_pagado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    num_trabajos = models.PositiveIntegerField(default=0)
    porcentaje_comision = models.DecimalField(max_digits=5, decimal_places=2, default=50,
                                              help_text='% comisión aplicado en esta liquidación')
    descripcion = models.CharField(max_length=255, blank=True)
    usuario_registro = models.ForeignKey(
        'usuarios.Usuario', on_delete=models.SET_NULL, null=True, blank=True,
    )

    class Meta:
        ordering = ['-semana_inicio', '-fecha']
        verbose_name = 'Liquidación semanal de técnico'
        verbose_name_plural = 'Liquidaciones semanales de técnicos'

    def __str__(self):
        if self.semana_inicio:
            return f'Semana {self.semana_inicio:%d/%m/%Y} · {self.tecnico} · ${self.monto_pagado}'
        return f'Pago {self.tecnico} - ${self.monto_pagado} ({self.fecha:%d/%m/%Y})'

    @property
    def semana_label(self):
        if self.semana_inicio and self.semana_fin:
            return f'{self.semana_inicio:%d/%m/%Y} – {self.semana_fin:%d/%m/%Y}'
        return '—'


class AdelantoTecnico(models.Model):
    """Adelanto / dinero entregado a un técnico, a descontar cuando cobre."""
    tecnico = models.ForeignKey(
        'taller.Tecnico', on_delete=models.CASCADE, related_name='adelantos',
    )
    fecha = models.DateTimeField(auto_now_add=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    descripcion = models.CharField(max_length=255, blank=True)
    usuario_registro = models.ForeignKey(
        'usuarios.Usuario', on_delete=models.SET_NULL, null=True, blank=True,
    )
    # Lo ya descontado en liquidaciones (permite cobros parciales)
    abonado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    liquidado = models.BooleanField(default=False)
    pago = models.ForeignKey(
        'taller.PagoTecnico', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='adelantos',
    )

    @property
    def saldo(self):
        return (self.monto or Decimal('0')) - (self.abonado or Decimal('0'))

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Adelanto a técnico'
        verbose_name_plural = 'Adelantos a técnicos'

    def __str__(self):
        estado = 'liquidado' if self.liquidado else 'pendiente'
        return f'Adelanto {self.tecnico} - ${self.monto} ({estado})'


class ConsumoTecnico(models.Model):
    """Producto del inventario que el técnico se lleva "a cuenta".

    Descuenta stock al registrarse y queda como deuda del técnico, que se
    descuenta (total o parcialmente) cuando se le liquida la comisión.
    """
    tecnico = models.ForeignKey(
        'taller.Tecnico', on_delete=models.CASCADE, related_name='consumos',
    )
    producto = models.ForeignKey(
        'inventario.Producto', on_delete=models.PROTECT, related_name='consumos_tecnico',
    )
    fecha = models.DateTimeField(auto_now_add=True)
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    descripcion = models.CharField(max_length=255, blank=True)
    usuario_registro = models.ForeignKey(
        'usuarios.Usuario', on_delete=models.SET_NULL, null=True, blank=True,
    )
    abonado = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    liquidado = models.BooleanField(default=False)
    anulado = models.BooleanField(default=False)
    pago = models.ForeignKey(
        'taller.PagoTecnico', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='consumos',
    )

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Consumo de inventario del técnico'
        verbose_name_plural = 'Consumos de inventario de técnicos'

    @property
    def saldo(self):
        return (self.total or Decimal('0')) - (self.abonado or Decimal('0'))

    def __str__(self):
        return f'{self.tecnico} - {self.producto} x{self.cantidad} (${self.total})'
