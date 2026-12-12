from django.db import IntegrityError, transaction
from django.test import TestCase

from sklep.domain.catalog import DEFAULT_CONFIG
from sklep.models import Event, Feedback, Order, OrderItem


def nowe_zamowienie(**zmiany):
    dane = dict(
        id='LMP-20261212-AB12', gross=8155, discount=0, total=8155, net=6630, vat=1525,
        customer_name='Jan Kowalski', email='jan@example.com', street='Lipowa 1',
        postal_code='00-001', city='Warszawa',
    )
    dane.update(zmiany)
    return Order.objects.create(**dane)


class ModeleTests(TestCase):
    def test_zamowienie_z_pozycjami(self):
        zamowienie = nowe_zamowienie()
        OrderItem.objects.create(order=zamowienie, config=DEFAULT_CONFIG, qty=1,
                                 unit_price=8155, value=8155)
        self.assertEqual(zamowienie.status, Order.Status.PENDING)
        self.assertEqual(zamowienie.items.get().config['material'], 'papier')

    def test_ocena_poza_zakresem_odrzucana_przez_baze(self):
        for ocena in (0, 6):
            with self.subTest(ocena=ocena), self.assertRaises(IntegrityError):
                with transaction.atomic():
                    Feedback.objects.create(rating=ocena)

    def test_pozycja_z_iloscia_zero_odrzucana_przez_baze(self):
        zamowienie = nowe_zamowienie()
        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderItem.objects.create(order=zamowienie, config=DEFAULT_CONFIG, qty=0,
                                     unit_price=8155, value=0)

    def test_zdarzenie_ma_indeks_typ_data(self):
        indeksy = [tuple(i.fields) for i in Event._meta.indexes]
        self.assertIn(('type', 'created_at'), indeksy)
