"""
Middleware bezpieczeństwa aplikacji `konta`.
"""


class BrakCacheDlaZalogowanychMiddleware:
    """
    Zakazuje przeglądarce (i serwerom pośrednim) zapisywania w pamięci
    podręcznej stron wyświetlanych zalogowanym użytkownikom.

    Problem, który rozwiązuje: ktoś loguje się na wspólnym komputerze,
    czyta prywatną wiadomość i się wylogowuje. Bez tego nagłówka kolejna
    osoba mogłaby kliknąć „Wstecz” i zobaczyć stronę z cache przeglądarki.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        uzytkownik = getattr(request, "user", None)
        if uzytkownik is not None and uzytkownik.is_authenticated:
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response["Pragma"] = "no-cache"
        return response


# ---------------------------------------------------------------------------
# Skradzione ciasteczko sesji
# ---------------------------------------------------------------------------

import hashlib
import logging
import time

from django.conf import settings
from django.contrib.auth import logout

from .uprawnienia import _adres_ip

logger = logging.getLogger("bezpieczenstwo")

KLUCZ_ODCISKU = "_odcisk_klienta"
KLUCZ_AKTYWNOSCI = "_ostatnia_aktywnosc"


def odcisk_klienta(request) -> str:
    """
    Skrót przeglądarki (User-Agent) i – jeśli włączone – adresu IP.

    W sesji przechowujemy tylko skrót SHA-256, nie surowe dane klienta.
    """
    czesci = [request.META.get("HTTP_USER_AGENT", "")]
    if getattr(settings, "SESJA_PRZYPIETA_DO_IP", True):
        czesci.append(_adres_ip(request))
    return hashlib.sha256("\n".join(czesci).encode()).hexdigest()


def przypnij_sesje(request) -> None:
    """Zapisuje odcisk klienta i znacznik aktywności w sesji."""
    request.session[KLUCZ_ODCISKU] = odcisk_klienta(request)
    request.session[KLUCZ_AKTYWNOSCI] = int(time.time())


class OchronaSesjiMiddleware:
    """
    Ochrona przed użyciem skradzionego ciasteczka sesji (session hijacking).

    Problem: ciasteczko `sessionid` to jedyny dowód zalogowania. Kto je
    skopiuje (DevTools na wspólnym komputerze, złośliwe rozszerzenie, kopia
    bazy z tabelą `django_session`), wkleja je do własnej przeglądarki albo
    do `curl -b` i jest zalogowany jako ofiara – także jako administrator.

    Rozwiązanie:
      1. Przy logowaniu sesja dostaje odcisk klienta (skrót User-Agent + IP).
         Żądanie z innym odciskiem = sesja zostaje unieważniona (logout),
         a zdarzenie trafia do logu audytu.
      2. Sesja wygasa po SESJA_LIMIT_BEZCZYNNOSCI sekundach bez aktywności,
         niezależnie od maksymalnego czasu życia (SESSION_COOKIE_AGE).

    Odcisk to utrudnienie, a nie pełne zabezpieczenie (User-Agent da się
    podrobić, a w jednej sieci NAT wiele osób ma ten sam IP) – dlatego
    działa razem z HttpOnly, Secure, krótkim czasem życia sesji i tokenem
    X-Backdoor-Token dla wejścia serwisowego.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        uzytkownik = getattr(request, "user", None)
        if uzytkownik is not None and uzytkownik.is_authenticated:
            powod = self._powod_uniewaznienia(request)
            if powod:
                logger.warning(
                    "PRZEJĘCIE SESJI? | użytkownik=%s | ip=%s | %s %s | powód: %s",
                    uzytkownik.get_username(),
                    _adres_ip(request),
                    request.method,
                    request.path,
                    powod,
                )
                logout(request)  # kasuje sesję w bazie i ustawia AnonymousUser
        return self.get_response(request)

    def _powod_uniewaznienia(self, request) -> str | None:
        sesja = request.session
        teraz = int(time.time())

        zapisany = sesja.get(KLUCZ_ODCISKU)
        if zapisany is None:
            # Sesja sprzed włączenia ochrony albo logowanie bez żądania HTTP
            # (np. Client.force_login w testach) – przypinamy przy pierwszym użyciu.
            przypnij_sesje(request)
            return None
        if zapisany != odcisk_klienta(request):
            return "inna przeglądarka lub adres IP niż przy logowaniu"

        ostatnia = sesja.get(KLUCZ_AKTYWNOSCI, teraz)
        if teraz - ostatnia > settings.SESJA_LIMIT_BEZCZYNNOSCI:
            return "przekroczony limit bezczynności"
        if teraz - ostatnia >= 60:
            # Zapis co najwyżej raz na minutę – mniej zapisów do bazy sesji.
            sesja[KLUCZ_AKTYWNOSCI] = teraz
        return None
