"""
Formularze aplikacji `tresci`.

Wszystkie pola „wrażliwe” (autor, nadawca, daty, flaga przeczytania)
NIE występują w formularzach – ustawia je serwer. Użytkownik może
wpłynąć tylko na to, co widzi na ekranie.
"""

from django import forms
from django.contrib.auth import get_user_model

from konta.models import Rola

from .models import Post, Wiadomosc


class PostForm(forms.ModelForm):
    """
    Tworzenie/edycja posta.

    Lista ról w polu „widoczny od roli” jest OGRANICZONA do ról nie wyższych
    niż rola autora. Pracownik nie może utworzyć posta „tylko dla kierowników”,
    bo sam by go potem nie zobaczył – i nie powinien decydować o treściach
    wyższego szczebla. Ograniczenie jest sprawdzane DWA razy:
      1. w liście wyboru (wygoda),
      2. w `clean_minimalna_rola` (bezpieczeństwo – lista wyboru w HTML
         może zostać zmodyfikowana przez użytkownika w przeglądarce).
    """

    class Meta:
        model = Post
        fields = ["tytul", "tresc", "minimalna_rola"]
        widgets = {"tresc": forms.Textarea(attrs={"rows": 8})}

    def __init__(self, *args, uzytkownik, **kwargs):
        super().__init__(*args, **kwargs)
        self.uzytkownik = uzytkownik
        self.fields["minimalna_rola"].choices = [
            (wartosc, etykieta) for wartosc, etykieta in Rola.choices if wartosc <= uzytkownik.rola
        ]

    def clean_minimalna_rola(self):
        rola = self.cleaned_data["minimalna_rola"]
        if rola > self.uzytkownik.rola:
            raise forms.ValidationError("Nie możesz ustawić widoczności powyżej własnej roli.")
        return rola


class WiadomoscForm(forms.ModelForm):
    """
    Nowa wiadomość.

    Odbiorcę podaje się LOGINEM w polu tekstowym, a nie wybiera z listy.
    Lista rozwijana wszystkich użytkowników ujawniłaby każdemu klientowi
    pełną listę kont w systemie – to niepotrzebny wyciek danych.
    """

    odbiorca_login = forms.CharField(label="Odbiorca (login)", max_length=150)

    class Meta:
        model = Wiadomosc
        fields = ["temat", "tresc"]  # nadawca i odbiorca ustawiane w kodzie
        widgets = {"tresc": forms.Textarea(attrs={"rows": 6})}

    field_order = ["odbiorca_login", "temat", "tresc"]

    def __init__(self, *args, nadawca, **kwargs):
        super().__init__(*args, **kwargs)
        self.nadawca = nadawca

    def clean_odbiorca_login(self):
        login = self.cleaned_data["odbiorca_login"].strip()
        odbiorca = (
            get_user_model()
            .objects.filter(username=login, is_active=True)
            .exclude(pk=self.nadawca.pk)
            .first()
        )
        if odbiorca is None:
            # Jeden komunikat dla „nie istnieje”, „zablokowany” i „to Ty”.
            raise forms.ValidationError("Nie można wysłać wiadomości do tego odbiorcy.")
        self.odbiorca = odbiorca
        return login

    def save(self, commit=True):
        wiadomosc = super().save(commit=False)
        wiadomosc.nadawca = self.nadawca
        wiadomosc.odbiorca = self.odbiorca
        if commit:
            wiadomosc.save()
        return wiadomosc
