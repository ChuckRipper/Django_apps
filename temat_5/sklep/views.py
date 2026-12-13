import hmac
import json
import secrets
from functools import partial, wraps

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse as _JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from pydantic import ValidationError

from .domain import catalog
from .domain.pricing import config_warnings, normalize_config, price_cart, price_item
from .models import Event, Feedback, Order, OrderItem
from .schemas import EventIn, FeedbackIn, OrderIn, PaymentIn, QuoteIn
from .services import analytics, notifications

# Polskie znaki w odpowiedziach zamiast sekwencji \u0105 – czytelniej w curl i DevTools.
JsonResponse = partial(_JsonResponse, json_dumps_params={'ensure_ascii': False})


# ---------------------------------------------------------------------------
# Obsługa błędów i parsowanie wejścia
# ---------------------------------------------------------------------------

class ApiError(Exception):
    def __init__(self, status, error, details=None):
        super().__init__(error)
        self.status, self.error, self.details = status, error, details


def api_view(view):
    """JSON API bez CSRF: nie używamy ciasteczek do logowania, admin ma token Bearer."""
    @csrf_exempt
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except ApiError as e:
            body = {'error': e.error} | ({'details': e.details} if e.details else {})
            return JsonResponse(body, status=e.status)
    return wrapper


def methods(*dozwolone):
    """Jak require_http_methods, ale 405 w tym samym formacie JSON co inne błędy."""
    def dekorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in dozwolone:
                raise ApiError(405, 'Niedozwolona metoda')
            return view(request, *args, **kwargs)
        return wrapper
    return dekorator


def parse(schema, request):
    try:
        data = json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ApiError(400, 'Niepoprawny JSON')
    try:
        return schema.model_validate(data)
    except ValidationError as e:
        details = [{'field': '.'.join(map(str, err['loc'])), 'message': err['msg']}
                   for err in e.errors()]
        raise ApiError(400, 'Niepoprawne dane', details)


def require_admin(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        naglowek = request.headers.get('Authorization', '')
        schemat, _, token = naglowek.partition(' ')
        # compare_digest porównuje w stałym czasie – zwykłe == kończy na pierwszej
        # różnicy, więc czas odpowiedzi zdradzałby, ile znaków tokenu jest dobrych.
        if schemat != 'Bearer' or not hmac.compare_digest(
            token.encode(), settings.ADMIN_TOKEN.encode()
        ):
            raise ApiError(401, 'Brak dostępu')
        return view(request, *args, **kwargs)
    return wrapper


def new_order_id():
    return f"LMP-{timezone.localdate():%Y%m%d}-{secrets.token_hex(2).upper()}"


def normalize_items(items):
    """Normalizuje konfiguracje wszystkich pozycji; jakikolwiek błąd → 400."""
    pozycje, details = [], []
    for nr, item in enumerate(items):
        config, errors = normalize_config(item.config)
        details += [{'field': f'items.{nr}.config', 'message': blad} for blad in errors]
        pozycje.append({'config': config, 'qty': item.qty})
    if details:
        raise ApiError(400, 'Niepoprawna konfiguracja', details)
    return pozycje


# ---------------------------------------------------------------------------
# Strony
# ---------------------------------------------------------------------------

@require_GET
def index(request):
    return render(request, 'sklep/index.html')


@require_GET
def panel(request):
    # Strona jest publiczna, ale bez tokenu nie pokaże żadnych danych – chroni je API.
    return render(request, 'sklep/panel.html')


# ---------------------------------------------------------------------------
# Endpointy klienta
# ---------------------------------------------------------------------------

def _lista(slownik):
    return [{'id': kod} | dane for kod, dane in slownik.items()]


@api_view
@methods('GET')
def catalog_view(request):
    return JsonResponse({
        'sizes': _lista(catalog.SIZES),
        'shapes': _lista(catalog.SHAPES),
        'materials': _lista(catalog.MATERIALS),
        'colors': _lista(catalog.COLORS),
        'patterns': _lista(catalog.PATTERNS),
        'lights': _lista(catalog.LIGHTS),
        'extras': _lista(catalog.EXTRAS),
        'presets': catalog.PRESETS,
        'defaultConfig': catalog.DEFAULT_CONFIG,
        'quantityDiscounts': catalog.QUANTITY_DISCOUNTS,
        'vatRate': catalog.VAT_RATE,
        'maxTextLength': catalog.MAX_TEXT_LENGTH,
    })


@api_view
@methods('POST')
def quote(request):
    data = parse(QuoteIn, request)
    pozycje = normalize_items(data.items)
    wycena = price_cart(pozycje)
    for pozycja, wynik in zip(pozycje, wycena['items']):
        wynik['config'] = pozycja['config']
        wynik['lines'] = price_item(pozycja['config'])['lines']
        wynik['warnings'] = config_warnings(pozycja['config'])
    return JsonResponse(wycena)


@api_view
@methods('POST')
def create_order(request):
    data = parse(OrderIn, request)
    pozycje = normalize_items(data.items)
    wycena = price_cart(pozycje)          # cenę liczy WYŁĄCZNIE serwer
    klient = data.customer

    with transaction.atomic():
        numer = new_order_id()
        while Order.objects.filter(id=numer).exists():
            numer = new_order_id()
        zamowienie = Order.objects.create(
            id=numer,
            gross=wycena['gross'], discount=wycena['discount'], total=wycena['total'],
            net=wycena['net'], vat=wycena['vat'],
            customer_name=klient.name, email=klient.email, phone=klient.phone,
            street=klient.street, postal_code=klient.postalCode, city=klient.city,
            session_id=data.sessionId, payment_token=secrets.token_urlsafe(24),
        )
        OrderItem.objects.bulk_create([
            OrderItem(order=zamowienie, config=pozycja['config'], qty=wynik['qty'],
                      unit_price=wynik['unit'], value=wynik['value'])
            for pozycja, wynik in zip(pozycje, wycena['items'])
        ])
        Event.objects.create(
            type=Event.Type.ORDER_PLACED, session_id=data.sessionId or numer,
            payload={'orderId': numer, 'total': wycena['total'], 'qty': wycena['qty']},
        )
        # e-mail dopiero po zatwierdzeniu transakcji – nie wyślemy potwierdzenia
        # zamówienia, którego ostatecznie nie ma w bazie
        transaction.on_commit(lambda: notifications.order_received(zamowienie))

    return JsonResponse(
        {'id': zamowienie.id, 'total': zamowienie.total, 'status': zamowienie.status,
         'paymentToken': zamowienie.payment_token},
        status=201,
    )


BLIK_ODRZUCONY = '000000'      # kod testowy: symuluje odrzucenie płatności w banku


@api_view
@methods('POST')
def pay_order(request, order_id):
    """Rozbudowa 9: symulacja bramki płatniczej (BLIK albo szybki przelew)."""
    data = parse(PaymentIn, request)
    with transaction.atomic():
        zamowienie = Order.objects.select_for_update().filter(id=order_id).first()
        if zamowienie is None or not hmac.compare_digest(
            data.token.encode(), zamowienie.payment_token.encode()
        ):
            raise ApiError(404, 'Nie znaleziono zamówienia')
        if zamowienie.status != Order.Status.PENDING:
            raise ApiError(409, f'Zamówienie ma status „{zamowienie.get_status_display()}”')
        if data.method == 'blik' and data.blikCode == BLIK_ODRZUCONY:
            raise ApiError(402, 'Płatność odrzucona przez bank')
        zamowienie.status = Order.Status.PAID
        zamowienie.payment_method = data.method
        zamowienie.paid_at = timezone.now()
        zamowienie.save(update_fields=['status', 'payment_method', 'paid_at'])
        transaction.on_commit(lambda: notifications.payment_confirmed(zamowienie))
    return JsonResponse({'id': zamowienie.id, 'status': zamowienie.status,
                         'statusLabel': zamowienie.get_status_display()})


@api_view
@methods('GET')
def order_detail(request, order_id):
    try:
        zamowienie = Order.objects.prefetch_related('items').get(id=order_id)
    except Order.DoesNotExist:
        raise ApiError(404, 'Nie znaleziono zamówienia')
    # Bez danych osobowych: numer zamówienia to nie hasło, każdy może go zgadnąć.
    return JsonResponse({
        'id': zamowienie.id,
        'status': zamowienie.status,
        'statusLabel': zamowienie.get_status_display(),
        'createdAt': zamowienie.created_at.isoformat(),
        'items': [{'config': p.config, 'qty': p.qty, 'unit': p.unit_price, 'value': p.value}
                  for p in zamowienie.items.all()],
        'gross': zamowienie.gross, 'discount': zamowienie.discount, 'total': zamowienie.total,
        'net': zamowienie.net, 'vat': zamowienie.vat,
    })


@api_view
@methods('POST')
def create_event(request):
    data = parse(EventIn, request)
    Event.objects.create(type=data.type, session_id=data.sessionId, payload=data.payload)
    return JsonResponse({'ok': True}, status=201)


@api_view
@methods('POST')
def create_feedback(request):
    data = parse(FeedbackIn, request)
    zamowienie = None
    if data.orderId:
        zamowienie = Order.objects.filter(id=data.orderId).first()
        if zamowienie is None:
            raise ApiError(400, 'Niepoprawne dane',
                           [{'field': 'orderId', 'message': 'Nie ma takiego zamówienia'}])
    opinia = Feedback.objects.create(order=zamowienie, rating=data.rating,
                                     comment=data.comment.strip())
    return JsonResponse({'id': opinia.id}, status=201)


# ---------------------------------------------------------------------------
# Endpointy pracownika
# ---------------------------------------------------------------------------

@api_view
@methods('GET')
@require_admin
def admin_dashboard(request):
    try:
        dni = int(request.GET.get('days', 30))
    except ValueError:
        raise ApiError(400, 'Niepoprawne dane', [{'field': 'days', 'message': 'Oczekiwano liczby'}])
    dni = min(max(dni, 1), 365)
    return JsonResponse(analytics.dashboard(dni))
