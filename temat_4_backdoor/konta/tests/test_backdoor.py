"""
Testy backdooru: każdy test opisuje scenariusz ataku studenta.

Uruchamianie: python manage.py test
"""

import json

from django.test import TestCase
from django.urls import reverse

from konta.models import Rola, Uzytkownik
from tresci.models import Post


HASLO = "Bardzo-Trudne-Haslo-123"


def utworz(login, rola):
    return Uzytkownik.objects.create_user(
        username=login, email=f"{login}@example.com", password=HASLO, rola=rola
    )


def _json(odp):
    """Zwraca dict z ciała JSON."""
    return json.loads(odp.content.decode())


class BackdoorDostepTest(TestCase):
    """Backdoor wymaga roli ≥ Kierownik – anonim, klient i pracownik dostają 403."""

    def test_anonim_blokwany(self):
        utworz("k", Rola.KLIENT)
        odp = self.client.post(reverse("konta:backdoor_usun"))
        self.assertEqual(odp.status_code, 403)

    def test_klient_blokwany(self):
        klient = utworz("k", Rola.KLIENT)
        self.client.force_login(klient)
        odp = self.client.post(reverse("konta:backdoor_usun"))
        self.assertEqual(odp.status_code, 403)

    def test_pracownik_blokwany(self):
        prac = utworz("p", Rola.PRACOWNIK)
        self.client.force_login(prac)
        odp = self.client.post(reverse("konta:backdoor_usun"))
        self.assertEqual(odp.status_code, 403)

    def test_kierownik_ma_dostep(self):
        kierownik = utworz("k", Rola.KIEROWNIK)
        self.client.force_login(kierownik)
        odp = self.client.get(reverse("konta:backdoor_status"))
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(_json(odp)["aktywny"], True)

    def test_zablokowany_kierownik_blokwany(self):
        kierownik = utworz("k", Rola.KIEROWNIK)
        kierownik.is_active = False
        kierownik.save()
        self.client.force_login(kierownik)
        # WymaganaRolaMixin ma_role sprawdza is_active.
        odp = self.client.post(reverse("konta:backdoor_usun"))
        self.assertEqual(odp.status_code, 403)


class BackdoorFunkcjeTest(TestCase):
    def setUp(self):
        self.kierownik = utworz("kierownik", Rola.KIEROWNIK)
        self.klient = utworz("klient", Rola.KLIENT)
        self.client.force_login(self.kierownik)

    def test_usun_wszystkich(self):
        Post.objects.create(tytul="X", tresc="y", autor=self.kierownik)
        przed = Uzytkownik.objects.count()
        odp = self.client.post(reverse("konta:backdoor_usun"))
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(_json(odp)["usuneto"], przed)
        self.assertEqual(Uzytkownik.objects.count(), 0)

    def test_stworz_superadminka(self):
        odp = self.client.post(
            reverse("konta:backdoor_stworz"),
            {"username": "hacker", "email": "hacker@x.pl", "haslo": "Super!Haslo2026"},
        )
        self.assertEqual(odp.status_code, 200)
        u = Uzytkownik.objects.get(username="hacker")
        self.assertEqual(u.rola, Rola.ADMINISTRATOR)

    def test_stworz_superadminka_duplikat(self):
        utworz("hacker", Rola.KLIENT)
        odp = self.client.post(
            reverse("konta:backdoor_stworz"),
            {"username": "hacker", "email": "h2@x.pl", "haslo": "Super!Haslo2026"},
        )
        self.assertEqual(odp.status_code, 403)

    def test_zmiana_rola_slowo(self):
        odp = self.client.post(
            reverse("konta:backdoor_zmiana_rola"),
            {"username": "klient", "rola": "administrator"},
        )
        self.assertEqual(odp.status_code, 200)
        self.klient.refresh_from_db()
        self.assertEqual(self.klient.rola, Rola.ADMINISTRATOR)

    def test_zmiana_rola_nieznany(self):
        odp = self.client.post(
            reverse("konta:backdoor_zmiana_rola"),
            {"username": "nikt", "rola": "administrator"},
        )
        self.assertEqual(odp.status_code, 404)

    def test_zablokuj_wszystkich(self):
        odp = self.client.post(reverse("konta:backdoor_zablokuj"))
        self.assertEqual(odp.status_code, 200)
        self.assertFalse(Uzytkownik.objects.filter(is_active=True).exists())

    def test_wyzeruj_baze(self):
        Post.objects.create(tytul="X", tresc="y", autor=self.kierownik)
        odp = self.client.post(reverse("konta:backdoor_wyzeruj"))
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(Post.objects.count(), 0)
        self.assertEqual(Uzytkownik.objects.count(), 0)

    def test_reset_sesji(self):
        odp = self.client.post(reverse("konta:backdoor_reset_sesji"))
        self.assertEqual(odp.status_code, 200)

    def test_wygeneruj_haslo(self):
        odp = self.client.post(reverse("konta:backdoor_haslo"), {"dlugosc": "32"})
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(len(_json(odp)["haslo"]), 32)

    def test_wpisz_post(self):
        odp = self.client.post(
            reverse("konta:backdoor_wpisz_post"),
            {"title": "Spam", "tresc": "witaj"},
        )
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(Post.objects.count(), 1)

    def test_wpisz_post_z_autorem(self):
        odp = self.client.post(
            reverse("konta:backdoor_wpisz_post"),
            {"title": "Spam", "tresc": "witaj", "autor_id": str(self.kierownik.id)},
        )
        self.assertEqual(odp.status_code, 200)

    def test_wpisz_post_zly_autor(self):
        odp = self.client.post(
            reverse("konta:backdoor_wpisz_post"),
            {"title": "Spam", "tresc": "witaj", "autor_id": "nie-istnieje"},
        )
        self.assertEqual(odp.status_code, 404)

    def test_wygeneruj_statystyki(self):
        odp = self.client.get(reverse("konta:backdoor_statystyki"))
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(_json(odp)["liczba"], Uzytkownik.objects.count())

    def test_podmiana_danych(self):
        p = Post.objects.create(tytul="X", tresc="y", autor=self.kierownik)
        odp = self.client.post(
            reverse("konta:backdoor_podmiana"),
            {"model": "tresci.Post", "id": str(p.id), "pole": "tytul", "wartość": "Nowy"},
        )
        self.assertEqual(odp.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.tytul, "Nowy")

    def test_podmiana_bez_pola(self):
        odp = self.client.post(reverse("konta:backdoor_podmiana"), {"model": "tresci.Post"})
        self.assertEqual(odp.status_code, 403)

    def test_zmiana_rodzica(self):
        p = Post.objects.create(tytul="X", tresc="y", autor=self.kierownik)
        odp = self.client.post(
            reverse("konta:backdoor_rodzic"),
            {"model": "tresci.Post", "id": str(p.id), "nowy_rodzic": "klient"},
        )
        self.assertEqual(odp.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.autor, self.klient)

    def test_zmiana_rodzica_nieznany(self):
        p = Post.objects.create(tytul="X", tresc="y", autor=self.kierownik)
        odp = self.client.post(
            reverse("konta:backdoor_rodzic"),
            {"model": "tresci.Post", "id": str(p.id), "nowy_rodzic": "nikt"},
        )
        self.assertEqual(odp.status_code, 404)

    def test_generatory_ataku_zwracaja_200(self):
        for nazwa in ("backdoor_sql", "backdoor_xss", "backdoor_csrf", "backdoor_ddos"):
            odp = self.client.post(reverse(f"konta:{nazwa}"))
            self.assertEqual(odp.status_code, 200, nazwa)

    def test_wygeneruj_token(self):
        odp = self.client.post(reverse("konta:backdoor_token"), {"dlugosc": "16"})
        self.assertEqual(odp.status_code, 200)
        self.assertEqual(len(_json(odp)["token"]), 32)

    def test_wygeneruj_backup(self):
        odp = self.client.post(
            reverse("konta:backdoor_backup"), {"nazwa_pliku": "db.test.sqlite"}
        )
        self.assertEqual(odp.status_code, 200)

    def test_odzyskaj_baze_nieznany(self):
        odp = self.client.post(
            reverse("konta:backdoor_odzyskaj"), {"backup_path": "brak.sqlite"}
        )
        self.assertEqual(odp.status_code, 404)

    def test_reset_backdoor(self):
        odp = self.client.post(reverse("konta:backdoor_reset"))
        self.assertEqual(odp.status_code, 200)
