import json

from django.core import mail
from django.test import TestCase

from sklep.domain.catalog import DEFAULT_CONFIG
from sklep.models import Order

CUSTOMER = {'name': 'Jan Kowalski', 'email': 'jan@example.com', 'street': 'Lipowa 1',
            'postalCode': '00-001', 'city': 'Warszawa'}


class PlatnoscTests(TestCase):
    def post(self, path, body):
        return self.client.post(path, json.dumps(body), content_type='application/json')

    def setUp(self):
        with self.captureOnCommitCallbacks(execute=True):
            dane = self.post('/api/orders', {'items': [{'config': DEFAULT_CONFIG, 'qty': 1}],
                                             'customer': CUSTOMER, 'acceptTerms': True}).json()
        self.numer, self.token = dane['id'], dane['paymentToken']

    def zaplac(self, **zmiany):
        body = {'token': self.token, 'method': 'blik', 'blikCode': '123456'} | zmiany
        with self.captureOnCommitCallbacks(execute=True):
            return self.post(f'/api/orders/{self.numer}/pay', body)

    def test_potwierdzenie_zamowienia_wyslane_mailem(self):
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.numer, mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ['jan@example.com'])

    def test_platnosc_blik_zmienia_status_i_wysyla_mail(self):
        res = self.zaplac()
        self.assertEqual(res.status_code, 200)
        zamowienie = Order.objects.get()
        self.assertEqual(zamowienie.status, Order.Status.PAID)
        self.assertEqual(zamowienie.payment_method, 'blik')
        self.assertIsNotNone(zamowienie.paid_at)
        self.assertEqual(len(mail.outbox), 2)

    def test_zly_token_jak_nieistniejace_zamowienie(self):
        self.assertEqual(self.zaplac(token='x' * 32).status_code, 404)
        self.assertEqual(Order.objects.get().status, Order.Status.PENDING)

    def test_odrzucony_kod_blik(self):
        self.assertEqual(self.zaplac(blikCode='000000').status_code, 402)
        self.assertEqual(Order.objects.get().status, Order.Status.PENDING)

    def test_blik_bez_kodu_i_zly_format(self):
        self.assertEqual(self.zaplac(blikCode='').status_code, 400)
        self.assertEqual(self.zaplac(blikCode='12ab56').status_code, 400)

    def test_podwojna_platnosc_odrzucona(self):
        self.assertEqual(self.zaplac(method='przelew', blikCode='').status_code, 200)
        self.assertEqual(self.zaplac().status_code, 409)
        self.assertEqual(len(mail.outbox), 2)

    def test_anulowanego_nie_da_sie_oplacic(self):
        Order.objects.update(status=Order.Status.CANCELLED)
        self.assertEqual(self.zaplac().status_code, 409)
