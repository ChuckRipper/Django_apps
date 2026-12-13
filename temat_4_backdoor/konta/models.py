"""
Modele aplikacji `konta`: role i użytkownik.

MODEL RÓL
---------
Role są HIERARCHICZNE i zapisane jako liczby całkowite. Wyższa liczba = więcej
uprawnień. Dzięki temu pytanie „czy użytkownik ma co najmniej rolę X?” to zwykłe
porównanie `uzytkownik.rola >= X`, a w bazie danych – filtr `__lte`.

    KLIENT (10) < PRACOWNIK (20) < KIEROWNIK (30) < ADMINISTRATOR (40)

Odstępy co 10 pozwalają w przyszłości wstawić rolę pośrednią (np. 25) bez
przenumerowywania istniejących danych.

DLACZEGO UUID ZAMIAST KOLEJNYCH ID?
-----------------------------------
Kolejne numery (1, 2, 3...) zachęcają do „zgadywania” – wystarczy zmienić
/post/5/ na /post/6/. UUID (np. 3f2a9c1e-...) jest praktycznie niemożliwy do
odgadnięcia. To jednak tylko DODATKOWA warstwa obrony – prawdziwym
zabezpieczeniem jest sprawdzanie uprawnień przy KAŻDYM pobraniu obiektu
(patrz konta/uprawnienia.py).
"""

import uuid

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Rola(models.IntegerChoices):
    """Hierarchia ról w systemie (wartość liczbowa = poziom uprawnień)."""

    KLIENT = 10, "Klient"
    PRACOWNIK = 20, "Pracownik"
    KIEROWNIK = 30, "Kierownik"
    ADMINISTRATOR = 40, "Administrator"


class UzytkownikManager(UserManager):
    """
    Menedżer użytkowników.

    Jedyna zmiana względem domyślnego: konto utworzone komendą
    `createsuperuser` dostaje od razu rolę ADMINISTRATOR, żeby uprawnienia
    Django (is_superuser) i nasze role były ze sobą spójne.
    """

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("rola", Rola.ADMINISTRATOR)
        return super().create_superuser(username, email, password, **extra_fields)


class Uzytkownik(AbstractUser):
    """
    Użytkownik systemu z przypisaną rolą.

    Pole `rola` NIGDY nie jest dostępne w formularzu rejestracji – nowy
    użytkownik zawsze dostaje rolę KLIENT, a zmienić ją może wyłącznie
    administrator (panel „Użytkownicy” lub panel admina Django).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField("adres e-mail", unique=True)
    rola = models.PositiveSmallIntegerField(
        "rola",
        choices=Rola.choices,
        default=Rola.KLIENT,
        db_index=True,
        help_text="Określa, do jakich treści użytkownik ma dostęp.",
    )

    objects = UzytkownikManager()

    REQUIRED_FIELDS = ["email"]

    class Meta:
        verbose_name = "użytkownik"
        verbose_name_plural = "użytkownicy"
        ordering = ["username"]

    def __str__(self) -> str:
        return self.username

    # ------------------------------------------------------------------
    # Sprawdzanie ról – JEDYNE miejsce, w którym zapisana jest ta logika.
    # Wszystkie widoki, formularze i szablony korzystają z tych metod.
    # ------------------------------------------------------------------

    def ma_role(self, minimalna_rola: int) -> bool:
        """
        Zwraca True, jeśli użytkownik jest aktywny i ma rolę CO NAJMNIEJ
        `minimalna_rola`. Konto zablokowane (is_active=False) nie ma żadnych
        uprawnień, niezależnie od zapisanej roli.
        """
        return bool(self.is_active and self.rola >= minimalna_rola)

    # Właściwości pomocnicze – wygodne w szablonach, gdzie nie da się
    # wywołać metody z argumentem (np. {% if user.jest_kierownikiem %}).

    @property
    def jest_pracownikiem(self) -> bool:
        return self.ma_role(Rola.PRACOWNIK)

    @property
    def jest_kierownikiem(self) -> bool:
        return self.ma_role(Rola.KIEROWNIK)

    @property
    def jest_administratorem(self) -> bool:
        return self.ma_role(Rola.ADMINISTRATOR)
