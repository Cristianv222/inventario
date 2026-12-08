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
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import AsientoContable, CuentaContable, PeriodoContable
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
            t=_Sum('precio_total'))['t'] or D('0')
    except Exception:
        _op.setdefault('ordenes_abiertas', 0)
        _op.setdefault('taller_hoy', D('0'))

    ctx = {
        'titulo': 'Panel ERP',
        'num_cuentas': CuentaContable.objects.filter(activa=True).count(),
        'num_asientos': AsientoContable.objects.filter(
            estado=AsientoContable.ESTADO_MAYORIZADO).count(),
        'periodos_abiertos': PeriodoContable.objects.filter(cerrado=False).count(),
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
