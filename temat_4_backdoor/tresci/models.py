"""
Modele aplikacji `tresci`: Post i Wiadomosc.

KLUCZOWA IDEA – „QuerySet z uprawnieniami”
------------------------------------------
Każdy model ma własny QuerySet z metodami typu `widoczne_dla(user)`.
To JEDYNE miejsce, w którym zapisana jest reguła „kto może co zobaczyć”.
Widoki, API i testy korzystają z tych metod, więc reguła nie jest
powielana (i nie może się rozjechać) w wielu miejscach kodu.

Przykład:
    Post.objects.widoczne_dla(request.user)          # posty do odczytu
    Post.objects.edytowalne_przez(request.user)      # posty do edycji
    Wiadomosc.objects.dostepne_dla(request.user)     # wiadomości użytkownika

Każda z metod dla użytkownika niezalogowanego lub zablokowanego zwraca
PUSTY zbiór (`.none()`) – bezpieczna wartość domyślna.
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from konta.models import Rola


def _uzytkownik_aktywny(user) -> bool:
    """Pomocniczo: czy użytkownik jest zalogowany i ma aktywne konto."""
    return bool(user and user.is_authenticated and user.is_active)


# ---------------------------------------------------------------------------
# POST – treść widoczna dla ról od określonego poziomu wzwyż
# ---------------------------------------------------------------------------

class PostQuerySet(models.QuerySet):
    def widoczne_dla(self, user):
        """
        Posty, które użytkownik może CZYTAĆ.

        Reguła: post jest widoczny, jeśli rola użytkownika >= minimalna_rola
        posta. Np. post z minimalna_rola=KIEROWNIK widzą kierownicy
        i administratorzy, ale nie pracownicy ani klienci.
        """
        if not _uzytkownik_aktywny(user):
            return self.none()
        return self.filter(minimalna_rola__lte=user.rola)

    def edytowalne_przez(self, user):
        """
        Posty, które użytkownik może EDYTOWAĆ i USUWAĆ.

        * administrator – wszystkie posty,
        * pracownik/kierownik – tylko własne (i nadal tylko takie, które
          widzi; gdyby ktoś obniżył mu rolę, traci też prawo edycji
          postów powyżej swojego poziomu),
        * klient – żadne (nie może tworzyć postów, więc nie ma własnych).
        """
        if not _uzytkownik_aktywny(user):
            return self.none()
        if user.ma_role(Rola.ADMINISTRATOR):
            return self.all()
        if not user.ma_role(Rola.PRACOWNIK):
            return self.none()
        return self.filter(autor=user, minimalna_rola__lte=user.rola)


class Post(models.Model):
    """
    Wpis (ogłoszenie, artykuł) widoczny dla określonych ról.

    `minimalna_rola` – najniższa rola, która może przeczytać wpis.
    `autor` – ustawiany WYŁĄCZNIE po stronie serwera (nie ma go w formularzu).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tytul = models.CharField("tytuł", max_length=200)
    tresc = models.TextField("treść")
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="autor",
        on_delete=models.SET_NULL,  # usunięcie konta nie kasuje treści
        null=True,
        related_name="posty",
    )
    minimalna_rola = models.PositiveSmallIntegerField(
        "widoczny od roli",
        choices=Rola.choices,
        default=Rola.KLIENT,
        db_index=True,
    )
    utworzono = models.DateTimeField("utworzono", auto_now_add=True)
    zmieniono = models.DateTimeField("zmieniono", auto_now=True)

    objects = PostQuerySet.as_manager()

    class Meta:
        verbose_name = "post"
        verbose_name_plural = "posty"
        ordering = ["-utworzono"]

    def __str__(self) -> str:
        return self.tytul


# ---------------------------------------------------------------------------
# WIADOMOŚĆ – prywatna korespondencja między dwoma użytkownikami
# ---------------------------------------------------------------------------

class WiadomoscQuerySet(models.QuerySet):
    def dostepne_dla(self, user):
        """
        Wiadomości, które użytkownik może przeczytać: TYLKO te, których
        jest nadawcą albo odbiorcą.

        Uwaga: nawet administrator NIE czyta cudzych wiadomości. Rola
        decyduje o dostępie do treści firmowych (postów), a nie do
        prywatnej korespondencji – to zasada minimalnego dostępu.
        """
        if not _uzytkownik_aktywny(user):
            return self.none()
        return self.filter(Q(nadawca=user) | Q(odbiorca=user))

    def odebrane_przez(self, user):
        if not _uzytkownik_aktywny(user):
            return self.none()
        return self.filter(odbiorca=user)

    def wyslane_przez(self, user):
        if not _uzytkownik_aktywny(user):
            return self.none()
        return self.filter(nadawca=user)


class Wiadomosc(models.Model):
    """Prywatna wiadomość. `nadawca` ustawiany po stronie serwera."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nadawca = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="nadawca",
        on_delete=models.CASCADE,
        related_name="wiadomosci_wyslane",
    )
    odbiorca = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="odbiorca",
        on_delete=models.CASCADE,
        related_name="wiadomosci_odebrane",
    )
    temat = models.CharField("temat", max_length=200)
    tresc = models.TextField("treść")
    wyslano = models.DateTimeField("wysłano", auto_now_add=True)
    przeczytana = models.BooleanField("przeczytana", default=False)

    objects = WiadomoscQuerySet.as_manager()

    class Meta:
        verbose_name = "wiadomość"
        verbose_name_plural = "wiadomości"
        ordering = ["-wyslano"]

    def __str__(self) -> str:
        return self.temat
