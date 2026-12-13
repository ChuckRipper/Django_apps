from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from sklep.models import Event, Feedback, Order
from sklep.services.analytics import dashboard


class SeedTests(TestCase):
    def uruchom(self, dni=14):
        call_command('seed', days=dni, stdout=StringIO())
        return (Order.objects.count(), Event.objects.count(), Feedback.objects.count(),
                sorted(Order.objects.values_list('total', flat=True)))

    def test_powtarzalne_dane(self):
        self.assertEqual(self.uruchom(), self.uruchom())

    def test_nie_kazda_sesja_konczy_sie_zamowieniem(self):
        self.uruchom()
        lejek = {k['step']: k['sessions'] for k in dashboard(14)['funnel']}
        self.assertGreater(lejek['order_placed'], 0)
        self.assertLess(lejek['order_placed'], lejek['added_to_cart'])
        self.assertLess(lejek['added_to_cart'], lejek['config_started'])

    def test_kwoty_zamowien_sie_zgadzaja(self):
        self.uruchom()
        for zamowienie in Order.objects.prefetch_related('items'):
            suma = 0
            for pozycja in zamowienie.items.all():
                suma += pozycja.value
            self.assertEqual(suma, zamowienie.gross)
            self.assertEqual(zamowienie.net + zamowienie.vat, zamowienie.total)


class PanelStronaTests(TestCase):
    def test_strona_panelu_bez_danych_w_html(self):
        res = self.client.get('/panel')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'js/panel.js')
