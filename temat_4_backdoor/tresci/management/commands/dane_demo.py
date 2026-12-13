"""
Komenda `python manage.py dane_demo` – tworzy konta testowe dla każdej roli
oraz przykładowe posty i wiadomości, żeby od razu sprawdzić działanie
uprawnień w przeglądarce.

Działa WYŁĄCZNIE przy DEBUG=True – na produkcji odmówi wykonania,
bo zakłada konta ze znanym hasłem.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from konta.models import Rola, Uzytkownik
from tresci.models import Post, Wiadomosc

HASLO_DEMO = "Demo!Haslo2026"

KONTA = [
    ("klient", Rola.KLIENT),
    ("pracownik", Rola.PRACOWNIK),
    ("kierownik", Rola.KIEROWNIK),
    ("admin", Rola.ADMINISTRATOR),
]


class Command(BaseCommand):
    help = "Tworzy konta demonstracyjne (po jednym na rolę) i przykładowe treści."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Dane demo można tworzyć tylko przy DEBUG=True.")

        konta = {}
        for login, rola in KONTA:
            uzytkownik, utworzono = Uzytkownik.objects.get_or_create(
                username=login,
                defaults={"email": f"{login}@example.com", "rola": rola},
            )
            if utworzono:
                uzytkownik.set_password(HASLO_DEMO)
                uzytkownik.save()
            konta[rola] = uzytkownik

        if not Post.objects.exists():
            for rola, etykieta in Rola.choices:
                Post.objects.create(
                    tytul=f"Ogłoszenie dla roli: {etykieta}",
                    tresc=f"Ta treść jest widoczna od roli „{etykieta}” wzwyż.",
                    autor=konta[Rola.ADMINISTRATOR],
                    minimalna_rola=rola,
                )
            Wiadomosc.objects.create(
                nadawca=konta[Rola.KIEROWNIK],
                odbiorca=konta[Rola.PRACOWNIK],
                temat="Poufne: plan zmian",
                tresc="Tej wiadomości nie zobaczy nikt poza nadawcą i odbiorcą.",
            )

        self.stdout.write(self.style.SUCCESS("Gotowe. Konta demo (hasło: %s):" % HASLO_DEMO))
        for login, rola in KONTA:
            self.stdout.write(f"  {login:<10} -> {Rola(rola).label}")
