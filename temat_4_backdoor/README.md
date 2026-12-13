# Bezpieczny Portal – Django z rolami i ochroną danych

Aplikacja demonstracyjna (gotowa do rozbudowy), która pokazuje, jak w Django
zrobić:

- **rejestrację i logowanie** użytkowników,
- **hierarchiczne role** (Klient → Pracownik → Kierownik → Administrator),
- **ochronę przed podmianą ID w adresie** (atak IDOR) dla postów, wiadomości
  i każdego innego obiektu,
- **minimalizację danych** – użytkownik bez uprawnień dostaje tylko komunikat
  *„Ta treść nie jest przeznaczona dla Ciebie.”*, bez żadnych szczegółów,
- **log audytu** – każda próba nieuprawnionego dostępu jest zapisywana.

Szczegółowy opis mechanizmów bezpieczeństwa: [`docs/BEZPIECZENSTWO.md`](docs/BEZPIECZENSTWO.md).

---

## 1. Szybki start

```bash
cd bezpieczny_portal
source ../bin/activate            # lub własny virtualenv
pip install -r requirements.txt

python manage.py migrate          # tworzy bazę danych
python manage.py dane_demo        # konta testowe + przykładowe treści (tylko DEBUG)
python manage.py runserver
```

Otwórz <http://127.0.0.1:8000/>.

### Konta demonstracyjne

Hasło dla wszystkich: `Demo!Haslo2026`

| Login       | Rola          | Co zobaczy                                                     |
|-------------|---------------|----------------------------------------------------------------|
| `klient`    | Klient        | posty „od roli Klient”, własne wiadomości                      |
| `pracownik` | Pracownik     | + posty pracowników, może dodawać posty                        |
| `kierownik` | Kierownik     | + posty kierowników, panel kierownika                          |
| `admin`     | Administrator | wszystkie posty, edycja każdego posta, zarządzanie rolami      |

**Sprawdź ochronę samodzielnie:** zaloguj się jako `admin`, otwórz post
„Ogłoszenie dla roli: Kierownik” i skopiuj adres. Wyloguj się, zaloguj jako
`klient` i wklej ten adres – zobaczysz wyłącznie komunikat o braku dostępu,
a w konsoli serwera pojawi się wpis `ODMOWA DOSTĘPU`.

Konto administratora możesz też utworzyć ręcznie:
`python manage.py createsuperuser` (dostaje automatycznie rolę Administrator).

### Testy

```bash
python manage.py test
```

44 testy sprawdzają m.in. podmianę ID (odczyt, edycja, usuwanie, API),
dopisywanie pól do formularzy (`rola`, `autor`, `nadawca`), dostęp według ról
i to, że odpowiedź odmowy nie zawiera chronionych danych.

---

## 2. Role i uprawnienia

Role są liczbami – wyższa liczba oznacza więcej uprawnień
(`konta/models.py`, klasa `Rola`):

| Rola          | Wartość | Uprawnienia                                                          |
|---------------|---------|----------------------------------------------------------------------|
| Klient        | 10      | czyta posty „od Klienta”, wysyła/odbiera wiadomości                  |
| Pracownik     | 20      | + czyta posty „od Pracownika”, tworzy posty, edytuje **własne**       |
| Kierownik     | 30      | + czyta posty „od Kierownika”, panel kierownika (statystyki)          |
| Administrator | 40      | + czyta i edytuje **wszystkie** posty, zmienia role użytkowników      |

Zasady dodatkowe:

- Nowo zarejestrowany użytkownik **zawsze** dostaje rolę Klient.
  Wyższą rolę nadaje tylko administrator (*Użytkownicy → zmień*).
- Administrator nie może zmienić roli **samemu sobie** (ochrona przed
  przypadkowym zablokowaniem systemu).
- **Wiadomości prywatne czytają tylko nadawca i odbiorca** – nawet
  administrator ich nie widzi (ani w aplikacji, ani w panelu admina Django).
- Konto zablokowane (`is_active = False`) traci wszystkie uprawnienia.
- Przy tworzeniu posta można ustawić widoczność najwyżej do własnej roli.

---

## 3. Struktura projektu

```
bezpieczny_portal/
├── config/
│   ├── settings.py        # ustawienia + nagłówki bezpieczeństwa, HTTPS, log audytu
│   └── urls.py            # routing + handler403 (wspólna strona „brak dostępu”)
├── konta/                 # UŻYTKOWNICY I UPRAWNIENIA
│   ├── models.py          # Rola, Uzytkownik (UUID, rola, ma_role())
│   ├── uprawnienia.py     # ★ warstwa uprawnień: mixiny, dekorator, odmowa, log
│   ├── middleware.py      # zakaz cache'owania stron zalogowanych
│   ├── forms.py           # rejestracja (bez pola rola!), zmiana roli
│   ├── views.py           # rejestracja, logowanie, profil, użytkownicy, strona 403
│   └── tests/
├── tresci/                # CHRONIONE TREŚCI
│   ├── models.py          # ★ Post, Wiadomosc + QuerySety z regułami dostępu
│   ├── views.py           # widoki HTML korzystające z warstwy uprawnień
│   ├── api.py             # API JSON z jawną listą zwracanych pól
│   ├── forms.py           # formularze (autor/nadawca ustawiane przez serwer)
│   ├── management/commands/dane_demo.py
│   └── tests/
├── templates/             # szablony HTML (403.html – strona odmowy)
├── docs/BEZPIECZENSTWO.md # opis mechanizmów bezpieczeństwa
└── requirements.txt
```

Pliki oznaczone ★ to miejsca, w których zapisane są **wszystkie** reguły
dostępu. Pozostały kod tylko z nich korzysta.

---

## 4. Adresy URL

| Adres                                 | Kto ma dostęp                         |
|---------------------------------------|---------------------------------------|
| `/konta/rejestracja/`                 | niezalogowani                         |
| `/konta/logowanie/`                   | wszyscy                               |
| `/konta/wylogowanie/` (POST)          | zalogowani                            |
| `/konta/profil/`                      | zalogowani (zawsze własny profil)     |
| `/konta/uzytkownicy/`                 | Administrator                         |
| `/konta/uzytkownicy/<uuid>/rola/`     | Administrator (oprócz własnego konta) |
| `/posty/`                             | zalogowani (lista wg roli)            |
| `/posty/nowy/`                        | Pracownik+                            |
| `/posty/<uuid>/`                      | rola ≥ widoczność posta               |
| `/posty/<uuid>/edycja/`, `/usun/`     | autor posta lub Administrator         |
| `/wiadomosci/`, `/wiadomosci/wyslane/`| zalogowani (tylko własne)             |
| `/wiadomosci/nowa/`                   | zalogowani                            |
| `/wiadomosci/<uuid>/`                 | nadawca lub odbiorca                  |
| `/panel-kierownika/`                  | Kierownik+                            |
| `/api/posty/`, `/api/posty/<uuid>/`   | zalogowani (JSON, wg roli)            |
| `/zaplecze-admin/`                    | konta `is_staff` (panel Django)       |

---

## 5. Jak dodać nowy chroniony model (np. „Dokument”)

Trzymaj się tego samego wzorca – wtedy ochrona przed podmianą ID działa
automatycznie:

**1. Model z UUID i QuerySetem z regułą dostępu** (`models.py`):

```python
class DokumentQuerySet(models.QuerySet):
    def dostepne_dla(self, user):
        if not (user.is_authenticated and user.is_active):
            return self.none()                       # bezpieczne domyślnie
        return self.filter(minimalna_rola__lte=user.rola)

class Dokument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nazwa = models.CharField(max_length=200)
    minimalna_rola = models.PositiveSmallIntegerField(choices=Rola.choices)
    objects = DokumentQuerySet.as_manager()
```

**2. Widok z mixinem i zawężonym querysetem** (`views.py`):

```python
class SzczegolyDokumentuView(ObiektDlaUzytkownikaMixin, DetailView):
    template_name = "tresci/dokument.html"

    def get_queryset(self):
        return Dokument.objects.dostepne_dla(self.request.user)
```

Jeśli zapomnisz o `get_queryset()`, mixin rzuci błąd `ImproperlyConfigured`
– aplikacja nie otworzy przypadkiem wszystkich danych.

**3. Adres z `<uuid:pk>`** (`urls.py`):

```python
path("dokumenty/<uuid:pk>/", views.SzczegolyDokumentuView.as_view(), name="dokument"),
```

**4. Formularz z jawną listą pól** – nigdy `fields = "__all__"`.
Pola typu właściciel/autor ustawiaj w `form_valid()`.

**5. Test IDOR** – skopiuj wzorzec z `tresci/tests/test_dostep.py`
(`assertOdmowaBezDanych`).

---

## 6. Uruchomienie produkcyjne

Ustaw zmienne środowiskowe:

| Zmienna                     | Przykład                    | Opis                                         |
|-----------------------------|-----------------------------|----------------------------------------------|
| `DJANGO_DEBUG`              | `0`                         | **wymagane** na produkcji                    |
| `DJANGO_SECRET_KEY`         | (losowy, ≥50 znaków)        | **wymagane** – bez niego aplikacja nie wstanie |
| `DJANGO_ALLOWED_HOSTS`      | `portal.firma.pl`           | domeny aplikacji, po przecinku               |
| `DJANGO_ADMIN_URL`          | `tajny-panel-x7/`           | niestandardowy adres panelu admina           |
| `DJANGO_BEHIND_PROXY`       | `1`                         | gdy HTTPS kończy się na nginx/proxy          |
| `DJANGO_SECURE_SSL_REDIRECT`| `1`                         | przekierowanie HTTP → HTTPS (domyślnie 1)    |
| `DJANGO_BACKDOOR_TOKEN`     | (losowy, ≥32 znaki)         | nagłówek `X-Backdoor-Token` serwisu; lokalnie bez zmiennej – losowany przy starcie |
| `DJANGO_SESJA_BEZCZYNNOSC`  | `1800`                      | wylogowanie po tylu sekundach bezczynności   |
| `DJANGO_SESJA_IP`           | `1`                         | sesja przypięta do adresu IP (0 – tylko do przeglądarki) |

Klucz wygenerujesz poleceniem:

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

Przy `DJANGO_DEBUG=0` automatycznie włączają się: przekierowanie na HTTPS,
ciasteczka tylko przez HTTPS, HSTS. Sprawdź konfigurację:

```bash
python manage.py check --deploy
```

Zalecane dodatki na produkcję (poza zakresem tego projektu):
ograniczenie liczby prób logowania (np. `django-axes`), baza PostgreSQL,
serwer `gunicorn` za `nginx`, kopie zapasowe, monitorowanie pliku
`bezpieczenstwo.log`.
