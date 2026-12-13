from django.urls import path

from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('panel', views.panel, name='panel'),
    path('api/catalog', views.catalog_view, name='api-catalog'),
    path('api/quote', views.quote, name='api-quote'),
    path('api/orders', views.create_order, name='api-orders'),
    path('api/orders/<str:order_id>', views.order_detail, name='api-order-detail'),
    path('api/orders/<str:order_id>/pay', views.pay_order, name='api-order-pay'),
    path('api/events', views.create_event, name='api-events'),
    path('api/feedback', views.create_feedback, name='api-feedback'),
    path('api/admin/dashboard', views.admin_dashboard, name='api-admin-dashboard'),
]
