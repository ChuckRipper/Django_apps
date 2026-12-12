from django.test import SimpleTestCase      # bez bazy danych – szybkie

from sklep.domain.catalog import DEFAULT_CONFIG, MAX_TEXT_LENGTH, PRESETS
from sklep.domain.pricing import (
    config_warnings, normalize_config, price_cart, price_item, round_half_up,
)

BASE, _ = normalize_config(DEFAULT_CONFIG)
OGRODOWA_NOC, _ = normalize_config(
    next(p['config'] for p in PRESETS if p['id'] == 'ogrodowa_noc')
)


def koszyk(qty, config=BASE):
    return price_cart([{'config': config, 'qty': qty}])


class ZaokraglanieTests(SimpleTestCase):
    def test_polowki_w_gore_a_nie_do_parzystej(self):
        self.assertEqual(round_half_up(2.5), 3)
        self.assertEqual(round_half_up(3.5), 4)
        self.assertEqual(round_half_up(2.4999), 2)


class PricingTests(SimpleTestCase):
    def test_default_config_price(self):
        self.assertEqual(price_item(BASE)['unit'], 8155)

    def test_linia_ksztaltu_o_cenie_zero_jest_pomijana(self):
        etykiety = [linia['label'] for linia in price_item(BASE)['lines']]
        self.assertEqual(len(etykiety), 2)
        self.assertFalse(any(e.startswith('Kształt') for e in etykiety))

    def test_wplyw_rozmiaru(self):
        ceny = {r: price_item({**BASE, 'size': r})['unit'] for r in ('S', 'M', 'L')}
        self.assertEqual(ceny['S'], 3900 + 2500)
        self.assertEqual(ceny['M'], 5655 + 2500)
        self.assertEqual(ceny['L'], 8190 + 2500)

    def test_przyklad_kontrolny_ogrodowa_noc(self):
        self.assertEqual(price_item(OGRODOWA_NOC)['unit'], 26910)
        self.assertEqual(len(config_warnings(OGRODOWA_NOC)), 1)

    def test_ogrodowa_noc_z_papieru(self):
        papier = {**OGRODOWA_NOC, 'material': 'papier'}
        self.assertEqual(price_item(papier)['unit'], 24810)
        self.assertEqual(len(config_warnings(papier)), 2)


class KoszykTests(SimpleTestCase):
    def test_tabela_kontrolna_z_przewodnika(self):
        oczekiwane = {
            1: (8155, 0, 8155, 6630, 1525),
            5: (40775, 2039, 38736, 31493, 7243),
            10: (81550, 8155, 73395, 59671, 13724),
            25: (203875, 30581, 173294, 140889, 32405),
        }
        for qty, (gross, discount, total, net, vat) in oczekiwane.items():
            with self.subTest(qty=qty):
                q = koszyk(qty)
                self.assertEqual(
                    (q['gross'], q['discount'], q['total'], q['net'], q['vat']),
                    (gross, discount, total, net, vat),
                )

    def test_progi_rabatowe_na_granicach(self):
        progi = {4: 0.0, 5: 0.05, 9: 0.05, 10: 0.10, 24: 0.10, 25: 0.15}
        for qty, stawka in progi.items():
            with self.subTest(qty=qty):
                self.assertEqual(koszyk(qty)['discountRate'], stawka)

    def test_rabat_od_sumy_sztuk_z_kilku_pozycji(self):
        q = price_cart([
            {'config': BASE, 'qty': 3},
            {'config': OGRODOWA_NOC, 'qty': 2},
        ])
        self.assertEqual(q['qty'], 5)
        self.assertEqual(q['discountRate'], 0.05)
        self.assertEqual(q['gross'], 3 * 8155 + 2 * 26910)

    def test_netto_plus_vat_rowna_sie_brutto(self):
        koszyki = [
            [{'config': BASE, 'qty': 1}],
            [{'config': BASE, 'qty': 7}, {'config': OGRODOWA_NOC, 'qty': 3}],
            [{'config': OGRODOWA_NOC, 'qty': 31}],
            [{'config': {**BASE, 'size': 'S'}, 'qty': 13}],
        ]
        for pozycje in koszyki:
            with self.subTest(pozycje=pozycje):
                q = price_cart(pozycje)
                self.assertEqual(q['net'] + q['vat'], q['total'])
                self.assertEqual(q['gross'] - q['discount'], q['total'])

    def test_pusty_koszyk(self):
        q = price_cart([])
        self.assertEqual((q['total'], q['net'], q['vat']), (0, 0, 0))


class WalidacjaTests(SimpleTestCase):
    def test_unknown_material_is_an_error(self):
        config, errors = normalize_config({**BASE, 'material': 'zloto'})
        self.assertEqual(len(errors), 1)
        self.assertEqual(config['material'], 'papier')     # wartość zastępcza, ale błąd zgłoszony

    def test_brakujace_pola_dostaja_wartosci_domyslne(self):
        config, errors = normalize_config({'material': 'rpet'})
        self.assertEqual(errors, [])
        self.assertEqual(config, {**DEFAULT_CONFIG, 'material': 'rpet'})

    def test_wejscie_ktore_nie_jest_slownikiem(self):
        for raw in (None, [], 'walec', 42):
            with self.subTest(raw=raw):
                config, errors = normalize_config(raw)
                self.assertEqual(errors, [])
                self.assertEqual(config, DEFAULT_CONFIG)

    def test_nieznany_dodatek(self):
        config, errors = normalize_config({'extras': ['ip44', 'brokat']})
        self.assertEqual(len(errors), 1)
        self.assertEqual(config['extras'], ['ip44'])

    def test_duplikaty_dodatkow_usuniete_i_posortowane(self):
        config, errors = normalize_config({'extras': ['zawieszka', 'ip44', 'zawieszka']})
        self.assertEqual(errors, [])
        self.assertEqual(config['extras'], ['ip44', 'zawieszka'])

    def test_extras_inne_niz_lista(self):
        config, errors = normalize_config({'extras': 'ip44'})
        self.assertEqual(len(errors), 1)
        self.assertEqual(config['extras'], [])

    def test_personalizacja_bez_tekstu(self):
        _, errors = normalize_config({'extras': ['personalizacja'], 'text': '   '})
        self.assertEqual(len(errors), 1)

    def test_personalizacja_z_maksymalna_dlugoscia(self):
        tekst = 'x' * MAX_TEXT_LENGTH
        config, errors = normalize_config({'extras': ['personalizacja'], 'text': tekst})
        self.assertEqual(errors, [])
        self.assertEqual(config['text'], tekst)

    def test_personalizacja_za_dluga(self):
        _, errors = normalize_config(
            {'extras': ['personalizacja'], 'text': 'x' * (MAX_TEXT_LENGTH + 1)}
        )
        self.assertEqual(len(errors), 1)

    def test_tekst_bez_personalizacji_jest_pomijany(self):
        config, errors = normalize_config({'text': 'Hello'})
        self.assertEqual(errors, [])
        self.assertEqual(config['text'], '')

    def test_kazdy_preset_przechodzi_walidacje(self):
        for preset in PRESETS:
            with self.subTest(preset=preset['id']):
                _, errors = normalize_config(preset['config'])
                self.assertEqual(errors, [])

    def test_co_najmniej_piec_presetow_z_unikalnym_id(self):
        identyfikatory = [p['id'] for p in PRESETS]
        self.assertGreaterEqual(len(identyfikatory), 5)
        self.assertEqual(len(identyfikatory), len(set(identyfikatory)))


class OstrzezeniaTests(SimpleTestCase):
    def test_papier_z_ip44(self):
        self.assertEqual(len(config_warnings({**BASE, 'extras': ['ip44']})), 1)

    def test_rpet_z_ip44_bez_ostrzezenia(self):
        self.assertEqual(config_warnings({**BASE, 'material': 'rpet', 'extras': ['ip44']}), [])

    def test_solarna_w_rozmiarze_l(self):
        config = {**BASE, 'material': 'rpet', 'light': 'solar', 'size': 'L'}
        self.assertEqual(len(config_warnings(config)), 1)

    def test_solarna_w_rozmiarze_m_na_rpet_bez_ostrzezen(self):
        config = {**BASE, 'material': 'rpet', 'light': 'solar'}
        self.assertEqual(config_warnings(config), [])

    def test_konfiguracja_domyslna_bez_ostrzezen(self):
        self.assertEqual(config_warnings(BASE), [])
