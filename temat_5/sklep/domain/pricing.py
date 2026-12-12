"""Walidacja konfiguracji i wycena lampionów.

Bez importów z Django. Kwoty liczymy w groszach jako int: mnożymy przez
współczynnik, zaokrąglamy „szkolnie” i od razu wracamy do liczby całkowitej.
"""

import math

from .catalog import (
    CHOICE_FIELDS, DEFAULT_CONFIG, EXTRAS, LIGHTS, MATERIALS, MAX_TEXT_LENGTH,
    PATTERNS, QUANTITY_DISCOUNTS, SHAPES, SIZES, VAT_RATE,
)


def round_half_up(x: float) -> int:
    """Zaokrąglenie „szkolne”. Wbudowane round() zaokrągla do parzystej: round(2.5) == 2!"""
    return math.floor(x + 0.5)


def normalize_config(raw) -> tuple[dict, list[str]]:
    """Zwraca (poprawna_konfiguracja, lista_błędów). Nie rzuca wyjątków.

    Przy błędnej wartości podstawia wartość domyślną, żeby dało się dalej
    liczyć cenę, ale zawsze dopisuje komunikat – serwer odrzuci takie zamówienie.
    """
    if not isinstance(raw, dict):
        raw = {}
    config = {}
    errors = []

    for pole, slownik in CHOICE_FIELDS.items():
        wartosc = raw.get(pole)
        if wartosc is None:
            config[pole] = DEFAULT_CONFIG[pole]
        elif isinstance(wartosc, str) and wartosc in slownik:
            config[pole] = wartosc
        else:
            errors.append(f'{pole}: nieznana wartość {wartosc!r}')
            config[pole] = DEFAULT_CONFIG[pole]

    dodatki = raw.get('extras')
    if dodatki is None:
        dodatki = []
    if not isinstance(dodatki, list):
        errors.append('extras: oczekiwano listy')
        dodatki = []
    znane = set()
    for dodatek in dodatki:
        if isinstance(dodatek, str) and dodatek in EXTRAS:
            znane.add(dodatek)
        else:
            errors.append(f'extras: nieznany dodatek {dodatek!r}')
    config['extras'] = sorted(znane)

    tekst = raw.get('text')
    if tekst is None:
        tekst = ''
    if not isinstance(tekst, str):
        errors.append('text: oczekiwano tekstu')
        tekst = ''
    tekst = tekst.strip()
    if 'personalizacja' in config['extras']:
        if not tekst:
            errors.append('text: personalizacja wymaga napisu')
        elif len(tekst) > MAX_TEXT_LENGTH:
            errors.append(f'text: napis może mieć najwyżej {MAX_TEXT_LENGTH} znaków')
            tekst = tekst[:MAX_TEXT_LENGTH]
        config['text'] = tekst
    else:
        # Bez dodatku „personalizacja” napis nie jest drukowany.
        config['text'] = ''

    return config, errors


def config_warnings(config) -> list[str]:
    """Ostrzeżenia dla poprawnej konfiguracji: nie blokują zamówienia."""
    ostrzezenia = []
    material = MATERIALS[config['material']]
    solarna = LIGHTS[config['light']]['solar']
    if ('ip44' in config['extras'] or solarna) and not material['outdoor']:
        ostrzezenia.append(
            f'{material["label"]} nie nadaje się na zewnątrz – do IP44 lub światła '
            f'solarnego wybierz materiał zewnętrzny (rPET).'
        )
    if solarna and config['size'] == 'L':
        ostrzezenia.append(
            'Panel solarny może nie doładować lampionu w rozmiarze L – '
            'świeci krócej, zwłaszcza zimą.'
        )
    return ostrzezenia


def price_item(config) -> dict:
    """{'unit': int, 'lines': [{'label': str, 'amount': int}, ...]}

    Oczekuje konfiguracji po normalize_config. Linie o kwocie 0 pomijamy.
    """
    rozmiar = SIZES[config['size']]
    czynnik = rozmiar['factor']
    material = MATERIALS[config['material']]
    ksztalt = SHAPES[config['shape']]
    wzor = PATTERNS[config['pattern']]
    swiatlo = LIGHTS[config['light']]

    linie = [
        {'label': f'Powłoka: {material["label"]}, {config["size"]}',
         'amount': round_half_up(material['price'] * czynnik)},
        {'label': f'Kształt: {ksztalt["label"]}',
         'amount': round_half_up(ksztalt['price'] * czynnik)},
        {'label': f'Wzór: {wzor["label"]}',
         'amount': round_half_up(wzor['price'] * czynnik)},
        {'label': f'Światło: {swiatlo["label"]}', 'amount': swiatlo['price']},
    ]
    for kod in config['extras']:
        linie.append({'label': f'Dodatek: {EXTRAS[kod]["label"]}',
                      'amount': EXTRAS[kod]['price']})

    linie = [linia for linia in linie if linia['amount'] != 0]
    suma = 0
    for linia in linie:
        suma += linia['amount']
    return {'unit': suma, 'lines': linie}


def discount_rate(total_qty: int) -> float:
    for prog in QUANTITY_DISCOUNTS:
        if total_qty >= prog['minQty']:
            return prog['rate']
    return 0.0


def price_cart(items: list[dict]) -> dict:
    """items: [{'config': dict, 'qty': int}] → gross, discountRate, discount, total, net, vat

    Rabat liczony od ŁĄCZNEJ liczby sztuk w koszyku. Netto wyliczamy z kwoty
    do zapłaty, a VAT jako różnicę, więc netto + VAT zawsze równa się brutto.
    """
    brutto = 0
    sztuk = 0
    pozycje = []
    for pozycja in items:
        cena = price_item(pozycja['config'])
        wartosc = cena['unit'] * pozycja['qty']
        pozycje.append({'unit': cena['unit'], 'qty': pozycja['qty'], 'value': wartosc})
        brutto += wartosc
        sztuk += pozycja['qty']

    stawka = discount_rate(sztuk)
    rabat = round_half_up(brutto * stawka)
    do_zaplaty = brutto - rabat
    netto = round_half_up(do_zaplaty / (1 + VAT_RATE))
    return {
        'items': pozycje,
        'qty': sztuk,
        'gross': brutto,
        'discountRate': stawka,
        'discount': rabat,
        'total': do_zaplaty,
        'net': netto,
        'vat': do_zaplaty - netto,
    }
