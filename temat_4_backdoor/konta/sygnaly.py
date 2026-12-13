"""
Sygnały bezpieczeństwa aplikacji `konta`.

1. Po zalogowaniu sesja jest przypinana do klienta (odcisk User-Agent + IP).
2. Po zmianie roli lub zablokowaniu konta wszystkie sesje tego użytkownika
   są kasowane – stare (być może skradzione) ciasteczko przestaje działać,
   a nowa rola obowiązuje dopiero po ponownym zalogowaniu.
"""

import logging

from django.contrib.auth.signals import user_logged_in
from django.contrib.sessions.models import Session
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .middleware import przypnij_sesje
from .models import Uzytkownik

logger = logging.getLogger("bezpieczenstwo")


@receiver(user_logged_in)
def przypnij_sesje_po_logowaniu(sender, request, user, **kwargs):
    # Client.login()/force_login() w testach logują bez prawdziwego żądania
    # (brak REMOTE_ADDR) – wtedy middleware przypnie sesję przy pierwszym użyciu.
    if request is not None and "REMOTE_ADDR" in request.META:
        przypnij_sesje(request)


def usun_sesje_uzytkownika(uzytkownik) -> int:
    """Kasuje wszystkie aktywne sesje danego użytkownika. Zwraca ich liczbę."""
    klucz = str(uzytkownik.pk)
    do_usuniecia = [
        s.pk
        for s in Session.objects.filter(expire_date__gt=timezone.now())
        if s.get_decoded().get("_auth_user_id") == klucz
    ]
    Session.objects.filter(pk__in=do_usuniecia).delete()
    return len(do_usuniecia)


@receiver(pre_save, sender=Uzytkownik)
def zapamietaj_uprawnienia(sender, instance, **kwargs):
    if instance.pk is None:
        instance._uprawnienia_zmienione = False
        return
    poprzednie = sender.objects.filter(pk=instance.pk).values("rola", "is_active").first()
    instance._uprawnienia_zmienione = bool(poprzednie) and (
        poprzednie["rola"] != instance.rola or poprzednie["is_active"] != instance.is_active
    )


@receiver(post_save, sender=Uzytkownik)
def uniewaznij_sesje_po_zmianie_uprawnien(sender, instance, created, **kwargs):
    if created or not getattr(instance, "_uprawnienia_zmienione", False):
        return
    liczba = usun_sesje_uzytkownika(instance)
    if liczba:
        logger.info(
            "SESJE UNIEWAŻNIONE | użytkownik=%s | liczba=%s | powód: zmiana roli lub blokada konta",
            instance.get_username(),
            liczba,
        )
