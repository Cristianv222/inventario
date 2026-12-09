"""
Motor contable (partida doble) del ERP de Finanzas.

Fuente de la verdad de los estados financieros: los asientos contables.
Reglas de oro:
  - Todo asiento debe cuadrar (suma Debe == suma Haber).
  - La contabilidad se calcula con lógica determinista, nunca con IA.
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone

CERO = Decimal('0.00')


# ═══════════════════════════════════════════════════════════════════════════
#  NÓMINA — Empleados (usuarios que no son técnicos)
# ═══════════════════════════════════════════════════════════════════════════

class ConfigPagoEmpleado(models.Model):
    """Esquema de pago para empleados que NO son técnicos de taller."""

    PERIODICIDAD_CHOICES = [
        ('SEMANAL', 'Semanal'),
        ('QUINCENAL', 'Quincenal'),
        ('MENSUAL', 'Mensual'),
    ]

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='config_pago',
    )
    salario_base = models.DecimalField(max_digits=10, decimal_places=2, default=CERO)
    periodicidad = models.CharField(
        max_length=10, choices=PERIODICIDAD_CHOICES, default='MENSUAL',
    )
    activo = models.BooleanField(default=True)
    cargo = models.CharField(max_length=100, blank=True, help_text='Ej: Recepcionista, Vendedor')

    class Meta:
        verbose_name = 'Configuración de pago empleado'
        verbose_name_plural = 'Configuraciones de pago empleados'

    def __str__(self):
        return f'{self.usuario} — ${self.salario_base} {self.get_periodicidad_display()}'


class PagoEmpleado(models.Model):
    """Liquidación de salario a un empleado (no técnico)."""

    empleado = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='pagos_nomina',
    )
    fecha = models.DateTimeField(auto_now_add=True)
    periodo_inicio = models.DateField()
    periodo_fin = models.DateField()
    salario_bruto = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)
    adelantos_descontados = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)
    monto_pagado = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)
    descripcion = models.CharField(max_length=255, blank=True)
    usuario_registro = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='pagos_nomina_registrados',
    )

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Pago de nómina empleado'
        verbose_name_plural = 'Pagos de nómina empleados'

    def __str__(self):
        return f'{self.empleado} — ${self.monto_pagado} ({self.periodo_inicio})'

    @property
    def periodo_label(self):
        return f'{self.periodo_inicio:%d/%m/%Y} – {self.periodo_fin:%d/%m/%Y}'


class AdelantoEmpleado(models.Model):
    """Adelanto / dinero entregado a un empleado (no técnico)."""

    empleado = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='adelantos_nomina',
    )
    fecha = models.DateTimeField(auto_now_add=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    descripcion = models.CharField(max_length=255, blank=True)
    usuario_registro = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='adelantos_nomina_registrados',
    )
    abonado = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)
    liquidado = models.BooleanField(default=False)
    pago = models.ForeignKey(
        PagoEmpleado, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='adelantos',
    )

    @property
    def saldo(self):
        return (self.monto or CERO) - (self.abonado or CERO)

    class Meta:
        ordering = ['-fecha']
        verbose_name = 'Adelanto a empleado'
        verbose_name_plural = 'Adelantos a empleados'

    def __str__(self):
        estado = 'liquidado' if self.liquidado else 'pendiente'
        return f'Adelanto {self.empleado} — ${self.monto} ({estado})'


# ═══════════════════════════════════════════════════════════════════════════
#  GASTOS FIJOS MENSUALES
# ═══════════════════════════════════════════════════════════════════════════

class GastoFijo(models.Model):
    """Gasto recurrente fijo mensual (arriendo, servicios, seguros, etc.)."""

    FRECUENCIA_CHOICES = [
        ('MENSUAL', 'Mensual'),
        ('TRIMESTRAL', 'Trimestral'),
        ('SEMESTRAL', 'Semestral'),
        ('ANUAL', 'Anual'),
    ]

    nombre = models.CharField(max_length=150, help_text='Ej: Arriendo local, Luz, Internet')
    descripcion = models.CharField(max_length=255, blank=True)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    dia_vencimiento = models.PositiveSmallIntegerField(
        default=1, help_text='Día del mes en que vence (1-31)')
    frecuencia = models.CharField(max_length=12, choices=FRECUENCIA_CHOICES, default='MENSUAL')
    activo = models.BooleanField(default=True)
    proveedor = models.CharField(max_length=150, blank=True, help_text='A quién se paga')
    usuario_registro = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['dia_vencimiento', 'nombre']
        verbose_name = 'Gasto fijo'
        verbose_name_plural = 'Gastos fijos'

    def __str__(self):
        return f'{self.nombre} — ${self.monto} ({self.get_frecuencia_display()})'

    @property
    def monto_mensual(self):
        factores = {'MENSUAL': 1, 'TRIMESTRAL': 3, 'SEMESTRAL': 6, 'ANUAL': 12}
        return self.monto / factores.get(self.frecuencia, 1)


# ═══════════════════════════════════════════════════════════════════════════
#  LÍNEAS DE CRÉDITO — CLIENTES
# ═══════════════════════════════════════════════════════════════════════════

class LineaCredito(models.Model):
    """Límite de crédito otorgado a un cliente."""

    cliente = models.OneToOneField(
        'clientes.Cliente', on_delete=models.CASCADE, related_name='linea_credito')
    limite = models.DecimalField(max_digits=12, decimal_places=2, default=CERO,
        help_text='Crédito máximo autorizado')
    saldo_utilizado = models.DecimalField(max_digits=12, decimal_places=2, default=CERO)
    activo = models.BooleanField(default=True)
    fecha_apertura = models.DateField(auto_now_add=True)
    fecha_vencimiento = models.DateField(null=True, blank=True,
        help_text='Dejar vacío si no vence')
    tasa_interes = models.DecimalField(max_digits=5, decimal_places=2, default=CERO,
        help_text='% mensual (0 = sin interés)')
    notas = models.TextField(blank=True)
    usuario_aprobacion = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        verbose_name = 'Línea de crédito'
        verbose_name_plural = 'Líneas de crédito'

    @property
    def disponible(self):
        return max(self.limite - self.saldo_utilizado, CERO)

    @property
    def porcentaje_uso(self):
        if self.limite > 0:
            return int(self.saldo_utilizado / self.limite * 100)
        return 0

    def __str__(self):
        return f'Crédito {self.cliente} — ${self.saldo_utilizado}/${self.limite}'


class MovimientoCredito(models.Model):
    """Cargo o abono a una línea de crédito."""

    TIPO_CHOICES = [
        ('CARGO', 'Cargo (venta a crédito)'),
        ('ABONO', 'Abono (pago del cliente)'),
        ('AJUSTE', 'Ajuste'),
    ]

    linea = models.ForeignKey(LineaCredito, on_delete=models.CASCADE,
        related_name='movimientos')
    fecha = models.DateTimeField(auto_now_add=True)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    saldo_anterior = models.DecimalField(max_digits=12, decimal_places=2)
    saldo_nuevo = models.DecimalField(max_digits=12, decimal_places=2)
    descripcion = models.CharField(max_length=255, blank=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.tipo} ${self.monto} — {self.linea.cliente}'


class CuentaContable(models.Model):
    """Una cuenta del plan de cuentas (estructura jerárquica por código)."""

    TIPO_ACTIVO = 'ACTIVO'
    TIPO_PASIVO = 'PASIVO'
    TIPO_PATRIMONIO = 'PATRIMONIO'
    TIPO_INGRESO = 'INGRESO'
    TIPO_COSTO = 'COSTO'
    TIPO_GASTO = 'GASTO'
    TIPO_CHOICES = [
        (TIPO_ACTIVO, 'Activo'),
        (TIPO_PASIVO, 'Pasivo'),
        (TIPO_PATRIMONIO, 'Patrimonio'),
        (TIPO_INGRESO, 'Ingreso'),
        (TIPO_COSTO, 'Costo'),
        (TIPO_GASTO, 'Gasto'),
    ]

    NATURALEZA_DEUDORA = 'DEUDORA'
    NATURALEZA_ACREEDORA = 'ACREEDORA'
    NATURALEZA_CHOICES = [
        (NATURALEZA_DEUDORA, 'Deudora'),
        (NATURALEZA_ACREEDORA, 'Acreedora'),
    ]

    codigo = models.CharField(max_length=20, unique=True, db_index=True)
    nombre = models.CharField(max_length=150)
    tipo = models.CharField(max_length=12, choices=TIPO_CHOICES)
    naturaleza = models.CharField(max_length=10, choices=NATURALEZA_CHOICES)
    padre = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.PROTECT,
        related_name='hijas',
    )
    nivel = models.PositiveSmallIntegerField(default=1)
    # Solo las cuentas de movimiento (hojas) aceptan líneas de asiento.
    # Las de agrupación (padres) sirven para totalizar en los reportes.
    es_movimiento = models.BooleanField(
        default=True,
        help_text='Si acepta asientos directos (hoja) o es de agrupación.',
    )
    activa = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['codigo']
        verbose_name = 'Cuenta contable'
        verbose_name_plural = 'Plan de cuentas'

    def __str__(self):
        return f'{self.codigo} - {self.nombre}'

    @staticmethod
    def naturaleza_para_tipo(tipo):
        """Naturaleza contable estándar según el tipo de cuenta."""
        if tipo in (CuentaContable.TIPO_ACTIVO, CuentaContable.TIPO_COSTO,
                    CuentaContable.TIPO_GASTO):
            return CuentaContable.NATURALEZA_DEUDORA
        return CuentaContable.NATURALEZA_ACREEDORA

    def saldo(self, fecha_inicio=None, fecha_fin=None):
        """Saldo propio de la cuenta (solo asientos mayorizados).

        Positivo = saldo en su naturaleza natural. No incluye cuentas hijas;
        la totalización por grupo se arma en la capa de reportes.
        """
        qs = self.lineas.filter(asiento__estado=AsientoContable.ESTADO_MAYORIZADO)
        if fecha_inicio:
            qs = qs.filter(asiento__fecha__gte=fecha_inicio)
        if fecha_fin:
            qs = qs.filter(asiento__fecha__lte=fecha_fin)
        agg = qs.aggregate(d=Sum('debe'), h=Sum('haber'))
        debe = agg['d'] or CERO
        haber = agg['h'] or CERO
        if self.naturaleza == self.NATURALEZA_DEUDORA:
            return debe - haber
        return haber - debe


class PeriodoContable(models.Model):
    """Período mensual. Un período cerrado no admite nuevos asientos."""

    anio = models.PositiveIntegerField()
    mes = models.PositiveSmallIntegerField()
    cerrado = models.BooleanField(default=False)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name='periodos_cerrados',
    )

    class Meta:
        unique_together = ('anio', 'mes')
        ordering = ['-anio', '-mes']
        verbose_name = 'Período contable'
        verbose_name_plural = 'Períodos contables'

    def __str__(self):
        return f'{self.anio}-{self.mes:02d}' + (' (cerrado)' if self.cerrado else '')


class AsientoContable(models.Model):
    """Cabecera del asiento contable. Debe cuadrar: Debe == Haber."""

    ORIGEN_MANUAL = 'MANUAL'
    ORIGEN_VENTA = 'VENTA'
    ORIGEN_COMPRA = 'COMPRA'
    ORIGEN_GASTO = 'GASTO'
    ORIGEN_NOMINA = 'NOMINA'
    ORIGEN_APERTURA = 'APERTURA'
    ORIGEN_AJUSTE = 'AJUSTE'
    ORIGEN_CHOICES = [
        (ORIGEN_MANUAL, 'Manual'),
        (ORIGEN_VENTA, 'Venta'),
        (ORIGEN_COMPRA, 'Compra'),
        (ORIGEN_GASTO, 'Gasto'),
        (ORIGEN_NOMINA, 'Nómina'),
        (ORIGEN_APERTURA, 'Apertura'),
        (ORIGEN_AJUSTE, 'Ajuste'),
    ]

    ESTADO_BORRADOR = 'BORRADOR'
    ESTADO_MAYORIZADO = 'MAYORIZADO'
    ESTADO_ANULADO = 'ANULADO'
    ESTADO_CHOICES = [
        (ESTADO_BORRADOR, 'Borrador'),
        (ESTADO_MAYORIZADO, 'Mayorizado'),
        (ESTADO_ANULADO, 'Anulado'),
    ]

    numero = models.CharField(max_length=20, unique=True, blank=True, db_index=True)
    fecha = models.DateField(default=timezone.now, db_index=True)
    glosa = models.CharField(max_length=255)
    origen = models.CharField(max_length=12, choices=ORIGEN_CHOICES, default=ORIGEN_MANUAL)
    # Referencia blanda al documento de origen (sin FK dura, para mantener el
    # motor desacoplado y reutilizable en otras empresas).
    referencia_tipo = models.CharField(max_length=30, blank=True, null=True)
    referencia_id = models.PositiveIntegerField(blank=True, null=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
    )
    estado = models.CharField(max_length=12, choices=ESTADO_CHOICES, default=ESTADO_MAYORIZADO)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha', '-id']
        verbose_name = 'Asiento contable'
        verbose_name_plural = 'Asientos contables'
        indexes = [
            models.Index(fields=['referencia_tipo', 'referencia_id']),
        ]

    def __str__(self):
        return f'{self.numero or "s/n"} · {self.glosa}'

    @property
    def total_debe(self):
        return self.lineas.aggregate(s=Sum('debe'))['s'] or CERO

    @property
    def total_haber(self):
        return self.lineas.aggregate(s=Sum('haber'))['s'] or CERO

    @property
    def cuadrado(self):
        return self.total_debe == self.total_haber

    def save(self, *args, **kwargs):
        if not self.numero:
            prefijo = self.fecha.strftime('%Y%m')
            correlativo = AsientoContable.objects.filter(
                numero__startswith=prefijo
            ).count() + 1
            self.numero = f'{prefijo}-{correlativo:04d}'
        super().save(*args, **kwargs)


class LineaAsiento(models.Model):
    """Detalle de un asiento: un cargo (Debe) o un abono (Haber) a una cuenta."""

    asiento = models.ForeignKey(
        AsientoContable, related_name='lineas', on_delete=models.CASCADE,
    )
    cuenta = models.ForeignKey(
        CuentaContable, on_delete=models.PROTECT, related_name='lineas',
    )
    debe = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    haber = models.DecimalField(max_digits=14, decimal_places=2, default=CERO)
    detalle = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = 'Línea de asiento'
        verbose_name_plural = 'Líneas de asiento'

    def __str__(self):
        return f'{self.cuenta.codigo}  D {self.debe}  H {self.haber}'

    def clean(self):
        if self.debe < CERO or self.haber < CERO:
            raise ValidationError('Los montos Debe/Haber no pueden ser negativos.')
        if self.debe > CERO and self.haber > CERO:
            raise ValidationError('Una línea no puede tener Debe y Haber a la vez.')
