"""
Widoki aplikacji `konta`: rejestracja, logowanie, profil, zarządzanie rolami
oraz wspólna strona błędu 403.
"""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from .forms import RejestracjaForm, ZmianaRoliForm
from .models import Rola, Uzytkownik
from .uprawnienia import (
    KOMUNIKAT_BRAK_DOSTEPU,
    ObiektDlaUzytkownikaMixin,
    WymaganaRolaMixin,
    logger,
)


# ---------------------------------------------------------------------------
# Strona błędu 403 – wspólna dla CAŁEJ aplikacji
# ---------------------------------------------------------------------------

def brak_dostepu(request, exception=None):
    """
    Handler błędu 403 (zarejestrowany w config/urls.py jako `handler403`).

    Celowo IGNORUJEMY treść wyjątku i zawsze pokazujemy ten sam, stały
    komunikat. Gwarantuje to, że żaden programista przez przypadek nie
    przekaże do użytkownika szczegółów (np. `PermissionDenied(post.tytul)`).

    Uwaga: wyjątki PermissionDenied rzucane przez Django poza naszą warstwą
    uprawnień (np. błąd CSRF ma osobny handler) też trafiają tutaj –
    dlatego nie logujemy ich podwójnie, logowanie robi `odmow_dostepu`.
    """
    return render(
        request,
        "403.html",
        {"komunikat": KOMUNIKAT_BRAK_DOSTEPU},
        status=403,
    )


# ---------------------------------------------------------------------------
# Rejestracja, logowanie, wylogowanie
# ---------------------------------------------------------------------------

class RejestracjaView(CreateView):
    """
    Rejestracja nowego użytkownika.

    Po poprawnej rejestracji użytkownik jest od razu logowany i otrzymuje
    rolę KLIENT (ustawianą w RejestracjaForm.save()).
    Zalogowany użytkownik nie może się zarejestrować ponownie.
    """

    form_class = RejestracjaForm
    template_name = "konta/rejestracja.html"
    success_url = reverse_lazy("tresci:lista_postow")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(self.success_url)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        odpowiedz = super().form_valid(form)  # zapisuje self.object
        # login() zmienia identyfikator sesji (ochrona przed session fixation).
        login(self.request, self.object)
        messages.success(self.request, "Konto zostało utworzone. Witaj!")
        return odpowiedz


class LogowanieView(LoginView):
    """
    Logowanie. `redirect_authenticated_user` – zalogowany nie widzi formularza.

    Komunikat błędu Django jest ogólny („Wprowadź poprawny login i hasło”),
    więc nie zdradza, czy dany login istnieje.
    """

    template_name = "registration/login.html"
    redirect_authenticated_user = True


class WylogowanieView(LogoutView):
    """
    Wylogowanie – w Django 5 wyłącznie metodą POST (ochrona przed CSRF).

    Utwardzenie (scenariusz „wspólny komputer”): po wylogowaniu przycisk
    „Wstecz” nie może pokazać prywatnej strony z pamięci przeglądarki.
    Nagłówek Clear-Site-Data każe przeglądarce wyczyścić cache, ciasteczka
    i magazyny tej witryny; no-store dotyczy też samej odpowiedzi.
    """

    def post(self, request, *args, **kwargs):
        odpowiedz = super().post(request, *args, **kwargs)
        odpowiedz["Clear-Site-Data"] = '"cache", "cookies", "storage"'
        odpowiedz["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        return odpowiedz


# ---------------------------------------------------------------------------
# Profil – zawsze WŁASNY, bez ID w adresie
# ---------------------------------------------------------------------------

class ProfilView(WymaganaRolaMixin, TemplateView):
    """
    Profil zalogowanego użytkownika.

    Adres to /konta/profil/ – BEZ żadnego ID. Użytkownik jest brany z sesji
    (`request.user`), więc nie da się podejrzeć cudzego profilu przez
    podmianę parametru. To najprostsza i najskuteczniejsza ochrona dla
    zasobów „moich”.
    """

    template_name = "konta/profil.html"


# ---------------------------------------------------------------------------
# Zarządzanie użytkownikami – tylko ADMINISTRATOR
# ---------------------------------------------------------------------------

class ListaUzytkownikowView(WymaganaRolaMixin, ListView):
    """Lista użytkowników z ich rolami. Dostęp: tylko administrator."""

    minimalna_rola = Rola.ADMINISTRATOR
    template_name = "konta/uzytkownicy.html"
    context_object_name = "uzytkownicy"
    paginate_by = 25

    def get_queryset(self):
        # .only() – pobieramy z bazy wyłącznie pola potrzebne na liście
        # (bez hasła, dat logowania itp.).
        return Uzytkownik.objects.only("id", "username", "email", "rola", "is_active")


class ZmianaRoliView(ObiektDlaUzytkownikaMixin, UpdateView):
    """
    Zmiana roli wybranego użytkownika. Dostęp: tylko administrator.

    Administrator NIE może zmienić roli samemu sobie – chroni to przed
    przypadkowym odebraniem sobie uprawnień i zablokowaniem systemu.
    Technicznie: własne konto jest wyłączone z queryset, więc próba
    otwarcia /konta/uzytkownicy/<moje-id>/rola/ kończy się 403.
    """

    minimalna_rola = Rola.ADMINISTRATOR
    form_class = ZmianaRoliForm
    template_name = "konta/zmiana_roli.html"
    success_url = reverse_lazy("konta:uzytkownicy")
    context_object_name = "edytowany"

    def get_queryset(self):
        return Uzytkownik.objects.exclude(pk=self.request.user.pk)

    def form_valid(self, form):
        if "rola" in form.changed_data or "is_active" in form.changed_data:
            # Zmiana uprawnień to zdarzenie bezpieczeństwa – zapisujemy je
            # w tym samym logu audytu, co odmowy dostępu.
            logger.info(
                "ZMIANA UPRAWNIEŃ | administrator=%s | użytkownik=%s | rola=%s | aktywny=%s",
                self.request.user.get_username(),
                self.object.get_username(),
                form.cleaned_data["rola"],
                form.cleaned_data["is_active"],
            )
        messages.success(self.request, f"Zapisano zmiany dla użytkownika {self.object}.")
        return super().form_valid(form)
