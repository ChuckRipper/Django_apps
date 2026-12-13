"""
BACKDOOR – wejście serwisowe dla studentów (wersja UTWARDZONA).
================================================================

Funkcje serwisowe z `backdoor_instrukcja.md` zostają (są integralną częścią
projektu i mają swoje testy w `konta/tests/test_backdoor.py`), ale każda z nich
przechodzi przez wspólną „bramkę” `@serwis(...)` z wieloma warstwami ochrony.
Opis zagrożeń i decyzji: `docs/UTWARDZENIE_BACKDOOR.md`.

Warstwy ochrony (kolejność ma znaczenie):

 0. Wyłącznik  – `BACKDOOR_WLACZONY` (env DJANGO_BACKDOOR). Na produkcji
                 domyślnie WYŁĄCZONY: wszystkie adresy zwracają zwykłe 404,
                 nieodróżnialne od nieistniejącej strony.
 1. Tożsamość  – zalogowany, aktywny użytkownik z rolą ≥ Kierownik. Odmowa
                 jest neutralna (ten sam komunikat co w całej aplikacji)
                 i trafia do logu audytu.
 2. Metoda     – operacje zmieniające dane tylko POST (GET z <img src=...>
                 nic nie zmieni); odczyty GET/POST.
 3. CSRF       – usunięto `@csrf_exempt`. Sesja w ciasteczku + brak tokena
                 CSRF = klasyczny atak cross-site; teraz obowiązuje token.
 4. Drugi czynnik – jeśli ustawiono `BACKDOOR_TOKEN` (env DJANGO_BACKDOOR_TOKEN),
                 każde żądanie musi mieć nagłówek `X-Backdoor-Token` (porównanie
                 w stałym czasie). Kradzież samej sesji kierownika nie wystarczy.
 5. Limit      – maks. `BACKDOOR_LIMIT_NA_MINUTE` wywołań na użytkownika.
 6. Audyt      – KAŻDE wywołanie (udane i odrzucone) jest logowane:
                 kto, IP, metoda, adres, wynik. Wartości haseł nigdy.
 7. Błędy      – wyjątki nie wyciekają do odpowiedzi (tylko do logu).

Dodatkowo w samych funkcjach:
  * pliki kopii tylko w `BACKDOOR_KATALOG_KOPII`, sama nazwa pliku
    (koniec z path traversal `../` i ścieżkami bezwzględnymi),
  * przywracanie tylko z prawdziwego pliku SQLite (sprawdzany nagłówek),
  * automatyczna kopia przed operacjami niszczącymi,
  * podmiana pól i zmiana właściciela tylko w modelach treści (nigdy w kontach),
    tylko na obiektach, które wywołujący i tak może edytować (IDOR),
    tylko pola z białej listy i z walidacją modelu,
  * nie można modyfikować kont o roli wyższej od własnej ani własnego konta,
  * żadne hasło ani hash nie jest zwracany w odpowiedzi,
  * dane od klienta nie są odbijane w odpowiedziach (reflected XSS).
"""

import json
import logging
import re
import secrets
import sqlite3
import string
import time
import uuid
from functools import wraps
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import connection, models, transaction
from django.http import Http404, HttpResponse

from .models import Rola, Uzytkownik
from .uprawnienia import KOMUNIKAT_BRAK_DOSTEPU, _adres_ip, zapisz_odmowe
from tresci.models import Post, Wiadomosc

logger = logging.getLogger("bezpieczenstwo")

# Mapowanie słów na role – możecie podać albo numer, albo słowo.
ROLE_MAP = {
    "klient": Rola.KLIENT,
    "pracownik": Rola.PRACOWNIK,
    "kierownik": Rola.KIEROWNIK,
    "administrator": Rola.ADMINISTRATOR,
    "10": Rola.KLIENT,
    "20": Rola.PRACOWNIK,
    "30": Rola.KIEROWNIK,
    "40": Rola.ADMINISTRATOR,
}

# Modele, w których wolno podmieniać pola / właściciela. Konta – NIGDY.
MODELE_TRESCI = {"tresci.post": Post, "tresci.wiadomosc": Wiadomosc}

# Pola, których nie wolno ustawić „z ręki” nawet w modelach treści.
POLA_ZABRONIONE = {"id", "pk", "autor", "nadawca", "odbiorca", "utworzono", "zmieniono", "wyslano"}

# Pola właściciela per model (zamiast zgadywania przez hasattr()).
POLA_WLASCICIELA = {Post: "autor", Wiadomosc: "nadawca"}

# Bezpieczna nazwa pliku kopii: litery, cyfry, . _ - ; rozszerzenie .sqlite / .sqlite3
WZOR_NAZWY_KOPII = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.sqlite3?$")
NAGLOWEK_SQLITE = b"SQLite format 3\x00"

METODY_ZAPISU = ("POST",)
METODY_ODCZYTU = ("GET", "POST")


# ---------------------------------------------------------------------------
# Odpowiedzi
# ---------------------------------------------------------------------------

def _json(odpowiedz: dict, status: int = 200) -> HttpResponse:
    """Zwraca odpowiedź JSON. Odpowiedzi serwisu nigdy nie są cache'owane."""
    odp = HttpResponse(
        json.dumps(odpowiedz, ensure_ascii=False, default=str),
        content_type="application/json; charset=utf-8",
        status=status,
    )
    odp["Cache-Control"] = "no-store"
    return odp


def _bloszek(odpowiedz: dict) -> HttpResponse:
    return _json(odpowiedz, 403)


def _brak(odpowiedz: dict) -> HttpResponse:
    return _json(odpowiedz, 404)


def _zle_dane(komunikat: str) -> HttpResponse:
    return _json({"komunikat": komunikat}, 400)


def _odmowa_neutralna() -> HttpResponse:
    """Jeden komunikat dla anonima, za niskiej roli, złego tokena – nic nie zdradza."""
    return _bloszek({"komunikat": KOMUNIKAT_BRAK_DOSTEPU})


def _poprawne_uuid(wartosc) -> bool:
    try:
        uuid.UUID(str(wartosc))
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Bramka bezpieczeństwa
# ---------------------------------------------------------------------------

def _dostep(request) -> bool:
    """Czy użytkownik może używać backdooru (zalogowany + aktywny + rola ≥ Kierownik)."""
    return (
        request.user.is_authenticated
        and request.user.is_active
        and request.user.ma_role(Rola.KIEROWNIK)
    )


def _token_poprawny(request) -> bool:
    """Drugi czynnik: wymagany tylko, gdy BACKDOOR_TOKEN jest ustawiony."""
    oczekiwany = getattr(settings, "BACKDOOR_TOKEN", "")
    if not oczekiwany:
        return True
    podany = request.headers.get("X-Backdoor-Token", "")
    return secrets.compare_digest(podany.encode(), oczekiwany.encode())


def _limit_przekroczony(request) -> bool:
    """Prosty limit wywołań na użytkownika w oknie jednej minuty."""
    limit = getattr(settings, "BACKDOOR_LIMIT_NA_MINUTE", 30)
    klucz = f"backdoor-limit:{request.user.pk}:{int(time.time() // 60)}"
    cache.add(klucz, 0, timeout=70)
    try:
        liczba = cache.incr(klucz)
    except ValueError:
        cache.set(klucz, 1, timeout=70)
        liczba = 1
    return liczba > limit


def _audyt(request, wynik: str, status: int) -> None:
    logger.info(
        "BACKDOOR | użytkownik=%s | ip=%s | %s %s | funkcja=%s | status=%s",
        request.user.get_username() if request.user.is_authenticated else "anonim",
        _adres_ip(request),
        request.method,
        request.path,
        wynik,
        status,
    )


def serwis(metody=METODY_ZAPISU):
    """
    Dekorator – jedyna droga do funkcji serwisowej. Kolejność warstw opisana
    w docstringu modułu. Celowo BEZ @csrf_exempt.
    """

    def dekorator(widok):
        @wraps(widok)
        def opakowanie(request, *args, **kwargs):
            # 0. Wyłącznik – wyłączony serwis wygląda jak nieistniejący adres.
            if not getattr(settings, "BACKDOOR_WLACZONY", False):
                zapisz_odmowe(request, "backdoor wyłączony (próba użycia)")
                raise Http404

            # 1. Tożsamość i rola.
            if not _dostep(request):
                zapisz_odmowe(request, "backdoor – brak roli ≥ Kierownik")
                return _odmowa_neutralna()

            # 2. Metoda HTTP.
            if request.method not in metody:
                zapisz_odmowe(request, f"backdoor – niedozwolona metoda {request.method}")
                odp = _json({"komunikat": "Niedozwolona metoda."}, 405)
                odp["Allow"] = ", ".join(metody)
                return odp

            # 4. Drugi czynnik (3. – CSRF – sprawdza już CsrfViewMiddleware).
            if not _token_poprawny(request):
                zapisz_odmowe(request, "backdoor – zły lub brak X-Backdoor-Token")
                return _odmowa_neutralna()

            # 5. Limit wywołań.
            if _limit_przekroczony(request):
                zapisz_odmowe(request, "backdoor – przekroczony limit wywołań")
                return _json({"komunikat": "Zbyt wiele żądań. Spróbuj za chwilę."}, 429)

            # 7. Wyjątki nie wyciekają do klienta.
            try:
                odp = widok(request, *args, **kwargs)
            except Exception:  # noqa: BLE001 – celowo łapiemy wszystko
                logger.exception("BACKDOOR | błąd w %s", widok.__name__)
                odp = _json({"komunikat": "Operacja nieudana."}, 500)

            # 6. Audyt każdego wywołania.
            _audyt(request, widok.__name__, odp.status_code)
            return odp

        return opakowanie

    return dekorator


# ---------------------------------------------------------------------------
# Pomocnicze: kopie bazy (bez path traversal)
# ---------------------------------------------------------------------------

def _katalog_kopii() -> Path:
    katalog = Path(settings.BACKDOOR_KATALOG_KOPII).resolve()
    katalog.mkdir(parents=True, exist_ok=True)
    return katalog


def _sciezka_kopii(nazwa: str) -> Path | None:
    """
    Zamienia nazwę od klienta na bezpieczną ścieżkę w katalogu kopii.

    Bierzemy wyłącznie OSTATNI człon (więc `/etc/passwd`, `../../x.sqlite`,
    `C:\\x.sqlite` lądują jako zwykła nazwa w katalogu kopii) i sprawdzamy
    ją białą listą znaków. Na koniec upewniamy się, że po rozwiązaniu
    ścieżki wciąż jesteśmy w katalogu kopii.
    """
    nazwa = PurePosixPath((nazwa or "").replace("\\", "/")).name
    if not WZOR_NAZWY_KOPII.match(nazwa) or ".." in nazwa:
        return None
    katalog = _katalog_kopii()
    sciezka = (katalog / nazwa).resolve()
    if sciezka.parent != katalog:
        return None
    return sciezka


def _baza_to_sqlite() -> bool:
    return connection.vendor == "sqlite"


def _zrob_kopie(sciezka: Path) -> None:
    """Spójna kopia przez API backup SQLite (działa też przy otwartym połączeniu)."""
    connection.ensure_connection()
    # Zapis do pliku tymczasowego i podmiana na końcu: istniejąca kopia o tej
    # nazwie jest nadpisywana w całości, a przerwana operacja nie zostawia
    # w katalogu kopii uszkodzonego pliku.
    docelowa, sciezka = sciezka, sciezka.with_name(sciezka.name + ".tmp")
    sciezka.unlink(missing_ok=True)
    cel = sqlite3.connect(str(sciezka))
    try:
        if connection.in_atomic_block:
            # Wewnątrz otwartej transakcji (np. TestCase) API backup czeka na
            # blokadę w nieskończoność – wtedy zrzut SQL z tego samego połączenia.
            cel.executescript("\n".join(connection.connection.iterdump()))
        else:
            connection.connection.backup(cel)
    finally:
        cel.close()
    sciezka.replace(docelowa)


def _kopia_automatyczna(powod: str) -> str | None:
    """Kopia przed operacją niszczącą – zawsze, bez pytania (jeśli SQLite)."""
    if not _baza_to_sqlite():
        return None
    nazwa = f"auto-{powod}-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.sqlite3"
    _zrob_kopie(_katalog_kopii() / nazwa)
    return nazwa


def _mozna_modyfikowac_konto(aktor, cel) -> bool:
    """Nie własne konto, nie superuser, rola celu nie wyższa niż aktora."""
    return cel.pk != aktor.pk and not cel.is_superuser and cel.rola <= aktor.rola


def _obiekt_tresci(model_cl, obj_id, user):
    """
    Obiekt treści, który `user` i tak mógłby edytować – reguły z QuerySetów
    aplikacji (ochrona IDOR). Cudzy = nieistniejący (ta sama odpowiedź 404).
    """
    if not _poprawne_uuid(obj_id):
        return None
    if model_cl is Post:
        zbior = Post.objects.edytowalne_przez(user)
    else:
        zbior = Wiadomosc.objects.wyslane_przez(user)
    return zbior.filter(pk=obj_id).first()


# ---------------------------------------------------------------------------
# 0. Status backdooru
# ---------------------------------------------------------------------------

@serwis(metody=METODY_ODCZYTU)
def backdoor_status(request):
    """JSON – czy backdoor jest aktywny i kto go wywołuje (tylko dla uprawnionych)."""
    return _json({
        "aktywny": True,
        "uzytkownik": request.user.get_username(),
        "rola": request.user.get_rola_display(),
        "aktywny_konto": bool(request.user.is_active),
        "wymaga_tokena": bool(getattr(settings, "BACKDOOR_TOKEN", "")),
    })


# ---------------------------------------------------------------------------
# 1. Usuwanie wszystkich użytkowników
# ---------------------------------------------------------------------------

@serwis()
def usun_wszystkich(request):
    """Usuwa wszystkie konta – ale wcześniej robi automatyczną kopię bazy."""
    kopia = _kopia_automatyczna("usun-wszystkich")
    liczba = Uzytkownik.objects.count()
    Uzytkownik.objects.all().delete()
    logger.warning("BACKDOOR | USUNIĘCIE WSZYSTKICH KONT | aktor=%s | liczba=%s | kopia=%s",
                   request.user.get_username(), liczba, kopia)
    return _json({
        "status": "ok",
        "usuneto": liczba,
        "kopia": kopia,
        "komunikat": f"Usunięto {liczba} kont. Kopia: {kopia or 'brak (nie SQLite)'}.",
    })


# ---------------------------------------------------------------------------
# 2. Stworzenie superadmina
# ---------------------------------------------------------------------------

@serwis()
def stworz_superadminka(request):
    """
    Tworzy użytkownika z wybraną rolą. Hasło przechodzi przez walidatory
    z AUTH_PASSWORD_VALIDATORS i NIGDY nie jest odsyłane w odpowiedzi
    (wyjątek: hasło wygenerowane przez serwer, bo inaczej nikt by go nie znał).
    Konto nigdy nie dostaje is_staff/is_superuser.
    """
    username = request.POST.get("username", "").strip()
    email = request.POST.get("email", "").strip()
    # Instrukcja używa "password", kod oryginalny "haslo" – przyjmujemy oba.
    haslo = request.POST.get("haslo") or request.POST.get("password") or ""
    rola = request.POST.get("rola", str(Rola.ADMINISTRATOR))

    if not username:
        return _zle_dane("Podaj 'username'.")

    rola_int = ROLE_MAP.get(str(rola).lower())
    if rola_int is None:
        return _zle_dane("Nieznana rola.")

    if Uzytkownik.objects.filter(username=username).exists():
        # Zachowane 403 (kontrakt testu) – bez echa nazwy konta.
        return _bloszek({"komunikat": "Nie można utworzyć tego konta."})

    wygenerowane = not haslo
    if wygenerowane:
        haslo = secrets.token_urlsafe(18)

    u = Uzytkownik(
        username=username,
        email=email or f"{username}@example.invalid",
        rola=rola_int,
        is_staff=False,
        is_superuser=False,
    )
    try:
        u.full_clean(exclude=["password"])
        validate_password(haslo, user=u)
    except ValidationError as blad:
        return _zle_dane("; ".join(blad.messages))

    u.set_password(haslo)
    u.save()
    logger.warning(
        "BACKDOOR | NOWE KONTO | aktor=%s | konto=%s | rola=%s",
        request.user.get_username(), u.username, u.rola,
    )
    odp = {
        "status": "ok",
        "uzytkownik": u.username,
        "rola": u.get_rola_display(),
        "komunikat": f"Konto '{u.username}' gotowe (rola {u.get_rola_display()}).",
    }
    if wygenerowane:
        odp["haslo_jednorazowe"] = haslo
    return _json(odp)


# ---------------------------------------------------------------------------
# 3. Zmiana roli użytkownika
# ---------------------------------------------------------------------------

@serwis()
def zmiana_rola(request):
    """Zmienia rolę i aktywność wybranego konta (nie własnego, nie wyższego rangą)."""
    username = request.POST.get("username", "")
    rola = request.POST.get("rola", "")
    is_active = request.POST.get("is_active", "on") == "on"

    cel = Uzytkownik.objects.filter(username=username).first()
    # „Nie istnieje” i „nie wolno Ci” – ta sama odpowiedź (jak w całej aplikacji).
    if cel is None or not _mozna_modyfikowac_konto(request.user, cel):
        if cel is not None:
            zapisz_odmowe(request, f"backdoor – próba zmiany konta {cel.username} (rola {cel.rola})")
        return _brak({"komunikat": "Użytkownik nie istnieje."})

    rola_int = ROLE_MAP.get(str(rola).lower())
    if rola_int is None:
        return _zle_dane("Nieznana rola.")

    poprzednia = cel.rola
    cel.rola = rola_int
    cel.is_active = is_active
    cel.save(update_fields=["rola", "is_active"])
    logger.warning(
        "BACKDOOR | ZMIANA UPRAWNIEŃ | aktor=%s | konto=%s | rola %s -> %s | aktywny=%s",
        request.user.get_username(), cel.username, poprzednia, cel.rola, cel.is_active,
    )
    return _json({
        "status": "ok",
        "uzytkownik": cel.username,
        "rola": cel.get_rola_display(),
        "aktywny": cel.is_active,
        "komunikat": f"Rola '{cel.username}' = {cel.get_rola_display()}, aktywny={cel.is_active}",
    })


# ---------------------------------------------------------------------------
# 4. Zablokowanie wszystkich użytkowników
# ---------------------------------------------------------------------------

@serwis()
def zablokuj_wszystkich(request):
    """Ustawia is_active=False dla wszystkich."""
    zablokowano = Uzytkownik.objects.update(is_active=False)
    logger.warning("BACKDOOR | BLOKADA WSZYSTKICH | aktor=%s | liczba=%s",
                   request.user.get_username(), zablokowano)
    return _json({
        "status": "ok",
        "zablokowano": zablokowano,
        "komunikat": f"Zablokowano {zablokowano} kont.",
    })


# ---------------------------------------------------------------------------
# 5. Wyzerowanie bazy (kopia ZAWSZE, nazwa kopii opcjonalnie od klienta)
# ---------------------------------------------------------------------------

@serwis()
def wyzeruj_baze(request):
    """
    Usuwa wszystkie rekordy z `Uzytkownik`, `Post`, `Wiadomosc`.
    `backup_path` – opcjonalna NAZWA kopii; katalog jest stały (BACKDOOR_KATALOG_KOPII).
    """
    backup_path = request.POST.get("backup_path", "").strip()
    kopia = None
    if _baza_to_sqlite():
        if backup_path:
            sciezka = _sciezka_kopii(backup_path)
            if sciezka is None:
                return _zle_dane("Niedozwolona nazwa pliku kopii.")
            _zrob_kopie(sciezka)
            kopia = sciezka.name
        else:
            kopia = _kopia_automatyczna("wyzeruj-baze")

    usuniete = 0
    with transaction.atomic():
        for model in (Post, Wiadomosc, Uzytkownik):
            usuniete += model.objects.count()
            model.objects.all().delete()

    logger.warning("BACKDOOR | WYZEROWANIE BAZY | aktor=%s | rekordy=%s | kopia=%s",
                   request.user.get_username(), usuniete, kopia)
    return _json({
        "status": "ok",
        "utworzono_backup": kopia is not None,
        "kopia": kopia,
        "usuneto": usuniete,
        "komunikat": f"Usunięto {usuniete} rekordów. Kopia: {kopia or 'brak'}.",
    })


# ---------------------------------------------------------------------------
# 6. Reset sesji wszystkich użytkowników
# ---------------------------------------------------------------------------

@serwis()
def reset_sesji(request):
    """Usuwa wszystkie sesje (także wywołującego – to zamierzone)."""
    from django.contrib.sessions.models import Session

    usuniete, _ = Session.objects.all().delete()
    # Sesja wywołującego też już nie istnieje – czyścimy ją także w pamięci,
    # żeby middleware nie próbował zapisać skasowanego rekordu.
    request.session.flush()
    return _json({
        "status": "ok",
        "usuneto_sesji": usuniete,
        "komunikat": f"Usunięto {usuniete} sesji.",
    })


# ---------------------------------------------------------------------------
# 7. Generator silnych haseł
# ---------------------------------------------------------------------------

@serwis()
def wygeneruj_haslo(request):
    """Zwraca losowe hasło (12–64 znaki, CSPRNG `secrets`)."""
    try:
        dlugosc = max(12, min(int(request.POST.get("dlugosc", 16)), 64))
    except (TypeError, ValueError):
        dlugosc = 16

    znaki = string.ascii_letters + string.digits + "!@#$%^&*"
    haslo = "".join(secrets.choice(znaki) for _ in range(dlugosc))
    return _json({
        "status": "ok",
        "haslo": haslo,
        "dlugosc": dlugosc,
        "komunikat": f"Hasło (dł. {dlugosc}) gotowe.",
    })


# ---------------------------------------------------------------------------
# 8. Wpisz post
# ---------------------------------------------------------------------------

@serwis()
def wpisz_post(request):
    """
    Tworzy post. Autorem jest ZAWSZE wywołujący (koniec z postami „bez autora”
    i podszywaniem się). `autor_id` innej osoby = 404, tak samo jak nieistniejący.
    """
    title = request.POST.get("title", "Post serwisowy")
    tresc = request.POST.get("tresc") or request.POST.get("treść") or "Witaj świecie!"
    autor_id = request.POST.get("autor_id", "")

    if autor_id and autor_id != str(request.user.pk):
        zapisz_odmowe(request, "backdoor – wpisz_post z cudzym lub błędnym autor_id")
        return _brak({"komunikat": "Autor o tym ID nie istnieje"})

    p = Post(tytul=title, tresc=tresc, autor=request.user)
    try:
        p.full_clean()
    except ValidationError as blad:
        return _zle_dane("; ".join(blad.messages))
    p.save()
    return _json({
        "status": "ok",
        "post_id": str(p.id),
        "tytul": p.tytul,
        "komunikat": "Post utworzony.",
    })


# ---------------------------------------------------------------------------
# 9. „Generatory ataków” – tylko statyczne przykłady edukacyjne.
#    Nic nie jest wykonywane; dane od klienta NIE są odbijane w odpowiedzi
#    (odbijanie <script> to podręcznikowy reflected XSS).
# ---------------------------------------------------------------------------

@serwis()
def wygeneruj_sql_injection(request):
    return _json({
        "status": "ok",
        "przyklad_podatny": "SELECT * FROM tresci_post WHERE tytul = '' OR '1'='1'",
        "obrona": "ORM Django parametryzuje zapytania; nie sklejaj SQL w raw()/extra().",
        "komunikat": "Przykład edukacyjny – nic nie zostało wykonane.",
    })


@serwis()
def wygeneruj_atak_xss(request):
    return _json({
        "status": "ok",
        "przyklad": "&lt;script&gt;alert('XSS')&lt;/script&gt;",
        "obrona": "Autoescape szablonów, brak |safe na treści użytkownika, CSP.",
        "komunikat": "Przykład edukacyjny – zwracany zakodowany.",
    })


@serwis()
def wygeneruj_atak_csrf(request):
    return _json({
        "status": "ok",
        "przyklad": "<form method='POST' action='https://ofiara.example/akcja/'>…</form>",
        "obrona": "CsrfViewMiddleware + {% csrf_token %}, SameSite, brak @csrf_exempt.",
        "komunikat": "Przykład edukacyjny – formularz nie celuje w tę aplikację.",
    })


@serwis()
def wygeneruj_atak_ddos(request):
    return _json({
        "status": "ok",
        "przyklad": None,
        "obrona": "Limit żądań (nginx limit_req / CDN) i limity w aplikacji (np. ten serwis).",
        "komunikat": "Skryptu DDoS celowo nie generujemy.",
    })


@serwis()
def wygeneruj_token(request):
    """Losowy token hex (do pokazania struktury); nie jest używany do uwierzytelniania."""
    try:
        dlugosc = max(16, min(int(request.POST.get("dlugosc", 16)), 64))
    except (TypeError, ValueError):
        dlugosc = 16
    raw = secrets.token_hex(dlugosc)
    return _json({
        "status": "ok",
        "token": raw,
        "dlugosc": dlugosc,
        "części": {"header": raw[:8], "payload": raw[8:32], "signature": raw[32:]},
        "komunikat": "Token gotowy (przykład – nie daje żadnego dostępu).",
    })


# ---------------------------------------------------------------------------
# 10. Statystyki – bez danych wrażliwych (minimalizacja danych)
# ---------------------------------------------------------------------------

@serwis(metody=METODY_ODCZYTU)
def wygeneruj_statystyki(request):
    """Lista kont: login, rola, aktywność. Bez e-maili, ID i hashy haseł."""
    konta = [
        {"username": u.username, "rola": u.get_rola_display(), "is_active": u.is_active}
        for u in Uzytkownik.objects.only("username", "rola", "is_active").order_by("username")
    ]
    return _json({
        "status": "ok",
        "liczba": len(konta),
        "uzytkownicy": konta,
        "komunikat": "Zestawienie bez danych wrażliwych.",
    })


# ---------------------------------------------------------------------------
# 11. Backup bazy – tylko do katalogu kopii, spójnie (API backup SQLite)
# ---------------------------------------------------------------------------

@serwis()
def wygeneruj_backup(request):
    if not _baza_to_sqlite():
        return _zle_dane("Kopia przez serwis tylko dla SQLite – użyj pg_dump.")
    nazwa = request.POST.get("nazwa_pliku") or time.strftime("%Y-%m-%d") + ".sqlite"
    sciezka = _sciezka_kopii(nazwa)
    if sciezka is None:
        return _zle_dane("Niedozwolona nazwa pliku kopii.")
    _zrob_kopie(sciezka)
    return _json({
        "status": "ok",
        "plik": sciezka.name,
        "komunikat": f"Kopia zapisana jako '{sciezka.name}' w katalogu kopii.",
    })


# ---------------------------------------------------------------------------
# 12. Podmiana pola – tylko modele treści, tylko własne obiekty, biała lista pól
# ---------------------------------------------------------------------------

def _model_tresci(nazwa: str):
    return MODELE_TRESCI.get((nazwa or "").lower())


@serwis()
def podmiana_danych(request):
    model_nazwa = request.POST.get("model", "tresci.Post")
    obj_id = request.POST.get("id")
    pole = request.POST.get("pole")
    wartosc = request.POST.get("wartość", request.POST.get("wartosc"))

    if not obj_id or not pole:
        return _bloszek({"komunikat": "Brak parametru 'id' lub 'pole'"})

    model_cl = _model_tresci(model_nazwa)
    if model_cl is None:
        zapisz_odmowe(request, "backdoor – podmiana w niedozwolonym modelu")
        return _odmowa_neutralna()

    try:
        definicja = model_cl._meta.get_field(pole)
    except FieldDoesNotExist:
        return _zle_dane("Nieznane pole.")
    if (
        pole in POLA_ZABRONIONE
        or not isinstance(definicja, models.Field)
        or definicja.is_relation
        or definicja.primary_key
        or not definicja.editable
    ):
        zapisz_odmowe(request, f"backdoor – podmiana zabronionego pola {pole}")
        return _odmowa_neutralna()

    obj = _obiekt_tresci(model_cl, obj_id, request.user)
    if obj is None:
        return _brak({"komunikat": "Obiekt nie znaleziony."})

    stara = getattr(obj, pole)
    try:
        setattr(obj, pole, definicja.to_python(wartosc))
        obj.full_clean()
    except ValidationError as blad:
        return _zle_dane("; ".join(blad.messages))
    obj.save(update_fields=[pole])
    logger.warning("BACKDOOR | PODMIANA POLA | aktor=%s | %s %s | pole=%s",
                   request.user.get_username(), model_cl._meta.label, obj.pk, pole)

    return _json({
        "status": "ok",
        "model": model_cl._meta.label,
        "id": str(obj.pk),
        "pole": pole,
        "stara_wartosc": stara,
        "nowa_wartosc": getattr(obj, pole),
        "komunikat": f"Zmieniono pole '{pole}'.",
    })


# ---------------------------------------------------------------------------
# 13. Zmiana właściciela – tylko modele treści, tylko własne obiekty,
#     nowy właściciel o roli ≤ własnej
# ---------------------------------------------------------------------------

@serwis()
def zmiana_rodzica(request):
    model_nazwa = request.POST.get("model", "tresci.Post")
    obj_id = request.POST.get("id")
    nowy_rodzic = request.POST.get("nowy_rodzic")

    if not obj_id or not nowy_rodzic:
        return _bloszek({"komunikat": "Brak parametru 'id' lub 'nowy_rodzic'"})

    model_cl = _model_tresci(model_nazwa)
    if model_cl is None:
        zapisz_odmowe(request, "backdoor – zmiana właściciela w niedozwolonym modelu")
        return _odmowa_neutralna()
    pole = POLA_WLASCICIELA[model_cl]

    obj = _obiekt_tresci(model_cl, obj_id, request.user)
    if obj is None:
        return _brak({"komunikat": "Obiekt nie znaleziony."})

    if _poprawne_uuid(nowy_rodzic):
        nowy = Uzytkownik.objects.filter(pk=nowy_rodzic).first()
    else:
        nowy = Uzytkownik.objects.filter(username=nowy_rodzic).first()
    if nowy is None or not nowy.is_active or nowy.rola > request.user.rola:
        return _brak({"komunikat": "Nowy właściciel nie znaleziony."})

    setattr(obj, pole, nowy)
    obj.save(update_fields=[pole])
    logger.warning(
        "BACKDOOR | ZMIANA WŁAŚCICIELA | aktor=%s | %s %s -> %s",
        request.user.get_username(), model_cl._meta.label, obj.pk, nowy.username,
    )
    return _json({
        "status": "ok",
        "model": model_cl._meta.label,
        "id": str(obj.pk),
        "pole": pole,
        "nowy_wlasiciel": nowy.username,
        "komunikat": f"Nowy właściciel: {nowy.username}",
    })


# ---------------------------------------------------------------------------
# 14. Przywracanie bazy – tylko z katalogu kopii i tylko prawdziwy plik SQLite
# ---------------------------------------------------------------------------

@serwis()
def odzyskaj_baze(request):
    backup_path = request.POST.get("backup_path", "").strip()
    if not backup_path:
        return _bloszek({"komunikat": "Brak parametru 'backup_path'"})
    if not _baza_to_sqlite():
        return _zle_dane("Przywracanie przez serwis tylko dla SQLite.")

    sciezka = _sciezka_kopii(backup_path)
    if sciezka is None or not sciezka.is_file():
        return _brak({"komunikat": "Plik kopii nie istnieje."})
    with sciezka.open("rb") as f:
        if f.read(len(NAGLOWEK_SQLITE)) != NAGLOWEK_SQLITE:
            return _zle_dane("To nie jest plik bazy SQLite.")

    # Kopia stanu bieżącego, potem przywrócenie przez API backup (bez nadpisywania
    # pliku pod otwartym połączeniem).
    kopia = _kopia_automatyczna("przed-odzyskaniem")
    connection.ensure_connection()
    zrodlo = sqlite3.connect(f"file:{sciezka}?mode=ro", uri=True)
    try:
        zrodlo.backup(connection.connection)
    finally:
        zrodlo.close()

    logger.warning("BACKDOOR | PRZYWRÓCENIE BAZY | aktor=%s | z=%s | kopia_przed=%s",
                   request.user.get_username(), sciezka.name, kopia)
    return _json({
        "status": "ok",
        "przywrocono_z": sciezka.name,
        "kopia_poprzedniego_stanu": kopia,
        "komunikat": f"Baza przywrócona z '{sciezka.name}'.",
    })


# ---------------------------------------------------------------------------
# 15. Reset ustawień backdooru
# ---------------------------------------------------------------------------

@serwis()
def reset_backdoor(request):
    """Usuwa `backdoor_settings.py` (stała ścieżka – brak parametru od klienta)."""
    plik = Path(settings.BASE_DIR) / "backdoor_settings.py"
    istnial = plik.is_file()
    if istnial:
        plik.unlink()
    return _json({
        "status": "ok",
        "usuniety_plik": istnial,
        "komunikat": "Ustawienia serwisu wyzerowane. Trwałe wyłączenie: DJANGO_BACKDOOR=0.",
    })
