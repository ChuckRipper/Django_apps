"""
Testy UTWARDZENIA wejścia serwisowego („backdoor”).

`test_backdoor.py` (od prowadzącego) sprawdza, że funkcje serwisowe DZIAŁAJĄ
dla uprawnionego kierownika. Ten plik sprawdza, że NIE DA SIĘ ich nadużyć:
każdy test to jeden wektor ataku z `backdoor_instrukcja.md` lub obejście
pierwotnej ochrony. Opis: docs/UTWARDZENIE_BACKDOOR.md.
"""

import json
from pathlib import Path

from django.conf import settings
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from konta.models import Rola, Uzytkownik
from konta.uprawnienia import KOMUNIKAT_BRAK_DOSTEPU
from tresci.models import Post

HASLO = "Bardzo-Trudne-Haslo-123"
ADRESY_ZAPISU = [
    "backdoor_usun", "backdoor_stworz", "backdoor_zmiana_rola", "backdoor_zablokuj",
    "backdoor_wyzeruj", "backdoor_reset_sesji", "backdoor_haslo", "backdoor_wpisz_post",
    "backdoor_sql", "backdoor_xss", "backdoor_csrf", "backdoor_ddos", "backdoor_token",
    "backdoor_backup", "backdoor_podmiana", "backdoor_rodzic", "backdoor_odzyskaj",
    "backdoor_reset",
]
WSZYSTKIE = ["backdoor_status", "backdoor_statystyki", *ADRESY_ZAPISU]


def utworz(login, rola, **kw):
    return Uzytkownik.objects.create_user(
        username=login, email=f"{login}@example.com", password=HASLO, rola=rola, **kw
    )


def _json(odp):
    return json.loads(odp.content.decode())


class Baza(TestCase):
    def setUp(self):
        self.kierownik = utworz("kierownik", Rola.KIEROWNIK)
        self.klient = utworz("klient", Rola.KLIENT)
        self.admin = utworz("admin", Rola.ADMINISTRATOR)
        self.client.force_login(self.kierownik)

    def post(self, nazwa, dane=None, **kw):
        return self.client.post(reverse(f"konta:{nazwa}"), dane or {}, **kw)


# --- Warstwa 0: wyłącznik i adres ---------------------------------------------

class WylacznikTest(Baza):
    @override_settings(BACKDOOR_WLACZONY=False)
    def test_wylaczony_serwis_to_404_dla_kazdego_adresu(self):
        for nazwa in WSZYSTKIE:
            with self.subTest(nazwa):
                self.assertEqual(self.post(nazwa).status_code, 404)
        self.assertTrue(Uzytkownik.objects.exists())

    def test_adresy_nie_zdradzaja_przeznaczenia(self):
        for nazwa in WSZYSTKIE:
            self.assertNotIn("backdoor", reverse(f"konta:{nazwa}"))


# --- Warstwa 1: tożsamość, neutralna odmowa ----------------------------------

class OdmowaNeutralnaTest(Baza):
    def test_anonim_i_klient_dostaja_ten_sam_neutralny_komunikat(self):
        for kto in (None, self.klient):
            self.client.logout()
            if kto:
                self.client.force_login(kto)
            for nazwa in WSZYSTKIE:
                with self.subTest(kto=kto, nazwa=nazwa):
                    odp = self.post(nazwa)
                    self.assertEqual(odp.status_code, 403)
                    self.assertEqual(_json(odp), {"komunikat": KOMUNIKAT_BRAK_DOSTEPU})
        self.assertEqual(Uzytkownik.objects.count(), 3)

    def test_odmowa_trafia_do_logu_audytu(self):
        self.client.logout()
        with self.assertLogs("bezpieczenstwo", "WARNING") as logi:
            self.post("backdoor_usun")
        self.assertIn("ODMOWA DOSTĘPU", logi.output[0])


# --- Warstwy 2–3: metoda HTTP i CSRF -----------------------------------------

class MetodaICsrfTest(Baza):
    def test_get_nie_wykonuje_operacji_zmieniajacych(self):
        """<img src=".../usun_wszystkich/"> na obcej stronie nic nie zrobi."""
        for nazwa in ADRESY_ZAPISU:
            with self.subTest(nazwa):
                odp = self.client.get(reverse(f"konta:{nazwa}"))
                self.assertEqual(odp.status_code, 405)
        self.assertEqual(Uzytkownik.objects.count(), 3)

    def test_post_bez_tokena_csrf_odrzucony(self):
        """Atak cross-site: zalogowany kierownik + formularz z obcej domeny."""
        przegladarka = Client(enforce_csrf_checks=True)
        przegladarka.force_login(self.kierownik)
        for nazwa in ADRESY_ZAPISU:
            with self.subTest(nazwa):
                odp = przegladarka.post(reverse(f"konta:{nazwa}"))
                self.assertEqual(odp.status_code, 403)
        self.assertEqual(Uzytkownik.objects.count(), 3)

    def test_zaden_widok_nie_jest_csrf_exempt(self):
        from konta import backdoor
        for nazwa in dir(backdoor):
            obiekt = getattr(backdoor, nazwa)
            self.assertFalse(getattr(obiekt, "csrf_exempt", False), nazwa)


# --- Warstwa 4: drugi czynnik ------------------------------------------------

@override_settings(BACKDOOR_TOKEN="t" * 40)
class TokenTest(Baza):
    def test_bez_naglowka_odmowa(self):
        self.assertEqual(self.post("backdoor_usun").status_code, 403)
        self.assertEqual(Uzytkownik.objects.count(), 3)

    def test_zly_naglowek_odmowa(self):
        odp = self.post("backdoor_usun", HTTP_X_BACKDOOR_TOKEN="zly")
        self.assertEqual(odp.status_code, 403)

    def test_poprawny_naglowek_przechodzi(self):
        odp = self.post("backdoor_haslo", HTTP_X_BACKDOOR_TOKEN="t" * 40)
        self.assertEqual(odp.status_code, 200)


# --- Warstwa 5: limit wywołań ------------------------------------------------

@override_settings(BACKDOOR_LIMIT_NA_MINUTE=3)
class LimitTest(Baza):
    def test_po_przekroczeniu_limitu_429(self):
        kody = [self.post("backdoor_haslo").status_code for _ in range(5)]
        self.assertEqual(kody[:3], [200, 200, 200])
        self.assertEqual(kody[3:], [429, 429])


# --- Eskalacja uprawnień i konta ---------------------------------------------

class KontaTest(Baza):
    def test_kierownik_nie_zmieni_roli_administratora(self):
        odp = self.post("backdoor_zmiana_rola", {"username": "admin", "rola": "klient"})
        self.assertEqual(odp.status_code, 404)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rola, Rola.ADMINISTRATOR)

    def test_kierownik_nie_zmieni_wlasnej_roli(self):
        odp = self.post("backdoor_zmiana_rola", {"username": "kierownik", "rola": "administrator"})
        self.assertEqual(odp.status_code, 404)
        self.kierownik.refresh_from_db()
        self.assertEqual(self.kierownik.rola, Rola.KIEROWNIK)

    def test_odmowa_wyglada_jak_nieistniejace_konto(self):
        a = self.post("backdoor_zmiana_rola", {"username": "admin", "rola": "klient"})
        b = self.post("backdoor_zmiana_rola", {"username": "nikt", "rola": "klient"})
        self.assertEqual((a.status_code, a.content), (b.status_code, b.content))

    def test_nowe_konto_slabe_haslo_odrzucone(self):
        odp = self.post("backdoor_stworz", {"username": "h", "password": "haslo123"})
        self.assertEqual(odp.status_code, 400)
        self.assertFalse(Uzytkownik.objects.filter(username="h").exists())

    def test_nowe_konto_bez_flag_django_i_bez_hasla_w_odpowiedzi(self):
        odp = self.post("backdoor_stworz", {"username": "h", "haslo": "Inne!Haslo-2026x"})
        self.assertEqual(odp.status_code, 200)
        self.assertNotIn("Inne!Haslo-2026x", odp.content.decode())
        u = Uzytkownik.objects.get(username="h")
        self.assertFalse(u.is_staff or u.is_superuser)

    def test_nieznana_rola_odrzucona(self):
        odp = self.post("backdoor_stworz", {"username": "h", "haslo": "Inne!Haslo-2026x", "rola": "999"})
        self.assertEqual(odp.status_code, 400)

    def test_statystyki_bez_emaili_i_hashy(self):
        tresc = self.client.get(reverse("konta:backdoor_statystyki")).content.decode()
        self.assertNotIn("@example.com", tresc)
        self.assertNotIn("pbkdf2", tresc)
        self.assertNotIn("argon2", tresc)


# --- Podmiana pól / właściciela (mass assignment + IDOR) ----------------------

class PodmianaTest(Baza):
    def setUp(self):
        super().setUp()
        self.moj = Post.objects.create(tytul="Mój", tresc="x", autor=self.kierownik)
        self.cudzy = Post.objects.create(tytul="Admina", tresc="x", autor=self.admin)

    def test_konta_sa_poza_zasiegiem_podmiany(self):
        for pole, wartosc in (("rola", "40"), ("is_superuser", "True"), ("password", "x")):
            odp = self.post("backdoor_podmiana", {
                "model": "konta.Uzytkownik", "id": str(self.klient.pk), "pole": pole, "wartość": wartosc,
            })
            self.assertEqual(odp.status_code, 403, pole)
        self.klient.refresh_from_db()
        self.assertEqual(self.klient.rola, Rola.KLIENT)
        self.assertFalse(self.klient.is_superuser)

    def test_pola_wlasciciela_i_id_zabronione(self):
        for pole in ("autor", "id", "utworzono"):
            odp = self.post("backdoor_podmiana", {
                "model": "tresci.Post", "id": str(self.moj.pk), "pole": pole, "wartość": "x",
            })
            self.assertEqual(odp.status_code, 403, pole)

    def test_cudzy_obiekt_wyglada_jak_nieistniejacy(self):
        odp = self.post("backdoor_podmiana", {
            "model": "tresci.Post", "id": str(self.cudzy.pk), "pole": "tytul", "wartość": "Przejęty",
        })
        self.assertEqual(odp.status_code, 404)
        self.cudzy.refresh_from_db()
        self.assertEqual(self.cudzy.tytul, "Admina")

    def test_walidacja_modelu_obowiazuje(self):
        odp = self.post("backdoor_podmiana", {
            "model": "tresci.Post", "id": str(self.moj.pk), "pole": "tytul", "wartość": "x" * 500,
        })
        self.assertEqual(odp.status_code, 400)

    def test_przejecie_cudzego_posta_niemozliwe(self):
        odp = self.post("backdoor_rodzic", {
            "model": "tresci.Post", "id": str(self.cudzy.pk), "nowy_rodzic": "kierownik",
        })
        self.assertEqual(odp.status_code, 404)
        self.cudzy.refresh_from_db()
        self.assertEqual(self.cudzy.autor, self.admin)

    def test_zmiana_wlasciciela_w_kontach_zabroniona(self):
        odp = self.post("backdoor_rodzic", {
            "model": "konta.Uzytkownik", "id": str(self.klient.pk), "nowy_rodzic": "kierownik",
        })
        self.assertEqual(odp.status_code, 403)

    def test_post_zawsze_z_autorem_wywolujacym(self):
        odp = self.post("backdoor_wpisz_post", {"title": "S", "tresc": "t", "autor_id": str(self.admin.pk)})
        self.assertEqual(odp.status_code, 404)
        self.post("backdoor_wpisz_post", {"title": "S2", "tresc": "t"})
        self.assertEqual(Post.objects.get(tytul="S2").autor, self.kierownik)


# --- Pliki: path traversal i przywracanie ------------------------------------

class PlikiTest(Baza):
    def katalog(self):
        return Path(settings.BACKDOOR_KATALOG_KOPII).resolve()

    def test_traversal_i_sciezki_bezwzgledne_laduja_w_katalogu_kopii(self):
        for nazwa in ("../../zly.sqlite", "/tmp/zly2.sqlite", "..\\..\\zly3.sqlite"):
            with self.subTest(nazwa):
                odp = self.post("backdoor_backup", {"nazwa_pliku": nazwa})
                self.assertEqual(odp.status_code, 200)
                plik = _json(odp)["plik"]
                self.assertTrue((self.katalog() / plik).is_file())
                self.assertNotIn("/", plik)
        self.assertFalse(Path(settings.BASE_DIR).parent.joinpath("zly.sqlite").exists())

    def test_niedozwolone_rozszerzenie_i_znaki(self):
        for nazwa in ("settings.py", "x.sqlite;rm", ".sqlite", "a b.sqlite"):
            odp = self.post("backdoor_backup", {"nazwa_pliku": nazwa})
            self.assertEqual(odp.status_code, 400, nazwa)

    def test_przywracanie_tylko_z_pliku_sqlite(self):
        falszywy = self.katalog() / "falszywy.sqlite"
        falszywy.write_bytes(b"to nie jest baza")
        try:
            odp = self.post("backdoor_odzyskaj", {"backup_path": "falszywy.sqlite"})
            self.assertEqual(odp.status_code, 400)
        finally:
            falszywy.unlink()

    def test_przywracanie_spoza_katalogu_kopii_niemozliwe(self):
        odp = self.post("backdoor_odzyskaj", {"backup_path": "/etc/passwd"})
        self.assertEqual(odp.status_code, 404)

    def test_operacja_niszczaca_robi_automatyczna_kopie(self):
        odp = self.post("backdoor_usun")
        self.assertEqual(odp.status_code, 200)
        kopia = _json(odp)["kopia"]
        self.assertTrue((self.katalog() / kopia).is_file())


# --- Brak odbijania danych (reflected XSS) i wycieków błędów ------------------

class OdpowiedziTest(Baza):
    def test_generatory_nie_odbijaja_danych_klienta(self):
        ladunek = "<script>alert(document.cookie)</script>"
        for nazwa in ("backdoor_sql", "backdoor_xss", "backdoor_csrf", "backdoor_ddos"):
            odp = self.post(nazwa, {"wartość": ladunek, "pole": ladunek, "model": ladunek})
            self.assertNotIn(ladunek, odp.content.decode(), nazwa)
            self.assertEqual(odp["Content-Type"], "application/json; charset=utf-8")

    def test_odpowiedzi_serwisu_nie_sa_cachowane(self):
        self.assertIn("no-store", self.post("backdoor_haslo")["Cache-Control"])

    def test_kazde_uzycie_jest_logowane(self):
        with self.assertLogs("bezpieczenstwo", "INFO") as logi:
            self.post("backdoor_haslo")
        self.assertTrue(any("funkcja=wygeneruj_haslo" in w for w in logi.output))


# --- Wylogowanie na wspólnym komputerze ---------------------------------------

class WylogowanieTest(TestCase):
    def test_wylogowanie_czysci_dane_witryny(self):
        u = utworz("ktos", Rola.KLIENT)
        self.client.force_login(u)
        odp = self.client.post(reverse("konta:wylogowanie"))
        self.assertIn('"cache"', odp["Clear-Site-Data"])
        self.assertIn("no-store", odp["Cache-Control"])
