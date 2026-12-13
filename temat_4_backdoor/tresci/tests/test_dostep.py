"""
Testy ochrony treści – głównie atak IDOR (podmiana ID w adresie URL).

Dla każdego scenariusza sprawdzamy TRZY rzeczy:
  1. status odpowiedzi to 403,
  2. odpowiedź zawiera neutralny komunikat „nie jest przeznaczona dla Ciebie”,
  3. odpowiedź NIE zawiera żadnych danych chronionego obiektu
     (tytułu, treści, autora) – to jest wymóg „nie dawać za dużo danych”.
"""

import json
import re
import uuid

from django.test import TestCase
from django.urls import reverse

from konta.models import Rola, Uzytkownik
from konta.uprawnienia import KOMUNIKAT_BRAK_DOSTEPU
from tresci.models import Post, Wiadomosc

HASLO = "Bardzo-Trudne-Haslo-123"


def utworz(login, rola):
    return Uzytkownik.objects.create_user(
        username=login, email=f"{login}@example.com", password=HASLO, rola=rola
    )


class BazaTestow(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.klient = utworz("klient", Rola.KLIENT)
        cls.pracownik = utworz("pracownik", Rola.PRACOWNIK)
        cls.pracownik2 = utworz("pracownik2", Rola.PRACOWNIK)
        cls.kierownik = utworz("kierownik", Rola.KIEROWNIK)
        cls.admin = utworz("admin", Rola.ADMINISTRATOR)

        cls.post_publiczny = Post.objects.create(
            tytul="Ogłoszenie dla wszystkich", tresc="Treść publiczna", autor=cls.admin,
            minimalna_rola=Rola.KLIENT,
        )
        cls.post_pracownikow = Post.objects.create(
            tytul="Grafik pracowników", tresc="TAJNY-GRAFIK-123", autor=cls.pracownik,
            minimalna_rola=Rola.PRACOWNIK,
        )
        cls.post_kierownikow = Post.objects.create(
            tytul="Budżet działu", tresc="TAJNY-BUDZET-999", autor=cls.kierownik,
            minimalna_rola=Rola.KIEROWNIK,
        )
        cls.wiadomosc = Wiadomosc.objects.create(
            nadawca=cls.kierownik, odbiorca=cls.pracownik,
            temat="Poufny temat", tresc="POUFNA-TRESC-WIADOMOSCI",
        )

    def assertOdmowaBezDanych(self, odp, *zakazane_teksty):
        """Wspólna asercja: 403 + neutralny komunikat + brak chronionych danych."""
        self.assertEqual(odp.status_code, 403)
        self.assertContains(odp, KOMUNIKAT_BRAK_DOSTEPU, status_code=403)
        for tekst in zakazane_teksty:
            self.assertNotContains(odp, tekst, status_code=403)


class PostyOdczytTest(BazaTestow):
    def test_lista_pokazuje_tylko_posty_dla_roli(self):
        self.client.force_login(self.klient)
        odp = self.client.get(reverse("tresci:lista_postow"))
        self.assertContains(odp, "Ogłoszenie dla wszystkich")
        self.assertNotContains(odp, "Grafik pracowników")
        self.assertNotContains(odp, "Budżet działu")

    def test_kierownik_widzi_posty_nizszych_rol(self):
        self.client.force_login(self.kierownik)
        odp = self.client.get(reverse("tresci:lista_postow"))
        for tytul in ("Ogłoszenie dla wszystkich", "Grafik pracowników", "Budżet działu"):
            self.assertContains(odp, tytul)

    def test_idor_klient_wpisuje_id_posta_pracownikow(self):
        """Klient zna/zgadł UUID posta dla pracowników i wpisuje go w adres."""
        self.client.force_login(self.klient)
        odp = self.client.get(reverse("tresci:post_szczegoly", args=[self.post_pracownikow.pk]))
        self.assertOdmowaBezDanych(odp, "Grafik pracowników", "TAJNY-GRAFIK-123", "pracownik")

    def test_nieistniejace_id_daje_identyczna_odpowiedz(self):
        """Nie da się odróżnić „nie istnieje” od „nie dla Ciebie” (anty-enumeracja)."""
        self.client.force_login(self.klient)
        odp_cudzy = self.client.get(reverse("tresci:post_szczegoly", args=[self.post_kierownikow.pk]))
        odp_brak = self.client.get(reverse("tresci:post_szczegoly", args=[uuid.uuid4()]))
        self.assertEqual(odp_cudzy.status_code, odp_brak.status_code)
        # Token CSRF (w formularzu wylogowania) jest losowy przy każdym
        # żądaniu – usuwamy go przed porównaniem, reszta musi być identyczna.
        bez_csrf = lambda html: re.sub(rb'name="csrfmiddlewaretoken" value="[^"]+"', b"", html)  # noqa: E731
        self.assertEqual(bez_csrf(odp_cudzy.content), bez_csrf(odp_brak.content))

    def test_proba_dostepu_jest_zapisywana_w_logu_audytu(self):
        self.client.force_login(self.klient)
        with self.assertLogs("bezpieczenstwo", level="WARNING") as logi:
            self.client.get(reverse("tresci:post_szczegoly", args=[self.post_kierownikow.pk]))
        self.assertIn("użytkownik=klient", logi.output[0])
        self.assertIn(str(self.post_kierownikow.pk), logi.output[0])

    def test_liczbowe_id_nie_pasuje_do_adresu(self):
        self.client.force_login(self.admin)
        odp = self.client.get("/posty/1/")
        self.assertEqual(odp.status_code, 404)

    def test_niezalogowany_przekierowany(self):
        odp = self.client.get(reverse("tresci:post_szczegoly", args=[self.post_publiczny.pk]))
        self.assertEqual(odp.status_code, 302)

    def test_zablokowane_konto_traci_dostep(self):
        zablokowany = utworz("zablokowany", Rola.ADMINISTRATOR)
        self.client.force_login(zablokowany)
        zablokowany.is_active = False
        zablokowany.save()
        odp = self.client.get(reverse("tresci:post_szczegoly", args=[self.post_publiczny.pk]))
        # Django wyloguje nieaktywne konto -> przekierowanie na logowanie.
        self.assertIn(odp.status_code, (302, 403))
        self.assertNotContains(odp, "Treść publiczna", status_code=odp.status_code)


class PostyZapisTest(BazaTestow):
    def test_klient_nie_moze_tworzyc_postow(self):
        self.client.force_login(self.klient)
        odp = self.client.post(reverse("tresci:nowy_post"), {"tytul": "x", "tresc": "y", "minimalna_rola": 10})
        self.assertOdmowaBezDanych(odp)
        self.assertFalse(Post.objects.filter(tytul="x").exists())

    def test_autor_ustawiany_przez_serwer(self):
        """Dopisanie autor=<id admina> do formularza nie podszywa się pod admina."""
        self.client.force_login(self.pracownik)
        self.client.post(
            reverse("tresci:nowy_post"),
            {"tytul": "Mój post", "tresc": "abc", "minimalna_rola": Rola.KLIENT, "autor": self.admin.pk},
        )
        self.assertEqual(Post.objects.get(tytul="Mój post").autor, self.pracownik)

    def test_pracownik_nie_ustawi_widocznosci_powyzej_swojej_roli(self):
        self.client.force_login(self.pracownik)
        self.client.post(
            reverse("tresci:nowy_post"),
            {"tytul": "Za wysoko", "tresc": "abc", "minimalna_rola": Rola.ADMINISTRATOR},
        )
        self.assertFalse(Post.objects.filter(tytul="Za wysoko").exists())

    def test_idor_edycja_cudzego_posta_get(self):
        self.client.force_login(self.pracownik2)
        odp = self.client.get(reverse("tresci:post_edycja", args=[self.post_pracownikow.pk]))
        # Formularz edycji wypełniony cudzymi danymi NIE może się pokazać.
        self.assertOdmowaBezDanych(odp, "TAJNY-GRAFIK-123")

    def test_idor_edycja_cudzego_posta_post(self):
        self.client.force_login(self.pracownik2)
        odp = self.client.post(
            reverse("tresci:post_edycja", args=[self.post_pracownikow.pk]),
            {"tytul": "PRZEJĘTE", "tresc": "x", "minimalna_rola": Rola.KLIENT},
        )
        self.assertOdmowaBezDanych(odp)
        self.post_pracownikow.refresh_from_db()
        self.assertEqual(self.post_pracownikow.tytul, "Grafik pracowników")

    def test_idor_usuniecie_cudzego_posta(self):
        self.client.force_login(self.pracownik2)
        odp = self.client.post(reverse("tresci:post_usun", args=[self.post_pracownikow.pk]))
        self.assertOdmowaBezDanych(odp)
        self.assertTrue(Post.objects.filter(pk=self.post_pracownikow.pk).exists())

    def test_autor_edytuje_wlasny_post(self):
        self.client.force_login(self.pracownik)
        self.client.post(
            reverse("tresci:post_edycja", args=[self.post_pracownikow.pk]),
            {"tytul": "Nowy grafik", "tresc": "x", "minimalna_rola": Rola.PRACOWNIK},
        )
        self.post_pracownikow.refresh_from_db()
        self.assertEqual(self.post_pracownikow.tytul, "Nowy grafik")

    def test_administrator_edytuje_kazdy_post(self):
        self.client.force_login(self.admin)
        odp = self.client.get(reverse("tresci:post_edycja", args=[self.post_kierownikow.pk]))
        self.assertEqual(odp.status_code, 200)

    def test_przycisk_edycji_ukryty_dla_nieuprawnionych(self):
        self.client.force_login(self.pracownik2)
        odp = self.client.get(reverse("tresci:post_szczegoly", args=[self.post_pracownikow.pk]))
        self.assertEqual(odp.status_code, 200)
        self.assertNotContains(odp, reverse("tresci:post_edycja", args=[self.post_pracownikow.pk]))


class WiadomosciTest(BazaTestow):
    def test_odbiorca_czyta_i_wiadomosc_oznaczona_jako_przeczytana(self):
        self.client.force_login(self.pracownik)
        odp = self.client.get(reverse("tresci:wiadomosc_szczegoly", args=[self.wiadomosc.pk]))
        self.assertContains(odp, "POUFNA-TRESC-WIADOMOSCI")
        self.wiadomosc.refresh_from_db()
        self.assertTrue(self.wiadomosc.przeczytana)

    def test_nadawca_czyta_wlasna_wyslana(self):
        self.client.force_login(self.kierownik)
        odp = self.client.get(reverse("tresci:wiadomosc_szczegoly", args=[self.wiadomosc.pk]))
        self.assertEqual(odp.status_code, 200)

    def test_idor_osoba_trzecia_nie_czyta_wiadomosci(self):
        self.client.force_login(self.pracownik2)
        odp = self.client.get(reverse("tresci:wiadomosc_szczegoly", args=[self.wiadomosc.pk]))
        self.assertOdmowaBezDanych(odp, "POUFNA-TRESC-WIADOMOSCI", "Poufny temat")

    def test_nawet_administrator_nie_czyta_cudzych_wiadomosci(self):
        self.client.force_login(self.admin)
        odp = self.client.get(reverse("tresci:wiadomosc_szczegoly", args=[self.wiadomosc.pk]))
        self.assertOdmowaBezDanych(odp, "POUFNA-TRESC-WIADOMOSCI")

    def test_skrzynka_pokazuje_tylko_wlasne(self):
        self.client.force_login(self.pracownik2)
        odp = self.client.get(reverse("tresci:odebrane"))
        self.assertNotContains(odp, "Poufny temat")

    def test_wyslanie_wiadomosci_z_podrobionym_nadawca(self):
        """Dopisanie nadawca=<id kierownika> nie zmienia faktycznego nadawcy."""
        self.client.force_login(self.klient)
        self.client.post(
            reverse("tresci:nowa_wiadomosc"),
            {"odbiorca_login": "pracownik", "temat": "Hej", "tresc": "abc", "nadawca": self.kierownik.pk},
        )
        self.assertEqual(Wiadomosc.objects.get(temat="Hej").nadawca, self.klient)

    def test_nie_mozna_wyslac_do_nieistniejacego(self):
        self.client.force_login(self.klient)
        odp = self.client.post(
            reverse("tresci:nowa_wiadomosc"),
            {"odbiorca_login": "nie_ma_takiego", "temat": "X", "tresc": "Y"},
        )
        self.assertEqual(odp.status_code, 200)  # formularz z błędem
        self.assertFalse(Wiadomosc.objects.filter(temat="X").exists())


class PanelKierownikaTest(BazaTestow):
    def test_pracownik_nie_ma_dostepu(self):
        self.client.force_login(self.pracownik)
        self.assertOdmowaBezDanych(self.client.get(reverse("tresci:panel_kierownika")))

    def test_kierownik_ma_dostep(self):
        self.client.force_login(self.kierownik)
        self.assertEqual(self.client.get(reverse("tresci:panel_kierownika")).status_code, 200)


class ApiTest(BazaTestow):
    def test_niezalogowany_dostaje_401_json(self):
        odp = self.client.get(reverse("tresci:api_lista_postow"))
        self.assertEqual(odp.status_code, 401)

    def test_api_zwraca_tylko_dozwolone_pola(self):
        """Minimalizacja danych: brak e-maila, ID autora, roli itp."""
        self.client.force_login(self.kierownik)
        odp = self.client.get(reverse("tresci:api_post_szczegoly", args=[self.post_publiczny.pk]))
        dane = json.loads(odp.content)
        self.assertEqual(set(dane), {"id", "tytul", "autor", "utworzono", "tresc"})
        self.assertNotIn("@", json.dumps(dane))

    def test_api_lista_bez_pelnej_tresci_i_tylko_dla_roli(self):
        self.client.force_login(self.klient)
        dane = json.loads(self.client.get(reverse("tresci:api_lista_postow")).content)
        self.assertEqual([p["tytul"] for p in dane["wyniki"]], ["Ogłoszenie dla wszystkich"])
        self.assertNotIn("tresc", dane["wyniki"][0])

    def test_api_idor(self):
        self.client.force_login(self.klient)
        odp = self.client.get(reverse("tresci:api_post_szczegoly", args=[self.post_kierownikow.pk]))
        self.assertEqual(odp.status_code, 403)
        self.assertEqual(json.loads(odp.content), {"detail": KOMUNIKAT_BRAK_DOSTEPU})
