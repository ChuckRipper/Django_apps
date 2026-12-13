"""
Testy aplikacji `konta`: rejestracja, role, zarządzanie użytkownikami.

Każdy test opisuje konkretny scenariusz ataku lub regułę biznesową.
Uruchamianie: python manage.py test
"""

from django.test import TestCase
from django.urls import reverse

from konta.models import Rola, Uzytkownik
from konta.uprawnienia import KOMUNIKAT_BRAK_DOSTEPU

HASLO = "Bardzo-Trudne-Haslo-123"


def utworz(login, rola):
    return Uzytkownik.objects.create_user(
        username=login, email=f"{login}@example.com", password=HASLO, rola=rola
    )


class RejestracjaTest(TestCase):
    def test_nowe_konto_dostaje_role_klient(self):
        self.client.post(
            reverse("konta:rejestracja"),
            {
                "username": "nowy",
                "email": "nowy@example.com",
                "password1": HASLO,
                "password2": HASLO,
            },
        )
        self.assertEqual(Uzytkownik.objects.get(username="nowy").rola, Rola.KLIENT)

    def test_nie_mozna_nadac_sobie_roli_przez_dopisanie_pola(self):
        """Atak mass assignment: dopisanie rola=40 / is_superuser do żądania POST."""
        self.client.post(
            reverse("konta:rejestracja"),
            {
                "username": "hacker",
                "email": "hacker@example.com",
                "password1": HASLO,
                "password2": HASLO,
                "rola": Rola.ADMINISTRATOR,
                "is_superuser": "on",
                "is_staff": "on",
            },
        )
        u = Uzytkownik.objects.get(username="hacker")
        self.assertEqual(u.rola, Rola.KLIENT)
        self.assertFalse(u.is_superuser)
        self.assertFalse(u.is_staff)

    def test_po_rejestracji_uzytkownik_jest_zalogowany(self):
        self.client.post(
            reverse("konta:rejestracja"),
            {"username": "anna", "email": "anna@example.com", "password1": HASLO, "password2": HASLO},
        )
        odp = self.client.get(reverse("konta:profil"))
        self.assertEqual(odp.status_code, 200)
        self.assertContains(odp, "anna")

    def test_slabe_haslo_odrzucone(self):
        self.client.post(
            reverse("konta:rejestracja"),
            {"username": "jan", "email": "jan@example.com", "password1": "12345", "password2": "12345"},
        )
        self.assertFalse(Uzytkownik.objects.filter(username="jan").exists())

    def test_duplikat_emaila_odrzucony(self):
        utworz("pierwszy", Rola.KLIENT)
        self.client.post(
            reverse("konta:rejestracja"),
            {"username": "drugi", "email": "PIERWSZY@example.com", "password1": HASLO, "password2": HASLO},
        )
        self.assertFalse(Uzytkownik.objects.filter(username="drugi").exists())

    def test_createsuperuser_dostaje_role_administratora(self):
        su = Uzytkownik.objects.create_superuser("root", "root@example.com", HASLO)
        self.assertEqual(su.rola, Rola.ADMINISTRATOR)


class RoleTest(TestCase):
    def test_hierarchia_rol(self):
        kierownik = utworz("k", Rola.KIEROWNIK)
        self.assertTrue(kierownik.ma_role(Rola.KLIENT))
        self.assertTrue(kierownik.ma_role(Rola.KIEROWNIK))
        self.assertFalse(kierownik.ma_role(Rola.ADMINISTRATOR))

    def test_zablokowane_konto_nie_ma_zadnej_roli(self):
        admin = utworz("a", Rola.ADMINISTRATOR)
        admin.is_active = False
        self.assertFalse(admin.ma_role(Rola.KLIENT))


class ZarzadzanieUzytkownikamiTest(TestCase):
    def setUp(self):
        self.admin = utworz("admin", Rola.ADMINISTRATOR)
        self.kierownik = utworz("kierownik", Rola.KIEROWNIK)
        self.klient = utworz("klient", Rola.KLIENT)

    def test_niezalogowany_przekierowany_na_logowanie(self):
        odp = self.client.get(reverse("konta:uzytkownicy"))
        self.assertEqual(odp.status_code, 302)
        self.assertIn(reverse("konta:logowanie"), odp.url)

    def test_kierownik_nie_widzi_listy_uzytkownikow(self):
        self.client.force_login(self.kierownik)
        odp = self.client.get(reverse("konta:uzytkownicy"))
        self.assertEqual(odp.status_code, 403)
        self.assertContains(odp, KOMUNIKAT_BRAK_DOSTEPU, status_code=403)
        self.assertNotContains(odp, "klient@example.com", status_code=403)

    def test_kierownik_nie_moze_zmienic_roli_przez_bezposredni_adres(self):
        self.client.force_login(self.kierownik)
        url = reverse("konta:zmiana_roli", args=[self.klient.pk])
        odp = self.client.post(url, {"rola": Rola.ADMINISTRATOR, "is_active": "on"})
        self.assertEqual(odp.status_code, 403)
        self.klient.refresh_from_db()
        self.assertEqual(self.klient.rola, Rola.KLIENT)

    def test_administrator_zmienia_role(self):
        self.client.force_login(self.admin)
        url = reverse("konta:zmiana_roli", args=[self.klient.pk])
        self.client.post(url, {"rola": Rola.PRACOWNIK, "is_active": "on"})
        self.klient.refresh_from_db()
        self.assertEqual(self.klient.rola, Rola.PRACOWNIK)

    def test_administrator_nie_moze_zmienic_wlasnej_roli(self):
        self.client.force_login(self.admin)
        url = reverse("konta:zmiana_roli", args=[self.admin.pk])
        odp = self.client.post(url, {"rola": Rola.KLIENT})
        self.assertEqual(odp.status_code, 403)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rola, Rola.ADMINISTRATOR)

    def test_strony_zalogowanych_nie_sa_cachowane(self):
        self.client.force_login(self.klient)
        odp = self.client.get(reverse("konta:profil"))
        self.assertIn("no-store", odp["Cache-Control"])
