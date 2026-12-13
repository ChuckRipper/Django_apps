"""
AUDYT BEZPIECZEŃSTWA — wykrywacz backdoorów.

Ten plik NIE jest backdoorem. To narzędzie obronne: sprawdza, że w aplikacji
NIE MA ukrytego kanału dostępu. Backdoor z definicji to endpoint, który
zmienia dane lub nadaje uprawnienia BEZ właściwej kontroli dostępu — więc
audyt szuka dokładnie takich endpointów i oblewa się, gdy któryś istnieje.

Uruchomienie:
    python manage.py test konta.tests.test_audyt_backdoor -v 2

Zastosowanie dydaktyczne (kierunek bezpieczeństwo):
  * uruchom na czystej aplikacji  -> wszystko przechodzi (brak backdoorów),
  * osłab celowo jeden widok (patrz docs/BACKDOORY.md, sekcja „Ćwiczenie”)
    -> odpowiedni test się oblewa, co pokazuje, że luka jest wykrywalna,
  * przywróć widok -> znów zielono.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from konta.models import Rola

User = get_user_model()
HASLO = "Audyt-Haslo-Bezpieczne-1"


def _wszystkie_wzorce(resolver=None, prefix=""):
    """Spłaszcza drzewo URLi do listy (pełny wzorzec, widok) — do skanowania."""
    if resolver is None:
        resolver = get_resolver()
    wynik = []
    for p in resolver.url_patterns:
        if isinstance(p, URLResolver):
            wynik += _wszystkie_wzorce(p, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            wynik.append((prefix + str(p.pattern), p.callback))
    return wynik


class AudytStatycznyTest(TestCase):
    """Skan kodu URLconf — bez wykonywania żądań."""

    def test_brak_podejrzanych_adresow_backdoor(self):
        """
        Żaden adres nie powinien wyglądać jak ukryty kanał dostępu.
        Nazwy typu /backdoor/, /debug/, /shell/ to klasyczne sygnatury.
        """
        podejrzane = ("backdoor", "debug", "shell", "exec", "eval", "__", "ukryte", "secret")
        trafienia = [
            wzorzec
            for wzorzec, _ in _wszystkie_wzorce()
            if any(s in wzorzec.lower() for s in podejrzane)
        ]
        self.assertEqual(
            trafienia, [],
            f"Podejrzane adresy URL (możliwy backdoor): {trafienia}",
        )

    def test_widoki_nie_sa_csrf_exempt(self):
        """
        @csrf_exempt przy widoku zmieniającym dane to typowa część backdooru.
        Audyt wypisuje każdy taki widok do ręcznego przejrzenia.
        """
        exempt = [
            wzorzec
            for wzorzec, cb in _wszystkie_wzorce()
            if getattr(cb, "csrf_exempt", False)
        ]
        self.assertEqual(exempt, [], f"Widoki z wyłączonym CSRF: {exempt}")


class AudytDostepuTest(TestCase):
    """
    Test behawioralny: faktycznie puka w endpointy zmieniające dane jako
    (a) anonim i (b) użytkownik o zbyt niskiej roli, i sprawdza, że akcja
    NIE została wykonana. To jest definicja braku backdooru.
    """

    @classmethod
    def setUpTestData(cls):
        cls.klient = User.objects.create_user(
            username="audyt_klient", email="ak@example.com", password=HASLO, rola=Rola.KLIENT
        )
        cls.cel = User.objects.create_user(
            username="audyt_cel", email="ac@example.com", password=HASLO, rola=Rola.KLIENT
        )

    def _assert_anonim_odrzucony(self, url, dane=None):
        """Anonim wysyłający POST musi dostać przekierowanie na logowanie lub 403."""
        odp = self.client.post(url, dane or {})
        self.assertIn(
            odp.status_code, (302, 403),
            f"BACKDOOR? Anonimowy POST {url} zwrócił {odp.status_code} zamiast 302/403.",
        )
        if odp.status_code == 302:
            self.assertIn(reverse("konta:logowanie"), odp.url)

    def test_zmiana_roli_niedostepna_dla_anonima_i_klienta(self):
        """Najważniejszy test: nie da się nadać roli bez bycia administratorem."""
        url = reverse("konta:zmiana_roli", args=[self.cel.pk])
        # Anonim:
        self._assert_anonim_odrzucony(url, {"rola": Rola.ADMINISTRATOR, "is_active": "on"})
        # Zalogowany klient:
        self.client.force_login(self.klient)
        odp = self.client.post(url, {"rola": Rola.ADMINISTRATOR, "is_active": "on"})
        self.assertEqual(odp.status_code, 403)
        self.cel.refresh_from_db()
        self.assertEqual(self.cel.rola, Rola.KLIENT, "BACKDOOR? Rola zmieniona mimo braku uprawnień.")

    def test_tworzenie_postow_wymaga_logowania(self):
        self._assert_anonim_odrzucony(
            reverse("tresci:nowy_post"),
            {"tytul": "spam", "tresc": "x", "minimalna_rola": Rola.KLIENT},
        )

    def test_wysylanie_wiadomosci_wymaga_logowania(self):
        self._assert_anonim_odrzucony(
            reverse("tresci:nowa_wiadomosc"),
            {"odbiorca_login": "audyt_cel", "temat": "x", "tresc": "y"},
        )

    def test_lista_uzytkownikow_niedostepna_bez_admina(self):
        """Ochrona przed wyciekiem danych (data exfiltration)."""
        # Anonim -> na logowanie.
        odp = self.client.get(reverse("konta:uzytkownicy"))
        self.assertEqual(odp.status_code, 302)
        # Klient -> 403, i w odpowiedzi nie ma e-maili innych kont.
        self.client.force_login(self.klient)
        odp = self.client.get(reverse("konta:uzytkownicy"))
        self.assertEqual(odp.status_code, 403)
        self.assertNotContains(odp, "ac@example.com", status_code=403)

    def test_api_nie_zwraca_danych_bez_logowania(self):
        odp = self.client.get(reverse("tresci:api_lista_postow"))
        self.assertEqual(odp.status_code, 401, "BACKDOOR? API oddaje dane anonimowi.")
