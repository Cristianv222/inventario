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
]
