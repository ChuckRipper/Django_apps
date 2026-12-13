"""
WARSTWA UPRAWNIEŃ – serce zabezpieczeń aplikacji.

Ten moduł zawiera wszystkie narzędzia, których widoki używają do kontroli
dostępu. Zasada jest prosta: ŻADEN widok nie pobiera obiektu „gołym”
`Model.objects.get(pk=...)`. Zamiast tego obiekt jest szukany WYŁĄCZNIE w
zbiorze rekordów, do których bieżący użytkownik ma prawo (np.
`Post.objects.widoczne_dla(user)`).

Dzięki temu podmiana ID w adresie (atak IDOR – Insecure Direct Object
Reference) nic nie daje: obiekt spoza zakresu użytkownika po prostu „nie
istnieje” dla zapytania, a użytkownik dostaje neutralny komunikat.

Trzy poziomy ochrony
--------------------
1. `wymagana_rola` / `WymaganaRolaMixin`
       – czy użytkownik w ogóle może wejść na daną STRONĘ
         (np. panel kierownika tylko dla roli >= KIEROWNIK).
2. `ObiektDlaUzytkownikaMixin`
       – czy użytkownik może zobaczyć/edytować KONKRETNY OBIEKT
         (np. tę wiadomość, ten post).
3. Formularze z jawną listą pól (`fields = [...]`)
       – użytkownik nie może „dopisać” do żądania pól, których nie powinien
         zmieniać (np. `rola`, `autor`, `nadawca`).

Dlaczego ten sam komunikat dla „nie istnieje” i „brak dostępu”?
---------------------------------------------------------------
Gdybyśmy zwracali 404 dla nieistniejących obiektów, a 403 dla cudzych,
atakujący mógłby sprawdzać, które ID istnieją (enumeracja). Dlatego OBA
przypadki kończą się identyczną odpowiedzią 403 z tym samym tekstem.
"""

from __future__ import annotations

import logging
from functools import wraps
from typing import NoReturn

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError

# Logger audytu – konfiguracja w config/settings.py (LOGGING).
logger = logging.getLogger("bezpieczenstwo")

# Jedyny komunikat, jaki zobaczy użytkownik przy odmowie dostępu.
# Celowo NIE zawiera żadnych szczegółów (tytułu, autora, wymaganej roli...).
KOMUNIKAT_BRAK_DOSTEPU = "Ta treść nie jest przeznaczona dla Ciebie."


def _adres_ip(request) -> str:
    """
    Adres IP klienta do logów audytu.

    Używamy REMOTE_ADDR, a nie nagłówka X-Forwarded-For, bo ten drugi może
    sfałszować sam klient. Za zaufanym proxy należy skonfigurować serwer
    (np. nginx), by ustawiał REMOTE_ADDR poprawnie.
    """
    return request.META.get("REMOTE_ADDR", "?")


def zapisz_odmowe(request, powod: str) -> None:
    """
    Zapisuje w logu audytu informację o odmowie dostępu.

    Szczegóły (np. które ID próbowano otworzyć) trafiają TYLKO do logu
    serwera – nigdy do odpowiedzi wysyłanej użytkownikowi.
    """
    uzytkownik = getattr(request, "user", None)
    login = uzytkownik.get_username() if uzytkownik and uzytkownik.is_authenticated else "anonim"
    logger.warning(
        "ODMOWA DOSTĘPU | użytkownik=%s | ip=%s | %s %s | powód: %s",
        login,
        _adres_ip(request),
        request.method,
        request.path,
        powod,
    )


def odmow_dostepu(request, powod: str) -> NoReturn:
    """
    Loguje odmowę i przerywa obsługę żądania wyjątkiem PermissionDenied.

    Django przechwyci wyjątek i wywoła `handler403` (konta.views.brak_dostepu),
    który wyrenderuje neutralną stronę 403.
    """
    zapisz_odmowe(request, powod)
    raise PermissionDenied(KOMUNIKAT_BRAK_DOSTEPU)


# ---------------------------------------------------------------------------
# 1. Dostęp do STRONY na podstawie roli
# ---------------------------------------------------------------------------

def wymagana_rola(minimalna_rola: int):
    """
    Dekorator dla widoków funkcyjnych.

    Przykład:
        @wymagana_rola(Rola.KIEROWNIK)
        def raport(request): ...

    * niezalogowany  -> przekierowanie na stronę logowania,
    * zbyt niska rola -> strona 403 „Ta treść nie jest przeznaczona dla Ciebie”.
    """

    def dekorator(widok):
        @wraps(widok)
        def opakowanie(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not request.user.ma_role(minimalna_rola):
                odmow_dostepu(request, f"rola {request.user.rola} < wymagana {minimalna_rola}")
            return widok(request, *args, **kwargs)

        return opakowanie

    return dekorator


class WymaganaRolaMixin(LoginRequiredMixin):
    """
    Mixin dla widoków klasowych – odpowiednik dekoratora `wymagana_rola`.

    Użycie:
        class PanelKierownikaView(WymaganaRolaMixin, TemplateView):
            minimalna_rola = Rola.KIEROWNIK

    Jeżeli `minimalna_rola` = None, wymagane jest tylko zalogowanie.
    Mixin MUSI stać na liście klas bazowych PRZED klasą widoku Django,
    żeby jego `dispatch` wykonał się jako pierwszy.
    """

    minimalna_rola: int | None = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()  # -> przekierowanie na logowanie
        if self.minimalna_rola is not None and not request.user.ma_role(self.minimalna_rola):
            odmow_dostepu(
                request, f"rola {request.user.rola} < wymagana {self.minimalna_rola}"
            )
        return super().dispatch(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# 2. Dostęp do KONKRETNEGO OBIEKTU (ochrona przed podmianą ID w adresie)
# ---------------------------------------------------------------------------

class ObiektDlaUzytkownikaMixin(WymaganaRolaMixin):
    """
    Mixin dla DetailView / UpdateView / DeleteView.

    Działanie:
      1. Widok MUSI zdefiniować `get_queryset()` zwracające wyłącznie obiekty
         dozwolone dla `self.request.user` (np. `Post.objects.widoczne_dla(...)`).
         Jeśli tego nie zrobi, mixin rzuci ImproperlyConfigured – to zasada
         „bezpieczne domyślnie”: zapomnienie o filtrze nie otworzy danych,
         tylko wywali błąd już przy pierwszym teście.
      2. `get_object()` szuka obiektu o ID z adresu TYLKO w tym zbiorze.
      3. Jeśli go tam nie ma (bo nie istnieje ALBO należy do kogoś innego),
         zwracamy 403 z neutralnym komunikatem. Żadne pole obiektu nie trafia
         do odpowiedzi – obiekt w ogóle nie zostaje załadowany z bazy.
    """

    def get_queryset(self):
        raise ImproperlyConfigured(
            f"{self.__class__.__name__} musi nadpisać get_queryset() i zwrócić "
            "wyłącznie obiekty dostępne dla bieżącego użytkownika."
        )

    def get_object(self, queryset=None):
        if queryset is None:
            queryset = self.get_queryset()

        klucz = self.kwargs.get(self.pk_url_kwarg)
        try:
            return queryset.get(pk=klucz)
        except (queryset.model.DoesNotExist, ValidationError, ValueError):
            # Obiekt nie istnieje LUB jest poza zakresem użytkownika –
            # celowo traktujemy oba przypadki identycznie.
            odmow_dostepu(
                self.request,
                f"obiekt {queryset.model.__name__} id={klucz} poza zakresem użytkownika",
            )
