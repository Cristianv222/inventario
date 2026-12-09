from django.urls import path

from . import views

app_name = 'finanzas'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('libro-mayor/', views.libro_mayor, name='libro_mayor'),
    path('balance-comprobacion/', views.balance_comprobacion, name='balance_comprobacion'),
    path('estado-resultados/', views.estado_resultados, name='estado_resultados'),
    path('balance-general/', views.balance_general, name='balance_general'),
    path('flujo-caja/', views.flujo_caja, name='flujo_caja'),
    # Operaciones contables
    path('apertura/', views.apertura_saldos, name='apertura_saldos'),
    path('periodos/', views.gestion_periodos, name='gestion_periodos'),
    path('periodos/cerrar/', views.cerrar_periodo_view, name='cerrar_periodo'),
    path('periodos/reabrir/', views.reabrir_periodo_view, name='reabrir_periodo'),
    path('cierre-anual/', views.cierre_anual, name='cierre_anual'),
    # Asientos contables
    path('asientos/', views.asientos, name='asientos'),
    path('asientos/<int:pk>/', views.asiento_detalle, name='asiento_detalle'),
    # Gastos fijos
    path('gastos-fijos/', views.gastos_fijos, name='gastos_fijos'),
    # Crédito clientes
    path('credito/', views.credito_panel, name='credito_panel'),
    path('credito/nuevo/', views.credito_nuevo, name='credito_nuevo'),
    path('credito/<int:pk>/', views.credito_cliente, name='credito_cliente'),
    # Nómina
    path('nomina/', views.nomina_panel, name='nomina_panel'),
    path('nomina/empleado/nuevo/', views.nomina_config_empleado, name='nomina_config_empleado'),
    path('nomina/empleado/<int:pk>/config/', views.nomina_config_empleado, name='nomina_config_empleado_pk'),
    path('nomina/empleado/<int:pk>/', views.nomina_empleado, name='nomina_empleado'),
    path('nomina/empleado/<int:pk>/adelanto/', views.nomina_adelanto_empleado, name='nomina_adelanto_empleado'),
    path('nomina/empleado/<int:pk>/pago/', views.nomina_pago_empleado, name='nomina_pago_empleado'),
]
