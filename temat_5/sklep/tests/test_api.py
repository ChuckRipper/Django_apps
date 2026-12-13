import json

from django.test import TestCase, override_settings

from sklep.domain.catalog import DEFAULT_CONFIG, PRESETS
from sklep.models import Event, Feedback, Order, OrderItem

CUSTOMER = {
    'name': 'Jan Kowalski', 'email': 'jan@example.com', 'phone': '+48 600 100 200',
    'street': 'Lipowa 1', 'postalCode': '00-001', 'city': 'Warszawa',
}


class ApiTests(TestCase):                        # TestCase = osobna baza testowa
    def post(self, path, body, **headers):
        return self.client.post(path, json.dumps(body), content_type='application/json', **headers)

    def zamow(self, items=None, **zmiany):
        body = {'items': items or [{'config': DEFAULT_CONFIG, 'qty': 1}],
                'customer': CUSTOMER, 'acceptTerms': True, 'sessionId': 'sesja-1'}
        body.update(zmiany)
        return self.post('/api/orders', body)

    # --- katalog i wycena ---------------------------------------------------

    def test_katalog_zawiera_opcje_i_presety(self):
        dane = self.client.get('/api/catalog').json()
        self.assertEqual(len(dane['shapes']), 4)
        self.assertEqual(len(dane['presets']), len(PRESETS))
        self.assertIn('hex', dane['colors'][0])

    def test_wycena_z_ostrzezeniami_dla_pozycji(self):
        res = self.post('/api/quote', {'items': [
            {'config': {'material': 'rpet', 'extras': ['ip44']}, 'qty': 5},
            {'config': {'extras': ['ip44']}, 'qty': 1},
        ]})
        self.assertEqual(res.status_code, 200)
        dane = res.json()
        self.assertEqual(dane['qty'], 6)
        self.assertEqual(dane['discountRate'], 0.05)
        self.assertEqual(dane['items'][0]['warnings'], [])
        self.assertEqual(len(dane['items'][1]['warnings']), 1)
        self.assertEqual(dane['net'] + dane['vat'], dane['total'])

    # --- zamówienie -----------------------------------------------------------

    def test_server_ignores_client_price(self):
        items = [{'config': DEFAULT_CONFIG, 'qty': 2, 'unit': 1}]     # „sprytny” klient: 1 grosz
        res = self.post('/api/orders', {'items': items, 'customer': CUSTOMER, 'acceptTerms': True})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Order.objects.get().total, 2 * 8155)

    def test_poprawne_zamowienie_zapisuje_pozycje_i_zdarzenie(self):
        res = self.zamow(items=[{'config': DEFAULT_CONFIG, 'qty': 3},
                                {'config': PRESETS[1]['config'], 'qty': 2}])
        self.assertEqual(res.status_code, 201)
        dane = res.json()
        self.assertTrue(dane['id'].startswith('LMP-'))
        self.assertEqual(dane['status'], Order.Status.PENDING)
        zamowienie = Order.objects.get(id=dane['id'])
        self.assertEqual(zamowienie.items.count(), 2)
        self.assertEqual(zamowienie.discount, 3914)            # 5% od 78 285 gr
        zdarzenie = Event.objects.get(type='order_placed')
        self.assertEqual(zdarzenie.session_id, 'sesja-1')
        self.assertEqual(zdarzenie.payload['orderId'], dane['id'])

    def test_uszkodzony_json(self):
        res = self.client.post('/api/orders', '{"items": [', content_type='application/json')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()['error'], 'Niepoprawny JSON')

    def test_nieznana_opcja_daje_400_z_details(self):
        res = self.zamow(items=[{'config': {'material': 'zloto'}, 'qty': 1}])
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()['details'][0]['field'], 'items.0.config')
        self.assertFalse(Order.objects.exists())

    def test_bledne_dane_klienta_nie_tworza_zamowienia(self):
        przypadki = {
            'email': {'customer': {**CUSTOMER, 'email': 'nie-email'}},
            'kod': {'customer': {**CUSTOMER, 'postalCode': '00001'}},
            'ilosc': {'items': [{'config': DEFAULT_CONFIG, 'qty': 0}]},
            'regulamin': {'acceptTerms': False},
        }
        for nazwa, zmiana in przypadki.items():
            with self.subTest(nazwa):
                res = self.zamow(**zmiana)
                self.assertEqual(res.status_code, 400)
                self.assertIn('details', res.json())
        self.assertFalse(Order.objects.exists())
        self.assertFalse(OrderItem.objects.exists())

    def test_szczegoly_zamowienia_bez_danych_osobowych(self):
        numer = self.zamow().json()['id']
        dane = self.client.get(f'/api/orders/{numer}').json()
        self.assertEqual(dane['total'], 8155)
        self.assertNotIn('jan@example.com', json.dumps(dane))

    def test_nieznane_zamowienie_404(self):
        res = self.client.get('/api/orders/NIEISTNIEJE')
        self.assertEqual(res.status_code, 404)
        self.assertIn('error', res.json())

    def test_zla_metoda_405_w_formacie_json(self):
        res = self.client.get('/api/orders')
        self.assertEqual(res.status_code, 405)
        self.assertIn('error', res.json())

    # --- zdarzenia i opinie ---------------------------------------------------

    def test_znane_zdarzenie_zapisane(self):
        res = self.post('/api/events', {'sessionId': 's1', 'type': 'option_changed',
                                        'payload': {'field': 'size', 'value': 'L'}})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Event.objects.get().payload['value'], 'L')

    def test_nieznany_typ_zdarzenia_odrzucony(self):
        res = self.post('/api/events', {'sessionId': 's1', 'type': 'hack'})
        self.assertEqual(res.status_code, 400)
        self.assertFalse(Event.objects.exists())

    def test_opinia_do_zamowienia(self):
        numer = self.zamow().json()['id']
        res = self.post('/api/feedback', {'orderId': numer, 'rating': 5, 'comment': 'Piękny!'})
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Feedback.objects.get().order_id, numer)

    def test_opinia_z_ocena_poza_zakresem(self):
        for ocena in (0, 6):
            with self.subTest(ocena=ocena):
                self.assertEqual(self.post('/api/feedback', {'rating': ocena}).status_code, 400)
        self.assertFalse(Feedback.objects.exists())

    # --- panel ------------------------------------------------------------------

    @override_settings(ADMIN_TOKEN='tajny-token')
    def test_dashboard_wymaga_tokenu(self):
        self.assertEqual(self.client.get('/api/admin/dashboard').status_code, 401)
        zly = self.client.get('/api/admin/dashboard', HTTP_AUTHORIZATION='Bearer zly')
        self.assertEqual(zly.status_code, 401)
        bez_schematu = self.client.get('/api/admin/dashboard', HTTP_AUTHORIZATION='tajny-token')
        self.assertEqual(bez_schematu.status_code, 401)
        dobry = self.client.get('/api/admin/dashboard', HTTP_AUTHORIZATION='Bearer tajny-token')
        self.assertEqual(dobry.status_code, 200)

    @override_settings(ADMIN_TOKEN='tajny-token')
    def test_dashboard_liczy_zamowienia_bez_anulowanych(self):
        self.zamow()
        anulowane = Order.objects.get(id=self.zamow(items=[{'config': DEFAULT_CONFIG, 'qty': 4}])
                                      .json()['id'])
        anulowane.status = Order.Status.CANCELLED
        anulowane.save()
        self.post('/api/events', {'sessionId': 'sesja-1', 'type': 'config_started'})
        dane = self.client.get('/api/admin/dashboard',
                               HTTP_AUTHORIZATION='Bearer tajny-token').json()
        self.assertEqual(dane['orders'], 1)
        self.assertEqual(dane['revenue'], 8155)
        self.assertEqual(dane['cancelled'], 1)
        self.assertEqual(dane['topMaterials'], [{'value': 'papier', 'qty': 1}])
        self.assertEqual(dane['funnel'][0], {'step': 'config_started', 'sessions': 1})
        self.assertEqual(dane['funnel'][2], {'step': 'order_placed', 'sessions': 1})

    @override_settings(ADMIN_TOKEN='tajny-token')
    def test_dashboard_na_pustej_bazie(self):
        dane = self.client.get('/api/admin/dashboard',
                               HTTP_AUTHORIZATION='Bearer tajny-token').json()
        self.assertEqual((dane['orders'], dane['revenue'], dane['conversion']), (0, 0, 0))
        self.assertIsNone(dane['feedback']['average'])


class StronaTests(TestCase):
    def test_strona_konfiguratora(self):
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'js/app.js')
        self.assertContains(res, 'aria-live="polite"')

    def test_favicon(self):
        self.assertContains(self.client.get('/'), 'favicon.svg')
        res = self.client.get('/favicon.ico')
        self.assertEqual(res.status_code, 301)
        self.assertTrue(res['Location'].endswith('favicon.svg'))
