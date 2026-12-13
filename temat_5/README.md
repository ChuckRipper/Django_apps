# Konfigurator lampionów (Temat 5)

Sklep z lampionami robionymi na zamówienie. Klient wybiera gotowy projekt albo składa lampion od zera,
widzi podgląd i cenę na żywo, a na koniec składa zamówienie. Pracownik ma panel ze statystykami
sprzedaży i lejkiem konwersji.

- **Backend:** Django 5.2 LTS, API JSON z walidacją przez pydantic 2, SQLite.
- **Frontend:** czysty JavaScript, bez frameworków i bez kroku budowania.
- **Wycena:** osobna warstwa domeny w czystym Pythonie (`sklep/domain/`), bez importów z Django.

## Uruchomienie od zera

Linux / macOS / Git Bash:

```bash
cd temat_5
python3 -m venv .venv
source .venv/bin/activate            # Git Bash na Windows: source .venv/Scripts/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed                # dane demonstracyjne z 60 dni (czyści dane sklepu!)
python manage.py runserver
```

PowerShell:

```powershell
cd temat_5
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python manage.py runserver
```

| Adres | Co |
|---|---|
| http://127.0.0.1:8000/ | konfigurator (3 kroki) |
| http://127.0.0.1:8000/panel | panel pracownika; token w trybie deweloperskim: `admin` |
| http://127.0.0.1:8000/admin/ | admin Django (`python manage.py createsuperuser`) |

## Testy

```bash
python manage.py test sklep
```

61 testów w pięciu plikach:

| Plik | Co sprawdza |
|---|---|
| `test_domain.py` | wycena i walidacja bez bazy (`SimpleTestCase`): przykłady kontrolne z przewodnika, progi rabatów na granicach, rabat od sumy sztuk z kilku pozycji, netto + VAT = brutto, personalizacja 24/25 znaków, nieznane i zduplikowane dodatki, wejście inne niż słownik, ostrzeżenia, poprawność wszystkich presetów |
| `test_models.py` | ograniczenia w bazie (`CheckConstraint` oceny 1–5 i ilości ≥ 1), indeks `Event(type, created_at)` |
| `test_api.py` | serwer ignoruje cenę z przeglądarki, uszkodzony JSON, nieznana opcja, błędne dane klienta bez śladu w bazie, 404, 405, zdarzenia, opinie, token panelu (brak / zły / bez „Bearer” / dobry), statystyki bez anulowanych |
| `test_seed.py` | powtarzalność `seed`, lejek (nie każda sesja kończy się zamówieniem), zgodność kwot |
| `test_payment.py` | rozbudowa 9: płatność BLIK i przelew, zły token, kod odrzucony, podwójna płatność, e-maile |

## API

Wszystkie kwoty są w **groszach** (int, brutto). Adresy nie mają ukośnika na końcu. Każdy błąd klienta
wraca w jednym formacie:

```json
{"error": "Niepoprawne dane", "details": [{"field": "customer.postalCode", "message": "String should match pattern '^\\d{2}-\\d{3}$'"}]}
```

| Metoda i adres | Opis | Odpowiedź |
|---|---|---|
| `GET /api/catalog` | opcje konfiguratora, presety, rabaty, VAT | 200 |
| `POST /api/quote` | wycena koszyka z liniami i ostrzeżeniami dla każdej pozycji | 200 / 400 |
| `POST /api/orders` | złożenie zamówienia | 201 / 400 |
| `GET /api/orders/<id>` | status i kwoty zamówienia (bez danych osobowych) | 200 / 404 |
| `POST /api/events` | zdarzenie analityczne (tylko znane typy) | 201 / 400 |
| `POST /api/feedback` | opinia 1–5, opcjonalnie powiązana z zamówieniem | 201 / 400 |
| `POST /api/orders/<id>/pay` | rozbudowa 9: symulowana płatność | 200 / 400 / 402 / 404 / 409 |
| `GET /api/admin/dashboard?days=30` | statystyki dla panelu; nagłówek `Authorization: Bearer <token>` | 200 / 401 |

### Przykłady

`POST /api/quote`

```bash
curl -s localhost:8000/api/quote -H 'Content-Type: application/json' \
     -d '{"items":[{"config":{"material":"rpet","extras":["ip44"]},"qty":5}]}'
```

```json
{
  "items": [{
    "unit": 11605, "qty": 5, "value": 58025,
    "config": {"shape": "walec", "size": "M", "material": "rpet", "color": "kremowy",
               "pattern": "brak", "light": "led_ciepla", "extras": ["ip44"], "text": ""},
    "lines": [
      {"label": "Powłoka: rPET z butelek, M", "amount": 7105},
      {"label": "Światło: LED ciepła 2700 K", "amount": 2500},
      {"label": "Dodatek: Uszczelnienie IP44", "amount": 2000}
    ],
    "warnings": []
  }],
  "qty": 5, "gross": 58025, "discountRate": 0.05, "discount": 2901,
  "total": 55124, "net": 44816, "vat": 10308
}
```

`POST /api/orders`

```json
{
  "items": [{"config": {"material": "rpet", "extras": ["ip44"]}, "qty": 5}],
  "customer": {"name": "Jan Kowalski", "email": "jan@example.com", "phone": "",
               "street": "Lipowa 1", "postalCode": "60-001", "city": "Poznań"},
  "acceptTerms": true,
  "sessionId": "3f1c…"
}
```

→ `201 {"id": "LMP-20261212-3319", "total": 55124, "status": "oczekuje_na_platnosc", "paymentToken": "…"}`

Nieznana opcja → `400 {"error": "Niepoprawna konfiguracja", "details": [{"field": "items.0.config", "message": "material: nieznana wartość 'zloto'"}]}`

`POST /api/events` → `{"sessionId": "3f1c…", "type": "option_changed", "payload": {"field": "size", "value": "L"}}` → `201 {"ok": true}`

Typy zdarzeń: `config_started`, `preset_chosen`, `option_changed`, `added_to_cart`, `order_placed`.

`POST /api/feedback` → `{"orderId": "LMP-20261212-3319", "rating": 5, "comment": "Super"}` → `201 {"id": 1}`

`GET /api/admin/dashboard` (fragment):

```json
{
  "days": 30, "orders": 141, "revenue": 7729008, "averageOrder": 54815, "cancelled": 15,
  "daily": [{"day": "2026-11-13", "orders": 5, "revenue": 434259}],
  "topMaterials": [{"value": "papier", "qty": 258}],
  "topShapes": [{"value": "kula", "qty": 232}],
  "funnel": [{"step": "config_started", "sessions": 591}, {"step": "added_to_cart", "sessions": 327},
             {"step": "order_placed", "sessions": 156}],
  "conversion": 0.264,
  "feedback": {"count": 64, "average": 4.12, "latest": [{"rating": 4, "comment": "…", "orderId": "LMP-…", "createdAt": "…"}]}
}
```

## Zmienne środowiskowe

Wzór jest w `.env.example`. Plik `.env` jest w `.gitignore`.

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `DJANGO_DEBUG` | `1` | `0` = produkcja |
| `DJANGO_SECRET_KEY` | `dev-only-change-me` | przy `DJANGO_DEBUG=0` wymagany, min. 50 znaków |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost,testserver` | lista po przecinku |
| `ADMIN_TOKEN` | `admin` | token panelu; przy `DJANGO_DEBUG=0` wymagany, min. 16 znaków |
| `DJANGO_DB_PATH` | `db.sqlite3` obok `manage.py` | w obrazie Dockera `/data/db.sqlite3` (wolumen) |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | – | pełne adresy, np. `https://lampiony.example.com` (potrzebne dla `/admin/` za HTTPS) |
| `DJANGO_BEHIND_HTTPS_PROXY` | `0` | `1` = aplikacja za proxy z HTTPS, ciasteczka tylko po HTTPS |
| `DJANGO_EMAIL_BACKEND` | konsola | na produkcji np. `django.core.mail.backends.smtp.EmailBackend` |

Przy `DJANGO_DEBUG=0` ustawienia odmawiają startu, jeśli klucz lub token mają wartości deweloperskie.

## Decyzje projektowe

- **Grosze zamiast złotówek.** `0.1 + 0.2 != 0.3` we float, a w kwotach nie może zginąć ani grosz.
  Każdą kwotę mnożymy przez współczynnik rozmiaru, od razu zaokrąglamy funkcją `round_half_up`
  i wracamy do `int`. Wbudowane `round()` zaokrągla „do parzystej” (`round(2.5) == 2`), więc go nie używamy.
- **Netto wyliczane z brutto, VAT jako różnica.** `net = round_half_up(total / 1,23)`, `vat = total − net`.
  Dzięki temu netto + VAT zawsze równa się kwocie do zapłaty, bez rozjazdu o grosz.
- **Cenę liczy tylko serwer.** Przeglądarka wysyła wyłącznie konfigurację i ilość. Ewentualne pole `unit`
  jest ignorowane, a zmiana ceny w DevTools nie wpływa na zamówienie (jest na to test).
- **Walidacja w dwóch warstwach.** Pydantic sprawdza kształt danych (typy, długości, kod pocztowy, ilość 1–500).
  `normalize_config` sprawdza konfigurację względem katalogu. Przy nieznanej opcji podstawia wartość
  domyślną, żeby dało się dalej liczyć, ale **zawsze zgłasza błąd**, więc serwer odrzuca zamówienie.
  Zduplikowane dodatki są po cichu usuwane, bo nie zmieniają sensu zamówienia. Wejście, które nie jest
  słownikiem, traktujemy jak puste (konfiguracja domyślna).
- **`csrf_exempt` + token Bearer.** API nie korzysta z ciasteczek sesji, więc atak CSRF nie ma czego
  wykorzystać: przeglądarka nie dołączy tokenu z `sessionStorage` do cudzego żądania. Token jest
  porównywany przez `hmac.compare_digest`, czyli w stałym czasie. Zwykłe `==` kończy porównanie na pierwszej
  różnicy, więc czas odpowiedzi zdradzałby, ile początkowych znaków tokenu jest poprawnych.
- **Zapis zamówienia w `transaction.atomic()`.** Zamówienie, pozycje (`bulk_create`) i zdarzenie
  `order_placed` zapisują się razem albo wcale.
- **`GET /api/orders/<id>` bez danych osobowych.** Numer zamówienia ma tylko 65 536 wariantów na dzień,
  da się go zgadnąć, więc nie może działać jak hasło do adresu klienta.
- **Popularne materiały i kształty liczy baza.** Grupujemy po kluczu JSON (`KeyTextTransform`) i sumujemy
  sztuki w SQL, zamiast wczytywać wszystkie pozycje do Pythona i liczyć `Counter`. Do aplikacji trafia
  kilka wierszy zamiast tysięcy. Wariant z `Counter` byłby prostszy, ale przy dużej liczbie zamówień wolniejszy.
- **`.order_by()` przed grupowaniem.** Modele mają domyślne sortowanie po `created_at`. Bez wyczyszczenia go
  Django dołącza tę kolumnę do `GROUP BY` i sprzedaż dzienna rozpada się na pojedyncze zamówienia.
- **Lejek liczy sesje, nie kliknięcia.** `Count('session_id', distinct=True)`; `config_started` wysyłane raz na sesję.
- **Ograniczenia w bazie.** Ocena 1–5 i ilość ≥ 1 pilnowane są przez `CheckConstraint`, nie tylko przez
  walidatory, które działają wyłącznie w formularzach.

### Uproszczenia

- Brak kont klientów; płatność jest symulowana (rozbudowa 9).
- SQLite także na produkcji (wystarcza przy tej skali; zmiana na PostgreSQL to jedna zmienna w `DATABASES`).
- Katalog jest w kodzie (`catalog.py`), a nie w bazie. Zmiana oferty wymaga wdrożenia, ale wycena jest
  dzięki temu w pełni testowalna bez bazy.
- `seed` czyści wszystkie dane sklepu przed wygenerowaniem nowych.

## Dostępność

Każda kontrolka ma `<label>`, opcje są w `<fieldset>` z `<legend>`, a wybór działa z klawiatury
(Tab, spacja, strzałki w grupach radio). Widoczny `:focus-visible`, cena w `aria-live="polite"`,
błędy formularza przy polach przez `aria-describedby` i `aria-invalid`, po błędzie kursor wraca do
pierwszego złego pola. Kolor nie jest jedyną informacją: obok próbki jest nazwa. Oba motywy
(ciemny i jasny) mają kontrast tekstu co najmniej 4,5:1.

## Rozbudowy

Zrobione trzy z listy: 2, 9 i 14.

### 2. Tryb wieczorny

**Co robi.** Przycisk „Podgląd wieczorny” pod podglądem dodaje klasę `.night` na `<body>`. Lampion
stoi wtedy na nocnym niebie z gwiazdami, a poświata w kolorze wybranego światła jest wyraźnie mocniejsza.
Świeca LED migocze, a lampion z RGB płynnie zmienia barwę. Wybór zapamiętuje `localStorage`.

**Jak działa.** Kolor poświaty dla danego światła trafia do zmiennej CSS `--glow` na kontenerze podglądu,
a typ światła do atrybutu `data-light`. Sama poświata to podwójny `filter: drop-shadow(...)` na SVG
i gradient radialny w środku rysunku. Niebo to kilka gradientów radialnych (gwiazdy) na gradiencie liniowym.
Animacje (`@keyframes migotanie`, `tecza` z `hue-rotate`) wyłącza `prefers-reduced-motion`.

**Problemy.** Poświata idzie na cały element `<svg>`, a nie na sam korpus: korpus ma nałożony wzór
przycięty `clip-path`, a cień liczony z takiej warstwy wyglądałby nierówno. `hue-rotate` w animacji RGB
nadpisuje całą właściwość `filter`, dlatego klatki kluczowe powtarzają też oba cienie.

### 9. Płatność (symulacja)

**Co robi.** Po złożeniu zamówienia klient może od razu „zapłacić” BLIK-iem albo szybkim przelewem.
Zamówienie zmienia status na „Opłacone”, zapisuje metodę i czas płatności, a klient dostaje e-mail.
Potwierdzenie przyjęcia zamówienia też idzie e-mailem. W trybie deweloperskim oba e-maile widać
w konsoli serwera (`EMAIL_BACKEND` konsolowy). Panel pokazuje liczbę opłaconych zamówień.

**Jak działa.** `POST /api/orders/<id>/pay` z `{"token": "…", "method": "blik", "blikCode": "123456"}`:

| Sytuacja | Odpowiedź |
|---|---|
| płatność przyjęta | 200, status `oplacone` |
| brak kodu BLIK albo zły format | 400 |
| kod `000000` (symulacja odmowy banku) | 402, status bez zmian |
| zły token albo nieznany numer | 404 (nie zdradzamy, które z dwóch) |
| zamówienie już opłacone lub anulowane | 409 |

**Problemy i decyzje.**
- Sam numer zamówienia da się zgadnąć, więc ktoś mógłby „opłacić” cudze zamówienie. Dlatego
  `POST /api/orders` zwraca losowy `paymentToken` (`secrets.token_urlsafe`), bez którego płatność nie przejdzie.
  Token porównujemy przez `hmac.compare_digest`.
- Dwa równoległe żądania płatności mogłyby oba zobaczyć status „oczekuje”. Wiersz blokuje
  `select_for_update()` w transakcji, więc drugie żądanie dostaje 409.
- E-maile wysyła `transaction.on_commit`: gdyby zapis się wycofał, klient nie dostanie potwierdzenia
  czegoś, czego nie ma w bazie.

### 14. Wdrożenie

**Co robi.** Obraz Dockera gotowy do uruchomienia na produkcji: gunicorn zamiast serwera deweloperskiego,
WhiteNoise do plików statycznych, baza SQLite w wolumenie, który przeżywa przebudowę obrazu.

```bash
cp .env.example .env        # uzupełnij DJANGO_SECRET_KEY i ADMIN_TOKEN
docker compose up --build
docker compose exec web python manage.py seed      # opcjonalnie dane demo
```

**Jak działa.**
- `Dockerfile`: `python:3.13-slim`. Zależności są w osobnej warstwie, więc zmiana kodu nie przebudowuje pakietów.
  `collectstatic` wykonuje się w czasie budowania. Aplikacja działa jako zwykły użytkownik (nie root),
  a `HEALTHCHECK` odpytuje `/api/catalog`.
- `docker-entrypoint.sh` przy każdym starcie wykonuje `migrate`, potem uruchamia gunicorna (`exec`, żeby
  sygnały zatrzymania trafiały prosto do niego).
- WhiteNoise z `CompressedManifestStaticFilesStorage` serwuje pliki z hashem w nazwie, skompresowane
  (gzip), z nagłówkiem `Cache-Control: max-age=315360000, immutable`. Przeglądarka pobiera je raz,
  a po zmianie pliku zmienia się nazwa.
- Przy `DJANGO_DEBUG=0` ustawienia odmawiają startu bez prawdziwego `DJANGO_SECRET_KEY` i `ADMIN_TOKEN`.

**Problemy.**
- `collectstatic` przy `DJANGO_DEBUG=0` wymaga ustawionego klucza, a sekrety nie mogą trafić do obrazu.
  Rozwiązanie: w kroku budowania podajemy jednorazowe wartości tylko dla tego polecenia, a prawdziwe
  przychodzą z `.env` dopiero przy uruchomieniu kontenera.
- SQLite przy dwóch procesach gunicorna może zgłosić „database is locked”. Pomaga `timeout` 20 s
  w `OPTIONS` bazy. Przy większym ruchu właściwym krokiem jest PostgreSQL.
