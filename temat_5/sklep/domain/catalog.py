"""Katalog konfiguratora lampionów.

Czysty Python, bez importów z Django: z tych danych korzystają wycena,
API, frontend (przez /api/catalog), panel i testy.

Wszystkie ceny są w groszach (int, brutto). Ceny powłoki, kształtu i wzoru
mnoży się przez współczynnik rozmiaru, a światło i dodatki mają cenę stałą.
"""

VAT_RATE = 0.23
MAX_TEXT_LENGTH = 24

SIZES = {
    'S': {'label': 'S – 20 cm', 'factor': 1.0, 'height_cm': 20},
    'M': {'label': 'M – 30 cm', 'factor': 1.45, 'height_cm': 30},
    'L': {'label': 'L – 45 cm', 'factor': 2.1, 'height_cm': 45},
}

SHAPES = {
    'walec':    {'label': 'Walec', 'price': 0},
    'kula':     {'label': 'Kula', 'price': 1200},
    'latarnia': {'label': 'Latarnia', 'price': 2000},
    'stozek':   {'label': 'Stożek', 'price': 1500},
}

MATERIALS = {
    'papier': {'label': 'Papier ryżowy', 'price': 3900, 'outdoor': False},
    'len':    {'label': 'Len naturalny', 'price': 5900, 'outdoor': False},
    'bambus': {'label': 'Bambus + washi', 'price': 6900, 'outdoor': False},
    'rpet':   {'label': 'rPET z butelek', 'price': 4900, 'outdoor': True},
}

# Kolor nie zmienia ceny; hex służy do podglądu w przeglądarce.
COLORS = {
    'kremowy':  {'label': 'Kremowy', 'hex': '#F3E9D2'},
    'czerwony': {'label': 'Czerwony', 'hex': '#C0392B'},
    'miodowy':  {'label': 'Miodowy', 'hex': '#E0A526'},
    'sakura':   {'label': 'Różowy sakura', 'hex': '#F4B6C2'},
    'zielony':  {'label': 'Butelkowa zieleń', 'hex': '#2E7D4F'},
    'granat':   {'label': 'Granatowy', 'hex': '#1F3A5F'},
    'grafit':   {'label': 'Grafitowy', 'hex': '#3A3A3A'},
}

PATTERNS = {
    'brak':     {'label': 'Bez wzoru', 'price': 0},
    'gwiazdy':  {'label': 'Gwiazdy', 'price': 1200},
    'fale':     {'label': 'Fale', 'price': 900},
    'kwiaty':   {'label': 'Kwiaty wiśni', 'price': 1500},
    'geometria': {'label': 'Geometria', 'price': 1100},
}

LIGHTS = {
    'led_ciepla':    {'label': 'LED ciepła 2700 K', 'price': 2500, 'solar': False},
    'led_neutralna': {'label': 'LED neutralna 4000 K', 'price': 2500, 'solar': False},
    'swieca':        {'label': 'Świeca LED na baterie', 'price': 1500, 'solar': False},
    'rgb':           {'label': 'LED RGB z pilotem', 'price': 4900, 'solar': False},
    'solar':         {'label': 'LED solarna', 'price': 7900, 'solar': True},
}

EXTRAS = {
    'ip44':           {'label': 'Uszczelnienie IP44', 'price': 2000},
    'personalizacja': {'label': 'Napis personalizowany', 'price': 1900},
    'zawieszka':      {'label': 'Zawieszka z łańcuszkiem', 'price': 900},
    'timer':          {'label': 'Wyłącznik czasowy', 'price': 1500},
}

# Od największego progu – pierwszy pasujący wygrywa
QUANTITY_DISCOUNTS = [
    {'minQty': 25, 'rate': 0.15},
    {'minQty': 10, 'rate': 0.10},
    {'minQty': 5, 'rate': 0.05},
]

DEFAULT_CONFIG = {
    'shape': 'walec', 'size': 'M', 'material': 'papier', 'color': 'kremowy',
    'pattern': 'brak', 'light': 'led_ciepla', 'extras': [], 'text': '',
}

# Pola, których wartość wybiera się z jednego słownika katalogu.
CHOICE_FIELDS = {
    'shape': SHAPES,
    'size': SIZES,
    'material': MATERIALS,
    'color': COLORS,
    'pattern': PATTERNS,
    'light': LIGHTS,
}

PRESETS = [
    {
        'id': 'klasyk',
        'name': 'Klasyczny walec',
        'config': dict(DEFAULT_CONFIG),
    },
    {
        'id': 'ogrodowa_noc',
        'name': 'Ogrodowa noc',
        'config': {**DEFAULT_CONFIG, 'shape': 'latarnia', 'size': 'L', 'material': 'rpet',
                   'color': 'granat', 'pattern': 'gwiazdy', 'light': 'solar',
                   'extras': ['ip44']},
    },
    {
        'id': 'hanami',
        'name': 'Hanami',
        'config': {**DEFAULT_CONFIG, 'shape': 'kula', 'size': 'M', 'material': 'bambus',
                   'color': 'sakura', 'pattern': 'kwiaty', 'light': 'led_ciepla'},
    },
    {
        'id': 'festiwal',
        'name': 'Festiwal świateł',
        'config': {**DEFAULT_CONFIG, 'shape': 'kula', 'size': 'S', 'material': 'papier',
                   'color': 'czerwony', 'pattern': 'brak', 'light': 'rgb',
                   'extras': ['zawieszka']},
    },
    {
        'id': 'z_dedykacja',
        'name': 'Z dedykacją',
        'config': {**DEFAULT_CONFIG, 'shape': 'stozek', 'size': 'M', 'material': 'len',
                   'color': 'miodowy', 'pattern': 'fale', 'light': 'swieca',
                   'extras': ['personalizacja'], 'text': 'Dla Ciebie'},
    },
]
