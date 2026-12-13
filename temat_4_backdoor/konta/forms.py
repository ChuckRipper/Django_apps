"""
Formularze aplikacji `konta`.

Zasada bezpieczeństwa: każdy ModelForm ma JAWNĄ listę pól (`fields = [...]`),
nigdy `"__all__"`. Gdyby formularz rejestracji obejmował wszystkie pola modelu,
atakujący mógłby dopisać do żądania POST `rola=40` i zarejestrować się od
razu jako administrator (atak „mass assignment”). Pola spoza listy Django
po prostu ignoruje.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Rola, Uzytkownik


class RejestracjaForm(UserCreationForm):
    """
    Formularz rejestracji nowego konta.

    Zawiera tylko: login, e-mail, hasło i powtórzenie hasła.
    Rola jest ustawiana po stronie serwera (zawsze KLIENT) – patrz `save()`.
    """

    email = forms.EmailField(label="Adres e-mail", required=True)

    class Meta(UserCreationForm.Meta):
        model = Uzytkownik
        fields = ("username", "email")  # <- celowo BEZ pola `rola`

    def clean_email(self):
        """Normalizuje e-mail (małe litery) i sprawdza unikalność."""
        email = self.cleaned_data["email"].strip().lower()
        if Uzytkownik.objects.filter(email__iexact=email).exists():
            # Komunikat nie zdradza wprost, że konto z tym adresem istnieje.
            raise forms.ValidationError("Nie można użyć tego adresu e-mail.")
        return email

    def save(self, commit=True):
        uzytkownik = super().save(commit=False)
        # Twarde ustawienie roli po stronie serwera – niezależnie od tego,
        # co przyszło w żądaniu.
        uzytkownik.rola = Rola.KLIENT
        uzytkownik.is_staff = False
        uzytkownik.is_superuser = False
        if commit:
            uzytkownik.save()
        return uzytkownik


class ZmianaRoliForm(forms.ModelForm):
    """
    Formularz zmiany roli – dostępny wyłącznie dla administratora.
    Pozwala zmienić TYLKO rolę i aktywność konta, nic więcej.
    """

    class Meta:
        model = Uzytkownik
        fields = ["rola", "is_active"]
        labels = {"is_active": "Konto aktywne"}
