"""
Widoki aplikacji `tresci` (strony HTML).

Każdy widok korzysta z warstwy uprawnień z `konta/uprawnienia.py`:

  * WymaganaRolaMixin          – kontrola dostępu do strony (rola),
  * ObiektDlaUzytkownikaMixin  – kontrola dostępu do konkretnego obiektu.

Każde `get_queryset()` zaczyna się od metody uprawnień modelu
(`widoczne_dla`, `edytowalne_przez`, `dostepne_dla`). Dzięki temu nawet
jeśli ktoś wpisze w adres cudze ID, zapytanie do bazy go nie znajdzie,
a użytkownik zobaczy tylko: „Ta treść nie jest przeznaczona dla Ciebie.”
"""

from django.contrib import messages
from django.db.models import Count
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from konta.models import Rola, Uzytkownik
from konta.uprawnienia import ObiektDlaUzytkownikaMixin, WymaganaRolaMixin

from .forms import PostForm, WiadomoscForm
from .models import Post, Wiadomosc

# ---------------------------------------------------------------------------
# POSTY
# ---------------------------------------------------------------------------


class ListaPostowView(WymaganaRolaMixin, ListView):
    """
    Lista postów – tylko te, które użytkownik może czytać.

    Ograniczamy też ILOŚĆ danych: na liście pokazujemy tylko tytuł, autora
    i datę (bez pełnej treści). `.only()` sprawia, że z bazy nie są nawet
    pobierane zbędne kolumny.
    """

    template_name = "tresci/lista_postow.html"
    context_object_name = "posty"
    paginate_by = 10

    def get_queryset(self):
        return (
            Post.objects.widoczne_dla(self.request.user)
            .select_related("autor")
            .only("id", "tytul", "utworzono", "minimalna_rola", "autor__username")
        )


class SzczegolyPostuView(ObiektDlaUzytkownikaMixin, DetailView):
    """Pełna treść posta. Obiekt szukany TYLKO wśród postów widocznych dla użytkownika."""

    template_name = "tresci/post_szczegoly.html"
    context_object_name = "post"

    def get_queryset(self):
        return Post.objects.widoczne_dla(self.request.user).select_related("autor")

    def get_context_data(self, **kwargs):
        kontekst = super().get_context_data(**kwargs)
        # Przyciski „Edytuj/Usuń” pokazujemy tylko, gdy użytkownik naprawdę
        # może to zrobić – używamy tej samej reguły co widoki edycji.
        kontekst["moze_edytowac"] = (
            Post.objects.edytowalne_przez(self.request.user).filter(pk=self.object.pk).exists()
        )
        return kontekst


class NowyPostView(WymaganaRolaMixin, CreateView):
    """Dodawanie posta – od roli PRACOWNIK wzwyż. Autor ustawiany przez serwer."""

    minimalna_rola = Rola.PRACOWNIK
    form_class = PostForm
    template_name = "tresci/post_formularz.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["uzytkownik"] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.autor = self.request.user  # NIGDY z danych formularza
        messages.success(self.request, "Post został opublikowany.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("tresci:post_szczegoly", kwargs={"pk": self.object.pk})


class EdycjaPostuView(ObiektDlaUzytkownikaMixin, UpdateView):
    """
    Edycja posta. Zakres = `edytowalne_przez`, więc pracownik, który wpisze
    w adres ID cudzego posta, dostanie 403 – zarówno przy GET (formularz),
    jak i przy POST (zapis). Sprawdzenie dotyczy obu metod, bo oba
    wywołują get_object().
    """

    form_class = PostForm
    template_name = "tresci/post_formularz.html"

    def get_queryset(self):
        return Post.objects.edytowalne_przez(self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["uzytkownik"] = self.request.user
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, "Zmiany zostały zapisane.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("tresci:post_szczegoly", kwargs={"pk": self.object.pk})


class UsunieciePostuView(ObiektDlaUzytkownikaMixin, DeleteView):
    """Usuwanie posta (potwierdzenie GET, usunięcie POST z tokenem CSRF)."""

    template_name = "tresci/post_usun.html"
    success_url = reverse_lazy("tresci:lista_postow")
    context_object_name = "post"

    def get_queryset(self):
        return Post.objects.edytowalne_przez(self.request.user)

    def form_valid(self, form):
        messages.success(self.request, "Post został usunięty.")
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# WIADOMOŚCI
# ---------------------------------------------------------------------------


class SkrzynkaOdbiorczaView(WymaganaRolaMixin, ListView):
    """Wiadomości odebrane przez zalogowanego użytkownika (bez ID w adresie)."""

    template_name = "tresci/wiadomosci_lista.html"
    context_object_name = "wiadomosci"
    paginate_by = 20
    extra_context = {"skrzynka": "odebrane"}

    def get_queryset(self):
        return (
            Wiadomosc.objects.odebrane_przez(self.request.user)
            .select_related("nadawca")
            .only("id", "temat", "wyslano", "przeczytana", "nadawca__username")
        )


class SkrzynkaNadawczaView(WymaganaRolaMixin, ListView):
    """Wiadomości wysłane przez zalogowanego użytkownika."""

    template_name = "tresci/wiadomosci_lista.html"
    context_object_name = "wiadomosci"
    paginate_by = 20
    extra_context = {"skrzynka": "wyslane"}

    def get_queryset(self):
        return (
            Wiadomosc.objects.wyslane_przez(self.request.user)
            .select_related("odbiorca")
            .only("id", "temat", "wyslano", "przeczytana", "odbiorca__username")
        )


class SzczegolyWiadomosciView(ObiektDlaUzytkownikaMixin, DetailView):
    """
    Treść wiadomości – tylko dla nadawcy i odbiorcy.

    Kiedy wiadomość otwiera ODBIORCA, oznaczamy ją jako przeczytaną.
    """

    template_name = "tresci/wiadomosc_szczegoly.html"
    context_object_name = "wiadomosc"

    def get_queryset(self):
        return Wiadomosc.objects.dostepne_dla(self.request.user).select_related(
            "nadawca", "odbiorca"
        )

    def get_object(self, queryset=None):
        wiadomosc = super().get_object(queryset)
        if wiadomosc.odbiorca_id == self.request.user.pk and not wiadomosc.przeczytana:
            wiadomosc.przeczytana = True
            wiadomosc.save(update_fields=["przeczytana"])
        return wiadomosc


class NowaWiadomoscView(WymaganaRolaMixin, CreateView):
    """Wysyłanie wiadomości. Nadawca = zalogowany użytkownik (ustawiane w formularzu)."""

    form_class = WiadomoscForm
    template_name = "tresci/wiadomosc_formularz.html"
    success_url = reverse_lazy("tresci:wyslane")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["nadawca"] = self.request.user
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, "Wiadomość została wysłana.")
        return super().form_valid(form)


# ---------------------------------------------------------------------------
# PANEL KIEROWNIKA – przykład strony dostępnej tylko od określonej roli
# ---------------------------------------------------------------------------


class PanelKierownikaView(WymaganaRolaMixin, TemplateView):
    """
    Statystyki dla kierownika i administratora.

    Pokazujemy wyłącznie DANE ZAGREGOWANE (liczby), bez danych osobowych –
    kierownik nie potrzebuje listy loginów i e-maili, żeby ocenić sytuację.
    """

    minimalna_rola = Rola.KIEROWNIK
    template_name = "tresci/panel_kierownika.html"

    def get_context_data(self, **kwargs):
        kontekst = super().get_context_data(**kwargs)
        etykiety = dict(Rola.choices)

        uzytkownicy = {
            w["rola"]: w["liczba"]
            for w in Uzytkownik.objects.filter(is_active=True)
            .values("rola")
            .annotate(liczba=Count("id"))
        }
        posty = {
            w["minimalna_rola"]: w["liczba"]
            for w in Post.objects.values("minimalna_rola").annotate(liczba=Count("id"))
        }
        kontekst["statystyki"] = [
            {
                "rola": etykiety[wartosc],
                "uzytkownicy": uzytkownicy.get(wartosc, 0),
                "posty": posty.get(wartosc, 0),
            }
            for wartosc, _ in Rola.choices
        ]
        return kontekst
