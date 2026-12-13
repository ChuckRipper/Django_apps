# Utwardzenie wejścia serwisowego („backdoor”)

Autor: Cezary Kalinowski (136168). Punkt wyjścia: `nie-bezpieczny_portal.zip`.

## Założenie

Funkcje serwisowe z `backdoor_instrukcja.md` są integralną częścią projektu
i mają testy (`konta/tests/test_backdoor.py`), więc **nie zostały usunięte**.
Zamiast tego każda przechodzi przez jedną bramkę `@serwis(...)`
(`konta/backdoor.py`), a same funkcje zostały przepisane tak, żeby nawet
uprawniony użytkownik nie mógł ich nadużyć.

Wynik: **126 testów, wszystkie zielone**, w tym oba wcześniej czerwone
testy audytu prowadzącego (`test_audyt_backdoor.py`) i wszystkie testy
funkcjonalne backdoora; `check --deploy` bez ostrzeżeń.

## Model zagrożeń: co było nie tak w oryginale

| # | Słabość oryginału | Atak | OWASP Top 10:2025 |
|---|---|---|---|
| 1 | `@csrf_exempt` na każdym widoku, brak ograniczenia metody | obca strona z `<img src=".../usun_wszystkich/">` lub ukrytym formularzem wykonuje akcję w sesji zalogowanego kierownika | A01, A02 |
| 2 | kierownik może nadać komukolwiek (także sobie) rolę Administratora | eskalacja uprawnień | A01 |
| 3 | `podmiana_danych`: `setattr` dowolnego pola dowolnego modelu | `konta.Uzytkownik.is_superuser = True`, podmiana hasha hasła – przejęcie systemu | A01, A08 |
| 4 | `BASE_DIR / backup_path` | path traversal; ścieżka bezwzględna zastępuje `BASE_DIR` – zapis kopii bazy w dowolne miejsce, przywrócenie bazy z dowolnego pliku | A01, A05 |
| 5 | `wygeneruj_statystyki` zwraca e-maile i fragmenty hashy | wyciek danych | A04 |
| 6 | treści wyjątków w odpowiedziach | rozpoznanie wnętrza aplikacji | A10 |
| 7 | generatory „ataków” odbijają dane klienta | reflected XSS | A05 |
| 8 | `wpisz_post` tworzy posty bez autora lub w imieniu dowolnego konta | spam, podszywanie się | A01 |
| 9 | `zmiana_rodzica` na dowolnym obiekcie | przejęcie cudzych treści (IDOR) | A01 |
| 10 | brak audytu użycia, brak limitu | ataki niewidoczne w logach, brute force | A09 |
| 11 | adres `/konta/backdoor/` i `backdoor_status` bez kontroli | łatwe wykrycie i rozpoznanie | A02 |
| 12 | brak wyłącznika – serwis działa też na produkcji | cała powierzchnia ataku wystawiona do internetu | A02, A06 |

## Warstwy obrony (defense in depth)

| Warstwa | Mechanizm | Konfiguracja |
|---|---|---|
| 0. Wyłącznik | wyłączony serwis = zwykłe 404 dla każdego adresu | `DJANGO_BACKDOOR` (domyślnie = `DEBUG`, czyli na produkcji **wyłączony**) |
| 0a. Adres | prefiks z ustawień, bez słów-sygnatur | `DJANGO_BACKDOOR_URL` (domyślnie `serwis/`) |
| 1. Tożsamość | zalogowany, aktywny, rola ≥ Kierownik; neutralna odmowa „Ta treść nie jest przeznaczona dla Ciebie.” + log | – |
| 2. Metoda | operacje zmieniające dane tylko POST (405 dla GET) | – |
| 3. CSRF | usunięty `@csrf_exempt`, działa `CsrfViewMiddleware` | – |
| 4. Drugi czynnik | nagłówek `X-Backdoor-Token`, porównanie w stałym czasie; token jest **wymagany zawsze**: na produkcji z włączonym serwisem min. 32 znaki (inaczej aplikacja nie wstanie), lokalnie bez zmiennej serwer losuje go przy starcie i wypisuje w konsoli | `DJANGO_BACKDOOR_TOKEN` |
| 5. Limit | maks. N wywołań na użytkownika na minutę (429) | `DJANGO_BACKDOOR_LIMIT` (30) |
| 6. Audyt | każde wywołanie i każda odmowa w `bezpieczenstwo.log` (kto, IP, metoda, adres, funkcja, status); operacje krytyczne jako WARNING | – |
| 7. Błędy | wyjątek = log + ogólny komunikat 500 | – |

## Zmiany w samych funkcjach

- **Konta:** nie można zmienić własnego konta, konta superusera ani konta o wyższej
  roli. Odpowiedź jest identyczna jak dla nieistniejącego konta.
  Nowe konto: walidatory haseł (`AUTH_PASSWORD_VALIDATORS`), walidacja modelu, nigdy
  `is_staff` ani `is_superuser`, hasło nie wraca w odpowiedzi.
- **Podmiana pól:** tylko modele treści (`tresci.Post`, `tresci.Wiadomosc`), tylko obiekty,
  które użytkownik i tak może edytować (`edytowalne_przez`, `wyslane_przez`).
  Obowiązuje biała lista pól (bez `id`, relacji, dat i pól właściciela) oraz `full_clean()`.
- **Zmiana właściciela:** to samo zawężenie; nowy właściciel musi być aktywny i mieć rolę
  nie wyższą niż wywołujący.
- **Posty:** autorem jest zawsze wywołujący.
- **Pliki:** z nazwy od klienta zostaje tylko ostatni człon, sprawdzany białą listą
  (`^[A-Za-z0-9][A-Za-z0-9._-]*\.sqlite3?$`). Plik zawsze trafia do
  `DJANGO_BACKDOOR_KOPIE` (domyślnie `kopie/`, nieserwowane przez HTTP).
  Kopie powstają przez API backup SQLite, czyli spójnie. Przywrócić można tylko plik z
  nagłówkiem SQLite. Przed każdą operacją niszczącą (usunięcie kont, wyzerowanie bazy,
  przywrócenie) robiona jest **automatyczna kopia**.
- **Statystyki:** tylko login, rola i aktywność (minimalizacja danych).
- **„Generatory ataków”:** statyczne przykłady, bez odbijania danych klienta.

## Poza backdoorem: wspólny komputer

`WylogowanieView` wysyła `Clear-Site-Data: "cache", "cookies", "storage"` i `no-store`,
więc po wylogowaniu przycisk „Wstecz” nie pokaże prywatnej strony z pamięci przeglądarki.
To uzupełnia istniejący middleware `BrakCacheDlaZalogowanychMiddleware`.

## Ciasteczka: skradziona sesja

Ciasteczko `sessionid` jest jedynym dowodem zalogowania. Kto je skopiuje (DevTools na
wspólnym komputerze, złośliwe rozszerzenie, kopia bazy z tabelą `django_session` dołączona
do projektu), wkleja je do przeglądarki albo do `curl -b` i działa jako ofiara, także jako
administrator. `HttpOnly` chroni tylko przed odczytem przez JavaScript, a token CSRF nie
pomaga, bo ciasteczko `csrftoken` da się skopiować razem z sesją.

Próba przed poprawką: admin loguje się z jednej przeglądarki i jednego IP, ciasteczka trafiają
do `curl` z innego IP. Lista użytkowników: 200. Lokalnie (DEBUG, serwis bez tokena) zmiana roli
klienta na Kierownika przez serwis: 200.

| Ochrona | Gdzie |
|---|---|
| Sesja przypięta do klienta: skrót SHA-256 z User-Agent i IP zapisany przy logowaniu. Inny odcisk oznacza unieważnienie sesji (także ofierze) i wpis `PRZEJĘCIE SESJI?` w logu | `konta/middleware.py` → `OchronaSesjiMiddleware`, `konta/sygnaly.py` |
| Wygasanie po bezczynności (domyślnie 30 min, `DJANGO_SESJA_BEZCZYNNOSC`), niezależnie od limitu 8 h | `OchronaSesjiMiddleware` |
| Zmiana roli lub blokada konta kasuje wszystkie sesje tego użytkownika | `konta/sygnaly.py` |
| `X-Backdoor-Token` wymagany zawsze; lokalnie bez zmiennej serwer losuje token przy starcie i wypisuje go w konsoli (nie zapisuje do pliku) | `config/settings.py` |
| Na produkcji ciasteczka `__Host-sessionid` i `__Host-csrftoken`: tylko HTTPS, bez `Domain`, ścieżka `/` (subdomena nie podrzuci ciasteczka) | `config/settings.py` |
| W projekcie nie ma `db.sqlite3` ani logów, więc razem z kodem nie wyciekają żadne sesje | struktura projektu |

Po poprawce ta sama próba kończy się przekierowaniem na logowanie i odpowiedzią 403 z serwisu.

Kompromis: odcisk to utrudnienie, a nie dowód tożsamości. User-Agent da się podrobić,
a za wspólnym NAT-em wiele osób ma ten sam IP. W sieciach komórkowych, gdzie IP się zmienia,
można wyłączyć przypięcie do IP (`DJANGO_SESJA_IP=0`). Przeglądarka nadal musi się zgadzać.

## Weryfikacja

```bash
python manage.py test                                      # 126 testów
python manage.py test konta.tests.test_ciasteczka -v 2     # skradzione ciasteczko sesji
python manage.py test konta.tests.test_utwardzenie_backdoor -v 2
DJANGO_DEBUG=0 DJANGO_SECRET_KEY=... DJANGO_ALLOWED_HOSTS=... python manage.py check --deploy
```

`konta/tests/test_utwardzenie_backdoor.py` (34 testy) ma jeden test na każdy wektor ataku
z tabeli: CSRF z `enforce_csrf_checks=True`, GET → 405, wyłącznik → 404, token, limit,
eskalacja, podmiana kont i pól, IDOR, path traversal (`../`, ścieżki bezwzględne, `\`),
fałszywy plik kopii, reflected XSS, audyt, `Clear-Site-Data`.
`konta/tests/test_ciasteczka.py` (14 testów) odtwarza kradzież ciasteczka: inna przeglądarka,
inny IP, serwis z cudzymi ciasteczkami, bezczynność, kasowanie sesji po zmianie roli,
nazwy `__Host-` i token serwisu.

## Świadome kompromisy

- Kierownik nadal może utworzyć konto Administratora i podnieść rolę innego konta
  (wymaga tego kontrakt `test_backdoor.py`). Ryzyko ograniczają: wyłącznik na produkcji,
  token, audyt i blokada zmian kont wyższych rangą.
- Kopie i przywracanie przez serwis działają tylko dla SQLite. Dla PostgreSQL służy `pg_dump`
  poza aplikacją.
