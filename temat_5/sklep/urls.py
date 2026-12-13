from django.conf import settings
from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('panel', views.panel, name='panel'),
    # przeglądarki i tak pytają o /favicon.ico – kierujemy je do wersji SVG
    path('favicon.ico', RedirectView.as_view(url=settings.STATIC_URL + 'favicon.svg', permanent=True)),
    path('api/catalog', views.catalog_view, name='api-catalog'),
    path('api/quote', views.quote, name='api-quote'),
    path('api/orders', views.create_order, name='api-orders'),
    path('api/orders/<str:order_id>', views.order_detail, name='api-order-detail'),
    path('api/orders/<str:order_id>/pay', views.pay_order, name='api-order-pay'),
    path('api/events', views.create_event, name='api-events'),
    path('api/feedback', views.create_feedback, name='api-feedback'),
    path('api/admin/dashboard', views.admin_dashboard, name='api-admin-dashboard'),
]
