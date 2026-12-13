"""Analityka dla panelu pracownika – same zapytania ORM, bez surowego SQL."""

from datetime import timedelta

from django.db.models import Avg, Count, Sum
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import TruncDate
from django.utils import timezone

from ..models import Event, Feedback, Order, OrderItem

FUNNEL = ['config_started', 'added_to_cart', 'order_placed']


def funnel(days=30):
    start = timezone.now() - timedelta(days=days)
    rows = (Event.objects.filter(created_at__gte=start, type__in=FUNNEL)
            .order_by()
            .values('type')
            .annotate(sessions=Count('session_id', distinct=True)))     # liczymy SESJE, nie kliknięcia
    counts = {r['type']: r['sessions'] for r in rows}
    return [{'step': t, 'sessions': counts.get(t, 0)} for t in FUNNEL]


def _popularne(zamowienia, klucz, limit=5):
    """Najczęściej zamawiane wartości pola konfiguracji, ważone liczbą sztuk.

    Grupujemy po kluczu JSON w bazie (KeyTextTransform), zamiast wczytywać
    wszystkie pozycje do Pythona – liczy baza, a do aplikacji trafia kilka wierszy.
    """
    rows = (OrderItem.objects.filter(order__in=zamowienia)
            .annotate(wartosc=KeyTextTransform(klucz, 'config'))
            .values('wartosc')
            .annotate(sztuk=Sum('qty'))
            .order_by('-sztuk', 'wartosc')[:limit])
    return [{'value': r['wartosc'], 'qty': r['sztuk']} for r in rows]


def dashboard(days=30):
    start = timezone.now() - timedelta(days=days)
    # .order_by() czyści domyślne sortowanie z Meta – inaczej trafiłoby do GROUP BY
    zamowienia = (Order.objects.filter(created_at__gte=start)
                  .exclude(status=Order.Status.CANCELLED)
                  .order_by())

    suma = zamowienia.aggregate(orders=Count('id'), revenue=Sum('total'))
    liczba = suma['orders']
    przychod = suma['revenue'] or 0          # Sum na pustym zbiorze zwraca None

    dzienna = (zamowienia.annotate(day=TruncDate('created_at'))
               .values('day')
               .annotate(orders=Count('id'), revenue=Sum('total'))
               .order_by('day'))

    opinie = Feedback.objects.filter(created_at__gte=start)
    srednia = opinie.aggregate(avg=Avg('rating'))['avg']

    lejek = funnel(days)
    rozpoczete = lejek[0]['sessions']
    zamowione = lejek[-1]['sessions']

    return {
        'days': days,
        'orders': liczba,
        'revenue': przychod,
        'averageOrder': przychod // liczba if liczba else 0,
        'paid': zamowienia.filter(status=Order.Status.PAID).count(),
        'cancelled': Order.objects.filter(created_at__gte=start,
                                          status=Order.Status.CANCELLED).count(),
        'daily': [{'day': r['day'].isoformat(), 'orders': r['orders'], 'revenue': r['revenue']}
                  for r in dzienna],
        'topMaterials': _popularne(zamowienia, 'material'),
        'topShapes': _popularne(zamowienia, 'shape'),
        'funnel': lejek,
        'conversion': round(zamowione / rozpoczete, 4) if rozpoczete else 0,
        'feedback': {
            'count': opinie.count(),
            'average': round(srednia, 2) if srednia is not None else None,
            'latest': [
                {'rating': f.rating, 'comment': f.comment, 'orderId': f.order_id,
                 'createdAt': f.created_at.isoformat()}
                for f in opinie[:10]
            ],
        },
    }
