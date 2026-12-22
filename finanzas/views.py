"""
Vistas del ERP de Finanzas: dashboard y estados financieros en pantalla,
con exportación a PDF (WeasyPrint) y Excel (openpyxl).

Todo lo que se muestra se calcula de forma determinista en
finanzas.services.reportes_contables. La IA no interviene en ninguna cifra.
"""
import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import models
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (
    AdelantoEmpleado, AsientoContable, ConfigPagoEmpleado,
    CuentaContable, GastoFijo, LineaCredito, MovimientoCredito,
    PagoEmpleado, PeriodoContable,
)
from .services import contabilidad as cont
from .services import reportes_contables as rc


# --------------------------------------------------------------------------- #
# Utilidades de rango de fechas
# --------------------------------------------------------------------------- #
def _parse_fecha(valor):
    try:
        return datetime.datetime.strptime(valor, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None


def _rango(request):
    """(fecha_inicio, fecha_fin) desde GET; por defecto el mes en curso."""
    hoy = timezone.localdate()
    ini = _parse_fecha(request.GET.get('fecha_inicio'))
    fin = _parse_fecha(request.GET.get('fecha_fin'))
    if ini is None:
        ini = hoy.replace(day=1)
    if fin is None:
        fin = hoy
    if fin < ini:
        ini, fin = fin, ini
    return ini, fin


def _ctx_rango(request, ini, fin):
    q = request.GET.copy()
    q.pop('export', None)
    return {'fecha_inicio': ini, 'fecha_fin': fin,
            'fecha_inicio_str': ini.isoformat(), 'fecha_fin_str': fin.isoformat(),
            'export_base': q.urlencode()}


# --------------------------------------------------------------------------- #
# Exportación
# --------------------------------------------------------------------------- #
def _pdf_response(partial, contexto, titulo, filename):
    """Renderiza un parcial de reporte dentro del wrapper de impresión -> PDF."""
    from weasyprint import HTML
    html = render_to_string('finanzas/print/documento.html', {
        'partial': partial, 'titulo': titulo, **contexto,
    })
    pdf = HTML(string=html).write_pdf()
    resp = HttpResponse(pdf, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{filename}.pdf"'
    return resp


def _excel_response(filename, titulo, encabezados, filas, totales=None):
    """Construye un .xlsx simple (una hoja) con encabezados, filas y totales.

    `filas`: lista de listas (valores de celda).
    `totales`: lista opcional de celdas para la fila de totales (en negrita).
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = titulo[:31]

    azul = PatternFill('solid', fgColor='2563EB')
    blanco_bold = Font(bold=True, color='FFFFFF')

    ws.append([titulo])
    ws['A1'].font = Font(bold=True, size=14)
    ws.append([])

    fila_enc = ws.max_row + 1
    ws.append(encabezados)
    for col in range(1, len(encabezados) + 1):
        celda = ws.cell(row=fila_enc, column=col)
        celda.font = blanco_bold
        celda.fill = azul
        celda.alignment = Alignment(horizontal='center')

    for fila in filas:
        ws.append(fila)

    if totales:
        ws.append(totales)
        for col in range(1, len(totales) + 1):
            ws.cell(row=ws.max_row, column=col).font = Font(bold=True)

    for col in ws.columns:
        ancho = max((len(str(c.value)) for c in col if c.value is not None), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(ancho + 3, 48)

    resp = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    resp['Content-Disposition'] = f'attachment; filename="{filename}.xlsx"'
    wb.save(resp)
    return resp


def _num(v):
    return float(v or 0)


# --------------------------------------------------------------------------- #
# Dashboard (Panel General ERP)
# --------------------------------------------------------------------------- #
@login_required
def dashboard(request):
    from decimal import Decimal as D
    ini, fin = _rango(request)

    # --- KPIs contables (finanzas) ---
    er = rc.estado_resultados(ini, fin)
    bg = rc.balance_general(fin)
    fc = rc.flujo_caja(ini, fin)

    # --- KPIs operativos (reportes) ---
    hoy = timezone.localdate()
    _op = {}
    try:
        from django.db.models import Sum as _Sum, Count as _Count
        from ventas.models import Venta
        ventas_hoy_qs = Venta.objects.filter(
            fecha_hora__date=hoy, estado='COMPLETADA')
        _op['ventas_hoy'] = ventas_hoy_qs.aggregate(t=_Sum('total'))['t'] or D('0')
        _op['qty_ventas_hoy'] = ventas_hoy_qs.count()
        _op['efectivo_hoy'] = ventas_hoy_qs.filter(tipo_pago='EFECTIVO').aggregate(
            t=_Sum('total'))['t'] or D('0')
        _op['tarjeta_hoy'] = ventas_hoy_qs.filter(tipo_pago='TARJETA').aggregate(
            t=_Sum('total'))['t'] or D('0')

        import calendar as _cal
        ini_mes = hoy.replace(day=1)
        fin_mes = hoy.replace(day=_cal.monthrange(hoy.year, hoy.month)[1])
        _op['ventas_mes'] = Venta.objects.filter(
            fecha_hora__date__range=[ini_mes, fin_mes],
            estado='COMPLETADA').aggregate(t=_Sum('total'))['t'] or D('0')
    except Exception:
        _op.setdefault('ventas_hoy', D('0'))
        _op.setdefault('qty_ventas_hoy', 0)
        _op.setdefault('efectivo_hoy', D('0'))
        _op.setdefault('tarjeta_hoy', D('0'))
        _op.setdefault('ventas_mes', D('0'))

    try:
        from reportes.models import GastoDiario, CierreDiario
        from django.db.models import Sum as _Sum
        _op['gastos_hoy'] = GastoDiario.objects.filter(
            fecha=hoy, aprobado=True).aggregate(t=_Sum('monto'))['t'] or D('0')
        _op['gastos_pendientes'] = GastoDiario.objects.filter(aprobado=False).count()
        cierre = CierreDiario.objects.filter(fecha=hoy).first()
        _op['caja_cerrada'] = cierre.cerrado if cierre else False
        _op['caja_total'] = cierre.total_calculado if cierre else D('0')
    except Exception:
        _op.setdefault('gastos_hoy', D('0'))
        _op.setdefault('gastos_pendientes', 0)
        _op.setdefault('caja_cerrada', False)
        _op.setdefault('caja_total', D('0'))

    try:
        from taller.models import OrdenTrabajo
        from django.db.models import Sum as _Sum
        _op['ordenes_abiertas'] = OrdenTrabajo.objects.filter(
            estado__in=['PENDIENTE', 'EN_PROCESO']).count()
        _op['taller_hoy'] = OrdenTrabajo.objects.filter(
            estado__in=['COMPLETADO', 'ENTREGADO'],
            fecha_completado__date=hoy).aggregate(
            t=_Sum('precio_mano_obra'))['t'] or D('0')
        # + servicios de técnicos cobrados directo en el POS (así coincide con la página de técnicos)
        from ventas.models import DetalleVenta as _DV
        _op['taller_hoy'] += _DV.objects.filter(
            es_servicio=True, tecnico__isnull=False, venta__estado='COMPLETADA',
            venta__orden_trabajo__isnull=True, venta__ordentrabajo__isnull=True,
            venta__fecha_hora__date=hoy).aggregate(t=_Sum('total'))['t'] or D('0')
    except Exception:
        _op.setdefault('ordenes_abiertas', 0)
        _op.setdefault('taller_hoy', D('0'))

    # --- Checklist contable ---
    from .models import LineaCredito
    num_cuentas = CuentaContable.objects.filter(activa=True).count()
    num_asientos = AsientoContable.objects.filter(estado=AsientoContable.ESTADO_MAYORIZADO).count()
    periodo_activo = PeriodoContable.objects.filter(cerrado=False).first()
    cuentas_activo = CuentaContable.objects.filter(tipo='ACTIVO', activa=True).count()
    cuentas_pasivo = CuentaContable.objects.filter(tipo='PASIVO', activa=True).count()
    cuentas_patrimonio = CuentaContable.objects.filter(tipo='PATRIMONIO', activa=True).count()
    hay_apertura = AsientoContable.objects.filter(origen=AsientoContable.ORIGEN_APERTURA).exists()

    checklist = [
        {'ok': num_cuentas > 0, 'label': f'Plan de cuentas ({num_cuentas} cuentas activas)', 'link': '/admin/finanzas/cuentacontable/'},
        {'ok': cuentas_activo > 0, 'label': f'Cuentas de activo ({cuentas_activo})', 'link': '/admin/finanzas/cuentacontable/?tipo__exact=ACTIVO'},
        {'ok': cuentas_pasivo > 0, 'label': f'Cuentas de pasivo ({cuentas_pasivo})', 'link': '/admin/finanzas/cuentacontable/?tipo__exact=PASIVO'},
        {'ok': cuentas_patrimonio > 0, 'label': f'Cuentas de patrimonio ({cuentas_patrimonio})', 'link': '/admin/finanzas/cuentacontable/?tipo__exact=PATRIMONIO'},
        {'ok': periodo_activo is not None, 'label': f'Período contable activo ({periodo_activo or "ninguno"})', 'link': 'finanzas:gestion_periodos'},
        {'ok': hay_apertura, 'label': 'Asiento de apertura de saldos', 'link': 'finanzas:apertura_saldos'},
        {'ok': num_asientos > 0, 'label': f'{num_asientos} asientos contabilizados', 'link': 'finanzas:asientos'},
    ]

    ctx = {
        'titulo': 'Panel ERP',
        'num_cuentas': num_cuentas,
        'num_asientos': num_asientos,
        'periodos_abiertos': PeriodoContable.objects.filter(cerrado=False).count(),
        'checklist': checklist,
        # contabilidad
        'total_ingresos': er['total_ingresos'],
        'total_gastos_cont': er['total_gastos'] + er['total_costos'],
        'utilidad_neta': er['utilidad_neta'],
        'total_activo': bg['total_activo'],
        'saldo_caja_cont': fc['saldo_final'],
        'balance_cuadra': bg['cuadra'],
        # operativos
        **_op,
        'hoy': hoy,
        **_ctx_rango(request, ini, fin),
    }
    return render(request, 'finanzas/dashboard.html', ctx)


# --------------------------------------------------------------------------- #
# 1) Libro Mayor
# --------------------------------------------------------------------------- #
@login_required
def libro_mayor(request):
    ini, fin = _rango(request)
    codigo = request.GET.get('cuenta') or None
    data = rc.libro_mayor(ini, fin, codigo)
    ctx = {
        'titulo': 'Libro Mayor',
        'partial': 'finanzas/partials/libro_mayor.html',
        'cuentas_data': data,
        'cuenta_sel': codigo,
        'cuentas': CuentaContable.objects.filter(es_movimiento=True),
        **_ctx_rango(request, ini, fin),
    }
    export = request.GET.get('export')
    if export == 'pdf':
        return _pdf_response(ctx['partial'], ctx, 'Libro Mayor',
                             f'libro_mayor_{ini}_{fin}')
    if export == 'excel':
        encabezados = ['Fecha', 'Asiento', 'Cuenta', 'Glosa', 'Debe', 'Haber', 'Saldo']
        filas = []
        for grupo in data:
            c = grupo['cuenta']
            filas.append([f'{c.codigo} - {c.nombre}', '', '', 'Saldo anterior',
                          '', '', _num(grupo['saldo_anterior'])])
            for m in grupo['movimientos']:
                filas.append([m['fecha'].isoformat(), m['numero'], c.codigo,
                              m['glosa'], _num(m['debe']), _num(m['haber']),
                              _num(m['saldo'])])
            filas.append(['', '', '', 'Saldo final', _num(grupo['total_debe']),
                          _num(grupo['total_haber']), _num(grupo['saldo_final'])])
        return _excel_response(f'libro_mayor_{ini}_{fin}', 'Libro Mayor',
                               encabezados, filas)
    return render(request, 'finanzas/libro_mayor.html', ctx)


# --------------------------------------------------------------------------- #
# 2) Balance de Comprobación
# --------------------------------------------------------------------------- #
@login_required
def balance_comprobacion(request):
    ini, fin = _rango(request)
    data = rc.balance_comprobacion(ini, fin)
    ctx = {
        'titulo': 'Balance de Comprobación',
        'partial': 'finanzas/partials/balance_comprobacion.html',
        'data': data,
        **_ctx_rango(request, ini, fin),
    }
    export = request.GET.get('export')
    if export == 'pdf':
        return _pdf_response(ctx['partial'], ctx, 'Balance de Comprobación',
                             f'balance_comprobacion_{ini}_{fin}')
    if export == 'excel':
        encabezados = ['Código', 'Cuenta', 'Tipo', 'Debe', 'Haber',
                       'Saldo Deudor', 'Saldo Acreedor']
        filas = [[f['codigo'], f['nombre'], f['tipo'], _num(f['debe']),
                  _num(f['haber']), _num(f['deudor']), _num(f['acreedor'])]
                 for f in data['filas']]
        totales = ['', 'TOTALES', '', _num(data['total_debe']),
                   _num(data['total_haber']), _num(data['total_deudor']),
                   _num(data['total_acreedor'])]
        return _excel_response(f'balance_comprobacion_{ini}_{fin}',
                               'Balance de Comprobación', encabezados, filas, totales)
    return render(request, 'finanzas/balance_comprobacion.html', ctx)


# --------------------------------------------------------------------------- #
# 3) Estado de Resultados
# --------------------------------------------------------------------------- #
@login_required
def estado_resultados(request):
    ini, fin = _rango(request)
    data = rc.estado_resultados(ini, fin)
    ctx = {
        'titulo': 'Estado de Resultados',
        'partial': 'finanzas/partials/estado_resultados.html',
        'data': data,
        **_ctx_rango(request, ini, fin),
    }
    export = request.GET.get('export')
    if export == 'pdf':
        return _pdf_response(ctx['partial'], ctx, 'Estado de Resultados',
                             f'estado_resultados_{ini}_{fin}')
    if export == 'excel':
        encabezados = ['Sección', 'Código', 'Cuenta', 'Monto']
        filas = []
        for f in data['ingresos']:
            filas.append(['Ingreso', f['codigo'], f['nombre'], _num(f['saldo'])])
        filas.append(['', '', 'TOTAL INGRESOS', _num(data['total_ingresos'])])
        for f in data['costos']:
            filas.append(['Costo', f['codigo'], f['nombre'], _num(f['saldo'])])
        filas.append(['', '', 'TOTAL COSTOS', _num(data['total_costos'])])
        filas.append(['', '', 'UTILIDAD BRUTA', _num(data['utilidad_bruta'])])
        for f in data['gastos']:
            filas.append(['Gasto', f['codigo'], f['nombre'], _num(f['saldo'])])
        filas.append(['', '', 'TOTAL GASTOS', _num(data['total_gastos'])])
        totales = ['', '', 'UTILIDAD NETA', _num(data['utilidad_neta'])]
        return _excel_response(f'estado_resultados_{ini}_{fin}',
                               'Estado de Resultados', encabezados, filas, totales)
    return render(request, 'finanzas/estado_resultados.html', ctx)


# --------------------------------------------------------------------------- #
# 4) Balance General
# --------------------------------------------------------------------------- #
@login_required
def balance_general(request):
    ini, fin = _rango(request)
    data = rc.balance_general(fin)
    ctx = {
        'titulo': 'Balance General',
        'partial': 'finanzas/partials/balance_general.html',
        'data': data,
        **_ctx_rango(request, ini, fin),
    }
    export = request.GET.get('export')
    if export == 'pdf':
        return _pdf_response(ctx['partial'], ctx, 'Balance General',
                             f'balance_general_{fin}')
    if export == 'excel':
        encabezados = ['Sección', 'Código', 'Cuenta', 'Monto']
        filas = []
        for f in data['activos']:
            filas.append(['Activo', f['codigo'], f['nombre'], _num(f['saldo'])])
        filas.append(['', '', 'TOTAL ACTIVO', _num(data['total_activo'])])
        for f in data['pasivos']:
            filas.append(['Pasivo', f['codigo'], f['nombre'], _num(f['saldo'])])
        filas.append(['', '', 'TOTAL PASIVO', _num(data['total_pasivo'])])
        for f in data['patrimonio']:
            filas.append(['Patrimonio', f['codigo'], f['nombre'], _num(f['saldo'])])
        filas.append(['Patrimonio', '', 'Resultado del ejercicio',
                      _num(data['resultado_ejercicio'])])
        filas.append(['', '', 'TOTAL PATRIMONIO + RESULTADO',
                      _num(data['total_patrimonio'] + data['resultado_ejercicio'])])
        totales = ['', '', 'TOTAL PASIVO + PATRIMONIO',
                   _num(data['total_pasivo_patrimonio'])]
        return _excel_response(f'balance_general_{fin}', 'Balance General',
                               encabezados, filas, totales)
    return render(request, 'finanzas/balance_general.html', ctx)


# --------------------------------------------------------------------------- #
# 5) Flujo de Caja
# --------------------------------------------------------------------------- #
@login_required
def flujo_caja(request):
    ini, fin = _rango(request)
    data = rc.flujo_caja(ini, fin)
    ctx = {
        'titulo': 'Flujo de Caja',
        'partial': 'finanzas/partials/flujo_caja.html',
        'data': data,
        **_ctx_rango(request, ini, fin),
    }
    export = request.GET.get('export')
    if export == 'pdf':
        return _pdf_response(ctx['partial'], ctx, 'Flujo de Caja',
                             f'flujo_caja_{ini}_{fin}')
    if export == 'excel':
        encabezados = ['Fecha', 'Asiento', 'Cuenta', 'Glosa', 'Entrada', 'Salida', 'Saldo']
        filas = [['', '', '', 'Saldo inicial', '', '', _num(data['saldo_inicial'])]]
        for m in data['movimientos']:
            filas.append([m['fecha'].isoformat(), m['numero'], m['cuenta'],
                          m['glosa'], _num(m['entrada']), _num(m['salida']),
                          _num(m['saldo'])])
        totales = ['', '', '', 'TOTALES / Saldo final', _num(data['total_entradas']),
                   _num(data['total_salidas']), _num(data['saldo_final'])]
        return _excel_response(f'flujo_caja_{ini}_{fin}', 'Flujo de Caja',
                               encabezados, filas, totales)
    return render(request, 'finanzas/flujo_caja.html', ctx)


# --------------------------------------------------------------------------- #
# 6) Asiento de apertura
# --------------------------------------------------------------------------- #
@login_required
def apertura_saldos(request):
    """Formulario para ingresar saldos iniciales y generar el asiento de apertura."""
    cuentas = CuentaContable.objects.filter(es_movimiento=True, activa=True).order_by('codigo')

    if request.method == 'POST':
        fecha_str = request.POST.get('fecha')
        try:
            fecha = datetime.datetime.strptime(fecha_str, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            messages.error(request, 'Fecha inválida.')
            return redirect('finanzas:apertura_saldos')

        saldos = {}
        for c in cuentas:
            val = request.POST.get(f'saldo_{c.id}', '').strip()
            if val:
                try:
                    monto = Decimal(val.replace(',', '.'))
                    if monto > 0:
                        saldos[c.codigo] = monto
                except InvalidOperation:
                    pass

        if not saldos:
            messages.error(request, 'Debes ingresar al menos un saldo inicial.')
            return redirect('finanzas:apertura_saldos')

        try:
            asiento = cont.generar_asiento_apertura(
                fecha=fecha, saldos=saldos, usuario=request.user,
            )
            messages.success(request, f'Asiento de apertura {asiento.numero} generado exitosamente.')
        except cont.ErrorContable as e:
            messages.error(request, str(e))
        return redirect('finanzas:apertura_saldos')

    # Agrupar cuentas por tipo para el formulario
    tipos_orden = [
        (CuentaContable.TIPO_ACTIVO, 'Activos'),
        (CuentaContable.TIPO_PASIVO, 'Pasivos'),
        (CuentaContable.TIPO_PATRIMONIO, 'Patrimonio'),
    ]
    grupos = []
    for tipo, label in tipos_orden:
        lista = [c for c in cuentas if c.tipo == tipo]
        if lista:
            grupos.append({'label': label, 'cuentas': lista})

    asientos_apertura = AsientoContable.objects.filter(
        origen=AsientoContable.ORIGEN_APERTURA,
    ).exclude(estado=AsientoContable.ESTADO_ANULADO).order_by('-fecha')

    return render(request, 'finanzas/apertura_saldos.html', {
        'titulo': 'Asiento de Apertura',
        'grupos': grupos,
        'asientos_apertura': asientos_apertura,
        'hoy': timezone.localdate().isoformat(),
    })


# --------------------------------------------------------------------------- #
# 7) Gestión de períodos (cierre mensual)
# --------------------------------------------------------------------------- #
@login_required
def gestion_periodos(request):
    """Lista de períodos con acciones de cierre/reapertura."""
    # Generar lista de los últimos 24 meses + los existentes
    hoy = timezone.localdate()
    periodos_db = {(p.anio, p.mes): p for p in PeriodoContable.objects.all()}
    periodos = []
    for i in range(24):
        mes = hoy.month - i
        anio = hoy.year
        while mes <= 0:
            mes += 12
            anio -= 1
        p = periodos_db.get((anio, mes))
        periodos.append({
            'anio': anio, 'mes': mes,
            'label': datetime.date(anio, mes, 1).strftime('%B %Y').capitalize(),
            'cerrado': p.cerrado if p else False,
            'fecha_cierre': p.fecha_cierre if p else None,
            'cerrado_por': p.cerrado_por if p else None,
        })

    return render(request, 'finanzas/gestion_periodos.html', {
        'titulo': 'Períodos Contables',
        'periodos': periodos,
    })


@login_required
@require_POST
def cerrar_periodo_view(request):
    anio = int(request.POST.get('anio', 0))
    mes = int(request.POST.get('mes', 0))
    if not (anio and mes):
        messages.error(request, 'Período inválido.')
        return redirect('finanzas:gestion_periodos')
    try:
        cont.cerrar_periodo(anio, mes, usuario=request.user)
        messages.success(request, f'Período {anio}-{mes:02d} cerrado.')
    except Exception as e:
        messages.error(request, str(e))
    return redirect('finanzas:gestion_periodos')


@login_required
@require_POST
def reabrir_periodo_view(request):
    anio = int(request.POST.get('anio', 0))
    mes = int(request.POST.get('mes', 0))
    if not (anio and mes):
        messages.error(request, 'Período inválido.')
        return redirect('finanzas:gestion_periodos')
    cont.reabrir_periodo(anio, mes)
    messages.success(request, f'Período {anio}-{mes:02d} reabierto.')
    return redirect('finanzas:gestion_periodos')


# --------------------------------------------------------------------------- #
# 8) Cierre anual
# --------------------------------------------------------------------------- #
@login_required
def cierre_anual(request):
    """Genera el asiento de cierre anual (salda cuentas de resultado)."""
    if request.method == 'POST':
        try:
            anio = int(request.POST.get('anio', 0))
        except ValueError:
            messages.error(request, 'Año inválido.')
            return redirect('finanzas:cierre_anual')
        try:
            asiento = cont.asiento_cierre_anual(anio, usuario=request.user)
            messages.success(request, f'Cierre anual {anio} generado: asiento {asiento.numero}.')
        except cont.ErrorContable as e:
            messages.error(request, str(e))
        return redirect('finanzas:cierre_anual')

    hoy = timezone.localdate()
    cierres = AsientoContable.objects.filter(
        referencia_tipo='CIERRE_ANUAL',
    ).exclude(estado=AsientoContable.ESTADO_ANULADO).order_by('-referencia_id')

    return render(request, 'finanzas/cierre_anual.html', {
        'titulo': 'Cierre Anual',
        'anio_actual': hoy.year,
        'anio_anterior': hoy.year - 1,
        'cierres': cierres,
    })


# =========================================================================== #
#  ASIENTOS CONTABLES — Lista y detalle
# =========================================================================== #

@login_required
def asientos(request):
    """Lista paginada de asientos contables con filtros básicos."""
    from django.core.paginator import Paginator
    qs = AsientoContable.objects.prefetch_related('lineas__cuenta').order_by('-fecha', '-id')

    q_origen = request.GET.get('origen', '')
    q_estado = request.GET.get('estado', '')
    q_desde = request.GET.get('desde', '')
    q_hasta = request.GET.get('hasta', '')
    q_q = request.GET.get('q', '')

    if q_origen:
        qs = qs.filter(origen=q_origen)
    if q_estado:
        qs = qs.filter(estado=q_estado)
    if q_desde:
        try:
            qs = qs.filter(fecha__gte=q_desde)
        except Exception:
            pass
    if q_hasta:
        try:
            qs = qs.filter(fecha__lte=q_hasta)
        except Exception:
            pass
    if q_q:
        qs = qs.filter(models.Q(numero__icontains=q_q) | models.Q(glosa__icontains=q_q))

    paginator = Paginator(qs, 30)
    page = request.GET.get('page', 1)
    asientos_page = paginator.get_page(page)

    return render(request, 'finanzas/asientos.html', {
        'titulo': 'Asientos Contables',
        'asientos_page': asientos_page,
        'origenes': AsientoContable.ORIGEN_CHOICES,
        'estados': AsientoContable.ESTADO_CHOICES,
        'q_origen': q_origen,
        'q_estado': q_estado,
        'q_desde': q_desde,
        'q_hasta': q_hasta,
        'q_q': q_q,
    })


@login_required
def asiento_detalle(request, pk):
    """Detalle de un asiento contable."""
    asiento = get_object_or_404(AsientoContable, pk=pk)
    lineas = asiento.lineas.select_related('cuenta').order_by('id')
    return render(request, 'finanzas/asiento_detalle.html', {
        'titulo': f'Asiento {asiento.numero}',
        'asiento': asiento,
        'lineas': lineas,
    })


# =========================================================================== #
#  NÓMINA — Panel unificado (técnicos + empleados)
# =========================================================================== #
def _adelantos_pendientes_tecnico(tecnico):
    try:
        from taller.models import AdelantoTecnico
        return AdelantoTecnico.objects.filter(
            tecnico=tecnico, liquidado=False).aggregate(
            t=__import__('django.db.models', fromlist=['Sum']).Sum('monto'))['t'] or Decimal('0')
    except Exception:
        return Decimal('0')


@login_required
def nomina_panel(request):
    """Panel unificado de nómina: técnicos + empleados."""
    from django.db.models import Sum as _Sum

    hoy = timezone.localdate()

    # --- Técnicos ---
    tecnicos_data = []
    try:
        from taller.models import Tecnico, PagoTecnico, AdelantoTecnico
        for t in Tecnico.objects.filter(activo=True).select_related('usuario'):
            ultimo_pago = t.pagos.first()
            adelantos_pend = AdelantoTecnico.objects.filter(
                tecnico=t, liquidado=False).aggregate(s=_Sum('monto'))['s'] or Decimal('0')
            tecnicos_data.append({
                'obj': t,
                'nombre': str(t),
                'tipo': 'tecnico',
                'esquema': _esquema_label(t.gana_comision, t.gana_salario,
                                          t.porcentaje_comision, t.salario_base,
                                          t.periodicidad_salario),
                'ultimo_pago': ultimo_pago,
                'adelantos_pendientes': adelantos_pend,
                'url_cuenta': f'/taller/tecnicos/{t.pk}/cuenta/',
            })
    except Exception:
        pass

    # --- Empleados (usuarios con ConfigPagoEmpleado) ---
    empleados_data = []
    for cfg in ConfigPagoEmpleado.objects.filter(activo=True).select_related('usuario'):
        u = cfg.usuario
        ultimo_pago = PagoEmpleado.objects.filter(empleado=u).first()
        adelantos_pend = AdelantoEmpleado.objects.filter(
            empleado=u, liquidado=False).aggregate(s=_Sum('monto'))['s'] or Decimal('0')
        empleados_data.append({
            'obj': cfg,
            'nombre': f'{u.nombre} {u.apellido}'.strip() or u.usuario,
            'cargo': cfg.cargo,
            'tipo': 'empleado',
            'esquema': f'Salario ${cfg.salario_base} {cfg.get_periodicidad_display()}',
            'ultimo_pago': ultimo_pago,
            'adelantos_pendientes': adelantos_pend,
        })

    # Usuarios sin configuración de pago (candidatos a configurar)
    usuarios_sin_config = []
    try:
        from taller.models import Tecnico as _Tec
        ids_tecnicos = set(_Tec.objects.filter(usuario__isnull=False).values_list('usuario_id', flat=True))
        ids_con_config = set(ConfigPagoEmpleado.objects.values_list('usuario_id', flat=True))
        from django.contrib.auth import get_user_model
        U = get_user_model()
        usuarios_sin_config = U.objects.filter(
            is_active=True, activo=True, is_superuser=False,
        ).exclude(id__in=ids_tecnicos | ids_con_config)
    except Exception:
        pass

    return render(request, 'finanzas/nomina_panel.html', {
        'titulo': 'Nómina',
        'tecnicos_data': tecnicos_data,
        'empleados_data': empleados_data,
        'usuarios_sin_config': usuarios_sin_config,
        'hoy': hoy,
    })


def _esquema_label(gana_com, gana_sal, pct, sal_base, periodicidad):
    partes = []
    if gana_com:
        partes.append(f'Comisión {pct}%')
    if gana_sal:
        partes.append(f'Salario ${sal_base} {periodicidad}')
    return ' + '.join(partes) if partes else '—'


@login_required
def nomina_config_empleado(request, pk=None):
    """Crear o editar la configuración de pago de un empleado (no técnico)."""
    from django.contrib.auth import get_user_model
    U = get_user_model()

    if pk:
        cfg = get_object_or_404(ConfigPagoEmpleado, pk=pk)
        usuario = cfg.usuario
    else:
        uid = request.GET.get('usuario') or request.POST.get('usuario')
        usuario = get_object_or_404(U, pk=uid) if uid else None
        cfg = ConfigPagoEmpleado.objects.filter(usuario=usuario).first() if usuario else None

    if request.method == 'POST':
        uid_post = request.POST.get('usuario')
        if not uid_post:
            messages.error(request, 'Selecciona un usuario.')
            return redirect('finanzas:nomina_panel')
        usuario = get_object_or_404(U, pk=uid_post)
        cfg, _ = ConfigPagoEmpleado.objects.get_or_create(usuario=usuario)
        try:
            cfg.salario_base = Decimal(request.POST.get('salario_base', '0').replace(',', '.'))
        except Exception:
            cfg.salario_base = Decimal('0')
        cfg.periodicidad = request.POST.get('periodicidad', 'MENSUAL')
        cfg.cargo = request.POST.get('cargo', '').strip()
        cfg.activo = True
        cfg.save()
        messages.success(request, f'Configuración de {usuario} guardada.')
        return redirect('finanzas:nomina_empleado', pk=usuario.pk)

    from django.contrib.auth import get_user_model
    try:
        from taller.models import Tecnico as _Tec
        ids_tec = set(_Tec.objects.filter(usuario__isnull=False).values_list('usuario_id', flat=True))
    except Exception:
        ids_tec = set()
    candidatos = U.objects.filter(
        is_active=True, activo=True, is_superuser=False,
    ).exclude(id__in=ids_tec)

    return render(request, 'finanzas/nomina_config_empleado.html', {
        'titulo': 'Configurar pago empleado',
        'cfg': cfg,
        'usuario_sel': usuario,
        'candidatos': candidatos,
        'periodicidades': ConfigPagoEmpleado.PERIODICIDAD_CHOICES,
    })


@login_required
def nomina_empleado(request, pk):
    """Cuenta individual de un empleado (no técnico): pagos y adelantos."""
    from django.contrib.auth import get_user_model
    U = get_user_model()
    empleado = get_object_or_404(U, pk=pk)
    cfg = ConfigPagoEmpleado.objects.filter(usuario=empleado).first()
    pagos = PagoEmpleado.objects.filter(empleado=empleado)
    adelantos = AdelantoEmpleado.objects.filter(empleado=empleado, liquidado=False)
    total_adelantos = adelantos.aggregate(
        t=__import__('django.db.models', fromlist=['Sum']).Sum('monto'))['t'] or Decimal('0')
    return render(request, 'finanzas/nomina_empleado.html', {
        'titulo': f'Cuenta nómina · {empleado.nombre} {empleado.apellido}',
        'empleado': empleado,
        'cfg': cfg,
        'pagos': pagos,
        'adelantos': adelantos,
        'total_adelantos': total_adelantos,
    })


@login_required
@require_POST
def nomina_adelanto_empleado(request, pk):
    """Registra un adelanto a un empleado."""
    from django.contrib.auth import get_user_model
    empleado = get_object_or_404(get_user_model(), pk=pk)
    try:
        monto = Decimal(request.POST.get('monto', '0').replace(',', '.'))
        if monto <= 0:
            raise ValueError
    except (ValueError, Exception):
        messages.error(request, 'Monto inválido.')
        return redirect('finanzas:nomina_empleado', pk=pk)
    AdelantoEmpleado.objects.create(
        empleado=empleado, monto=monto,
        descripcion=request.POST.get('descripcion', '').strip(),
        usuario_registro=request.user,
    )
    messages.success(request, f'Adelanto de ${monto} registrado.')
    return redirect('finanzas:nomina_empleado', pk=pk)


@login_required
@require_POST
def nomina_pago_empleado(request, pk):
    """Liquida el salario de un empleado descontando adelantos pendientes."""
    from django.contrib.auth import get_user_model
    from django.db.models import Sum as _Sum
    empleado = get_object_or_404(get_user_model(), pk=pk)
    cfg = ConfigPagoEmpleado.objects.filter(usuario=empleado).first()

    try:
        ini = datetime.datetime.strptime(request.POST.get('periodo_inicio', ''), '%Y-%m-%d').date()
        fin = datetime.datetime.strptime(request.POST.get('periodo_fin', ''), '%Y-%m-%d').date()
    except ValueError:
        messages.error(request, 'Período inválido.')
        return redirect('finanzas:nomina_empleado', pk=pk)

    try:
        salario_bruto = Decimal(request.POST.get('salario_bruto', '0').replace(',', '.'))
    except Exception:
        salario_bruto = cfg.salario_base if cfg else Decimal('0')

    # Descontar adelantos pendientes
    adelantos_pend = AdelantoEmpleado.objects.filter(empleado=empleado, liquidado=False)
    total_adelantos = adelantos_pend.aggregate(s=_Sum('monto'))['s'] or Decimal('0')
    monto_pagado = max(salario_bruto - total_adelantos, Decimal('0'))

    pago = PagoEmpleado.objects.create(
        empleado=empleado,
        periodo_inicio=ini, periodo_fin=fin,
        salario_bruto=salario_bruto,
        adelantos_descontados=total_adelantos,
        monto_pagado=monto_pagado,
        descripcion=request.POST.get('descripcion', '').strip(),
        usuario_registro=request.user,
    )
    # Marcar adelantos como liquidados
    adelantos_pend.update(liquidado=True, abonado=models.F('monto'), pago=pago)
    messages.success(request, f'Pago de ${monto_pagado} registrado. Adelantos descontados: ${total_adelantos}.')
    return redirect('finanzas:nomina_empleado', pk=pk)


# =========================================================================== #
#  GASTOS FIJOS MENSUALES
# =========================================================================== #

@login_required
def gastos_fijos(request):
    items = GastoFijo.objects.all()
    total_mensual = sum(g.monto_mensual for g in items if g.activo)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'crear':
            try:
                GastoFijo.objects.create(
                    nombre=request.POST.get('nombre', '').strip(),
                    descripcion=request.POST.get('descripcion', '').strip(),
                    monto=Decimal(request.POST.get('monto', '0').replace(',', '.')),
                    dia_vencimiento=int(request.POST.get('dia_vencimiento', 1)),
                    frecuencia=request.POST.get('frecuencia', 'MENSUAL'),
                    proveedor=request.POST.get('proveedor', '').strip(),
                    activo=True,
                    usuario_registro=request.user,
                )
                messages.success(request, 'Gasto fijo registrado.')
            except Exception as e:
                messages.error(request, f'Error: {e}')
        elif action == 'eliminar':
            pk_del = request.POST.get('pk')
            GastoFijo.objects.filter(pk=pk_del).delete()
            messages.success(request, 'Gasto fijo eliminado.')
        elif action == 'toggle':
            pk_t = request.POST.get('pk')
            g = get_object_or_404(GastoFijo, pk=pk_t)
            g.activo = not g.activo
            g.save()
        return redirect('finanzas:gastos_fijos')

    return render(request, 'finanzas/gastos_fijos.html', {
        'titulo': 'Gastos Fijos Mensuales',
        'items': items,
        'total_mensual': total_mensual,
        'frecuencias': GastoFijo.FRECUENCIA_CHOICES,
    })


# =========================================================================== #
#  LÍNEAS DE CRÉDITO — CLIENTES
# =========================================================================== #

@login_required
def credito_panel(request):
    """Panel de líneas de crédito: todas las líneas activas."""
    from django.db.models import Sum as _Sum
    lineas = LineaCredito.objects.filter(activo=True).select_related('cliente').order_by(
        '-saldo_utilizado')
    total_otorgado = lineas.aggregate(t=_Sum('limite'))['t'] or Decimal('0')
    total_utilizado = lineas.aggregate(t=_Sum('saldo_utilizado'))['t'] or Decimal('0')
    return render(request, 'finanzas/credito_panel.html', {
        'titulo': 'Líneas de Crédito',
        'lineas': lineas,
        'total_otorgado': total_otorgado,
        'total_utilizado': total_utilizado,
        'disponible_total': total_otorgado - total_utilizado,
    })


@login_required
def credito_cliente(request, pk):
    """Detalle y operaciones de la línea de crédito de un cliente."""
    linea = get_object_or_404(LineaCredito, pk=pk)
    movimientos = linea.movimientos.all()[:30]

    if request.method == 'POST':
        tipo = request.POST.get('tipo')
        try:
            monto = Decimal(request.POST.get('monto', '0').replace(',', '.'))
        except Exception:
            messages.error(request, 'Monto inválido.')
            return redirect('finanzas:credito_cliente', pk=pk)

        saldo_ant = linea.saldo_utilizado
        if tipo == 'CARGO':
            if monto > linea.disponible:
                messages.error(request, f'Excede el límite disponible (${linea.disponible}).')
                return redirect('finanzas:credito_cliente', pk=pk)
            linea.saldo_utilizado += monto
        elif tipo == 'ABONO':
            linea.saldo_utilizado = max(linea.saldo_utilizado - monto, Decimal('0'))
        elif tipo == 'AJUSTE':
            linea.saldo_utilizado = monto

        linea.save()
        MovimientoCredito.objects.create(
            linea=linea, tipo=tipo, monto=monto,
            saldo_anterior=saldo_ant, saldo_nuevo=linea.saldo_utilizado,
            descripcion=request.POST.get('descripcion', '').strip(),
            usuario=request.user,
        )
        messages.success(request, f'{tipo.capitalize()} de ${monto} registrado.')
        return redirect('finanzas:credito_cliente', pk=pk)

    return render(request, 'finanzas/credito_cliente.html', {
        'titulo': f'Crédito — {linea.cliente}',
        'linea': linea,
        'movimientos': movimientos,
    })


@login_required
def credito_nuevo(request):
    """Crear o editar una línea de crédito para un cliente."""
    from clientes.models import Cliente
    if request.method == 'POST':
        cliente_id = request.POST.get('cliente')
        cliente = get_object_or_404(Cliente, pk=cliente_id)
        try:
            limite = Decimal(request.POST.get('limite', '0').replace(',', '.'))
            tasa = Decimal(request.POST.get('tasa_interes', '0').replace(',', '.'))
        except Exception:
            messages.error(request, 'Valores inválidos.')
            return redirect('finanzas:credito_panel')

        fv_str = request.POST.get('fecha_vencimiento', '').strip()
        fecha_venc = None
        if fv_str:
            try:
                from datetime import datetime as _dt
                fecha_venc = _dt.strptime(fv_str, '%Y-%m-%d').date()
            except ValueError:
                pass

        linea, created = LineaCredito.objects.get_or_create(
            cliente=cliente,
            defaults={
                'limite': limite, 'tasa_interes': tasa, 'activo': True,
                'usuario_aprobacion': request.user,
                'notas': request.POST.get('notas', '').strip(),
                'fecha_vencimiento': fecha_venc,
            }
        )
        if not created:
            linea.limite = limite
            linea.tasa_interes = tasa
            linea.notas = request.POST.get('notas', '').strip()
            linea.fecha_vencimiento = fecha_venc
            linea.save()
        messages.success(request, f'Línea de crédito {"creada" if created else "actualizada"} para {cliente}.')
        return redirect('finanzas:credito_cliente', pk=linea.pk)

    from clientes.models import Cliente
    clientes = Cliente.objects.filter(activo=True).order_by('nombre', 'apellido')
    return render(request, 'finanzas/credito_nuevo.html', {
        'titulo': 'Nueva línea de crédito',
        'clientes': clientes,
    })
