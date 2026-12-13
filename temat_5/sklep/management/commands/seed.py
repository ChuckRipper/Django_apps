"""Dane demonstracyjne dla panelu: sesje, zdarzenia, zamówienia i opinie z N dni.

Stały random.seed sprawia, że przy każdym uruchomieniu powstaje ten sam zestaw
danych (przesunięty względem dzisiejszej daty), więc panel wygląda tak samo.
"""

import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from sklep.domain.catalog import (
    COLORS, EXTRAS, LIGHTS, MATERIALS, PATTERNS, PRESETS, SHAPES, SIZES,
)
from sklep.domain.pricing import normalize_config, price_cart
from sklep.models import Event, Feedback, Order, OrderItem

ZIARNO = 2026

IMIONA = ['Anna', 'Piotr', 'Katarzyna', 'Tomasz', 'Magdalena', 'Michał', 'Agnieszka',
          'Paweł', 'Joanna', 'Krzysztof', 'Ewa', 'Marcin', 'Zofia', 'Jakub']
NAZWISKA = ['Nowak', 'Wiśniewska', 'Wójcik', 'Kowalczyk', 'Kamińska', 'Lewandowski',
            'Zielińska', 'Szymański', 'Woźniak', 'Dąbrowska', 'Kozłowski', 'Mazur']
MIASTA = [('Poznań', '60-'), ('Warszawa', '00-'), ('Kraków', '30-'), ('Wrocław', '50-'),
          ('Gdańsk', '80-'), ('Katowice', '40-'), ('Łódź', '90-'), ('Lublin', '20-')]
ULICE = ['Lipowa', 'Ogrodowa', 'Słoneczna', 'Polna', 'Leśna', 'Kwiatowa', 'Długa', 'Krótka']
KOMENTARZE = {
    5: ['Piękny lampion, dokładnie jak na podglądzie.', 'Świetny konfigurator, szybka wysyłka.',
        'Kupiłam na prezent – zachwyt gwarantowany.', ''],
    4: ['Bardzo ładny, ale czekałem trochę dłużej.', 'Fajne kolory, przydałby się większy wybór wzorów.', ''],
    3: ['Ok, choć światło jest słabsze, niż myślałem.', 'Brakuje mi rozmiaru XL.'],
    2: ['Papier lekko porysowany przy odbiorze.'],
    1: ['Paczka dotarła uszkodzona.'],
}


def losowa_konfiguracja(rnd):
    """Połowa klientów zaczyna od presetu, reszta składa lampion od zera."""
    if rnd.random() < 0.5:
        config = dict(rnd.choice(PRESETS)['config'])
    else:
        config = {
            'shape': rnd.choices(list(SHAPES), weights=[5, 4, 3, 2])[0],
            'size': rnd.choices(list(SIZES), weights=[3, 5, 2])[0],
            'material': rnd.choices(list(MATERIALS), weights=[6, 3, 2, 3])[0],
            'color': rnd.choice(list(COLORS)),
            'pattern': rnd.choice(list(PATTERNS)),
            'light': rnd.choices(list(LIGHTS), weights=[6, 2, 3, 2, 2])[0],
            'extras': rnd.sample(list(EXTRAS), k=rnd.choices([0, 1, 2], weights=[5, 4, 1])[0]),
            'text': '',
        }
        if 'personalizacja' in config['extras']:
            config['text'] = rnd.choice(['Dla Mamy', 'Sto lat!', 'Ogród Ani', 'Kocham Cię'])
    config, bledy = normalize_config(config)
    assert not bledy, bledy
    return config


class Command(BaseCommand):
    help = 'Usuwa dane sklepu i wypełnia bazę danymi demonstracyjnymi z ostatnich N dni.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=60)

    @transaction.atomic
    def handle(self, *args, days, **options):
        rnd = random.Random(ZIARNO)
        Feedback.objects.all().delete()
        Event.objects.all().delete()
        Order.objects.all().delete()          # pozycje znikają kaskadowo

        strefa = timezone.get_current_timezone()
        dzis = timezone.localdate()
        zdarzenia, liczba_zamowien = [], 0

        for dni_temu in range(days - 1, -1, -1):
            dzien = dzis - timedelta(days=dni_temu)
            weekend = dzien.weekday() >= 5
            trend = 1 + (days - dni_temu) / days            # ruch rośnie w czasie
            sesji = int(rnd.randint(6, 14) * trend * (1.5 if weekend else 1))

            for _ in range(sesji):
                sesja = f'{rnd.getrandbits(64):016x}'
                chwila = timezone.make_aware(
                    datetime.combine(dzien, time(rnd.randint(7, 22), rnd.randint(0, 59))), strefa,
                )
                if chwila > timezone.now():
                    chwila = timezone.now() - timedelta(minutes=rnd.randint(1, 120))

                def zdarzenie(typ, payload=None, po_minutach=0):
                    zdarzenia.append(Event(type=typ, session_id=sesja, payload=payload or {},
                                           created_at=chwila + timedelta(minutes=po_minutach)))

                zdarzenie('config_started')
                for krok in range(rnd.randint(1, 8)):
                    pole = rnd.choice(['shape', 'size', 'material', 'color', 'pattern', 'light'])
                    zdarzenie('option_changed', {'field': pole}, po_minutach=krok)

                # nie każda sesja kończy się zamówieniem
                if rnd.random() > 0.55:
                    continue
                pozycje = [{'config': losowa_konfiguracja(rnd),
                            'qty': rnd.choices([1, 2, 3, 5, 10, 25], weights=[30, 20, 10, 6, 3, 1])[0]}
                           for _ in range(rnd.choices([1, 2, 3], weights=[6, 3, 1])[0])]
                for pozycja in pozycje:
                    zdarzenie('added_to_cart', {'qty': pozycja['qty']}, po_minutach=9)
                if rnd.random() > 0.45:
                    continue

                wycena = price_cart(pozycje)
                imie, nazwisko = rnd.choice(IMIONA), rnd.choice(NAZWISKA)
                miasto, kod = rnd.choice(MIASTA)
                numer = f'LMP-{dzien:%Y%m%d}-{rnd.getrandbits(16):04X}'
                while Order.objects.filter(id=numer).exists():
                    numer = f'LMP-{dzien:%Y%m%d}-{rnd.getrandbits(16):04X}'
                status = rnd.choices(list(Order.Status), weights=[2, 12, 1])[0]
                if dni_temu < 2:
                    status = Order.Status.PENDING
                zamowienie = Order.objects.create(
                    id=numer, created_at=chwila + timedelta(minutes=14), status=status,
                    gross=wycena['gross'], discount=wycena['discount'], total=wycena['total'],
                    net=wycena['net'], vat=wycena['vat'],
                    customer_name=f'{imie} {nazwisko}',
                    email=f'{imie.lower()}.{rnd.randint(1, 999)}@example.com',
                    street=f'{rnd.choice(ULICE)} {rnd.randint(1, 120)}',
                    postal_code=f'{kod}{rnd.randint(0, 999):03d}', city=miasto, session_id=sesja,
                    payment_token=f'{rnd.getrandbits(128):032x}',
                    payment_method=rnd.choice(['blik', 'przelew']) if status == Order.Status.PAID else '',
                    paid_at=chwila + timedelta(minutes=20) if status == Order.Status.PAID else None,
                )
                OrderItem.objects.bulk_create([
                    OrderItem(order=zamowienie, config=p['config'], qty=w['qty'],
                              unit_price=w['unit'], value=w['value'])
                    for p, w in zip(pozycje, wycena['items'])
                ])
                zdarzenie('order_placed', {'orderId': numer, 'total': wycena['total']}, po_minutach=14)
                liczba_zamowien += 1

                if status != Order.Status.CANCELLED and rnd.random() < 0.4:
                    ocena = rnd.choices([5, 4, 3, 2, 1], weights=[10, 6, 2, 1, 1])[0]
                    Feedback.objects.create(
                        order=zamowienie, rating=ocena, comment=rnd.choice(KOMENTARZE[ocena]),
                        created_at=chwila + timedelta(minutes=16),
                    )

        Event.objects.bulk_create(zdarzenia, batch_size=1000)
        self.stdout.write(self.style.SUCCESS(
            f'Dane z {days} dni: {liczba_zamowien} zamówień, {len(zdarzenia)} zdarzeń, '
            f'{Feedback.objects.count()} opinii.'
        ))
