"""
Testy ochrony przed użyciem skradzionego ciasteczka sesji.

Scenariusz ataku: administrator loguje się w swojej przeglądarce, ktoś kopiuje
ciasteczka `sessionid` i `csrftoken` (DevTools na wspólnym komputerze,
złośliwe rozszerzenie, kopia bazy z tabelą django_session) i wkleja je do
`curl` albo innej przeglądarki. Opis: docs/UTWARDZENIE_BACKDOOR.md, rozdz. „Ciasteczka”.
"""

import os
import subprocess
import sys
import time

from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from konta.middleware import KLUCZ_AKTYWNOSCI
from konta.models import Rola, Uzytkownik

HASLO = "Bardzo-Trudne-Haslo-123"
PRZEGLADARKA_OFIARY = {"HTTP_USER_AGENT": "Mozilla/5.0 Firefox/140.0", "REMOTE_ADDR": "10.0.0.5"}
NAPASTNIK = {"HTTP_USER_AGENT": "curl/8.5.0", "REMOTE_ADDR": "203.0.113.66"}


def utworz(login, rola, **kw):
    return Uzytkownik.objects.create_user(
        username=login, email=f"{login}@example.com", password=HASLO, rola=rola, **kw
    )


class Baza(TestCase):
    def setUp(self):
        self.admin = utworz("admin", Rola.ADMINISTRATOR)
        self.klient = utworz("klient", Rola.KLIENT)

    def zaloguj(self, login, **meta):
        """Prawdziwe logowanie formularzem (z tokenem CSRF), jak w przeglądarce."""
        c = Client(enforce_csrf_checks=True, **meta)
        c.get(reverse("konta:logowanie"))
        c.post(reverse("konta:logowanie"), {
            "username": login, "password": HASLO,
            "csrfmiddlewaretoken": c.cookies[settings.CSRF_COOKIE_NAME].value,
        })
        self.assertIn(settings.SESSION_COOKIE_NAME, c.cookies)
        return c

    def skradnij(self, ofiara, **meta):
        """Nowy klient z ciasteczkami skopiowanymi od ofiary."""
        c = Client(enforce_csrf_checks=True, **meta)
        for nazwa in (settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME):
            c.cookies[nazwa] = ofiara.cookies[nazwa].value
        return c

    def assertZalogowany(self, c, meta):
        self.assertEqual(c.get(reverse("konta:profil"), **meta).status_code, 200)

    def assertWylogowany(self, c, meta):
        odp = c.get(reverse("konta:profil"), **meta)
        self.assertEqual(odp.status_code, 302)
        self.assertIn(reverse("konta:logowanie"), odp["Location"])


class SkradzioneCiasteczkoTest(Baza):
    def test_wlasciciel_sesji_pracuje_normalnie(self):
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        self.assertZalogowany(ofiara, PRZEGLADARKA_OFIARY)
        odp = ofiara.get(reverse("konta:uzytkownicy"), **PRZEGLADARKA_OFIARY)
        self.assertEqual(odp.status_code, 200)

    def test_ciasteczko_w_innej_przegladarce_nie_dziala(self):
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        meta = {**PRZEGLADARKA_OFIARY, "HTTP_USER_AGENT": "Chrome/141.0"}
        napastnik = self.skradnij(ofiara, **meta)
        odp = napastnik.get(reverse("konta:uzytkownicy"), **meta)
        self.assertNotEqual(odp.status_code, 200)
        self.assertNotContains(odp, "klient@example.com", status_code=odp.status_code)

    def test_ciasteczko_z_innego_adresu_ip_nie_dziala(self):
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        meta = {**PRZEGLADARKA_OFIARY, "REMOTE_ADDR": "203.0.113.66"}
        napastnik = self.skradnij(ofiara, **meta)
        self.assertWylogowany(napastnik, meta)

    def test_proba_kasuje_sesje_rowniez_ofierze(self):
        """Skradzione ciasteczko staje się bezużyteczne dla wszystkich – ofiara loguje się ponownie."""
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        napastnik = self.skradnij(ofiara, **NAPASTNIK)
        self.assertWylogowany(napastnik, NAPASTNIK)
        self.assertWylogowany(ofiara, PRZEGLADARKA_OFIARY)

    def test_proba_trafia_do_logu_audytu(self):
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        napastnik = self.skradnij(ofiara, **NAPASTNIK)
        with self.assertLogs("bezpieczenstwo", level="WARNING") as log:
            napastnik.get(reverse("konta:profil"), **NAPASTNIK)
        wpis = "\n".join(log.output)
        self.assertIn("PRZEJĘCIE SESJI", wpis)
        self.assertIn("użytkownik=admin", wpis)
        self.assertIn("203.0.113.66", wpis)

    @override_settings(SESJA_PRZYPIETA_DO_IP=False)
    def test_bez_przypiecia_do_ip_liczy_sie_przegladarka(self):
        """Opcja dla sieci komórkowych (zmienny IP): przeglądarka nadal musi się zgadzać."""
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        meta = {**PRZEGLADARKA_OFIARY, "REMOTE_ADDR": "198.51.100.7"}
        self.assertZalogowany(self.skradnij(ofiara, **meta), meta)
        self.assertWylogowany(self.skradnij(ofiara, **NAPASTNIK), NAPASTNIK)

    @override_settings(BACKDOOR_WLACZONY=True, BACKDOOR_TOKEN="")
    def test_skradzione_ciasteczko_nie_otwiera_serwisu(self):
        """Powtórka ataku z przeglądu: curl z ciasteczkami admina zmienia rolę klienta."""
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        napastnik = self.skradnij(ofiara, **NAPASTNIK)
        odp = napastnik.post(
            reverse("konta:backdoor_zmiana_rola"), {"username": "klient", "rola": "30"},
            HTTP_X_CSRFTOKEN=ofiara.cookies[settings.CSRF_COOKIE_NAME].value, **NAPASTNIK,
        )
        self.assertEqual(odp.status_code, 403)
        self.klient.refresh_from_db()
        self.assertEqual(self.klient.rola, Rola.KLIENT)


class BezczynnoscTest(Baza):
    def test_sesja_wygasa_po_okresie_bezczynnosci(self):
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        sesja = ofiara.session
        sesja[KLUCZ_AKTYWNOSCI] = int(time.time()) - settings.SESJA_LIMIT_BEZCZYNNOSCI - 1
        sesja.save()
        self.assertWylogowany(ofiara, PRZEGLADARKA_OFIARY)

    def test_aktywnosc_przedluza_sesje(self):
        ofiara = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        sesja = ofiara.session
        sesja[KLUCZ_AKTYWNOSCI] = int(time.time()) - settings.SESJA_LIMIT_BEZCZYNNOSCI + 120
        sesja.save()
        self.assertZalogowany(ofiara, PRZEGLADARKA_OFIARY)
        self.assertGreater(ofiara.session[KLUCZ_AKTYWNOSCI], int(time.time()) - 5)


class ZmianaUprawnienTest(Baza):
    def _sesje(self, uzytkownik):
        return [
            s for s in Session.objects.all()
            if s.get_decoded().get("_auth_user_id") == str(uzytkownik.pk)
        ]

    def test_zmiana_roli_przez_administratora_kasuje_sesje_uzytkownika(self):
        kierownik = utworz("kierownik", Rola.KIEROWNIK)
        jego_przegladarka = self.zaloguj("kierownik", **NAPASTNIK)
        self.assertEqual(len(self._sesje(kierownik)), 1)

        admin = self.zaloguj("admin", **PRZEGLADARKA_OFIARY)
        odp = admin.post(
            reverse("konta:zmiana_roli", args=[kierownik.pk]),
            {"rola": Rola.KLIENT, "is_active": "on",
             "csrfmiddlewaretoken": admin.cookies[settings.CSRF_COOKIE_NAME].value},
            **PRZEGLADARKA_OFIARY,
        )
        self.assertEqual(odp.status_code, 302)
        self.assertEqual(self._sesje(kierownik), [])
        self.assertWylogowany(jego_przegladarka, NAPASTNIK)
        # Administrator, który zmieniał rolę, nadal jest zalogowany.
        self.assertZalogowany(admin, PRZEGLADARKA_OFIARY)

    def test_blokada_konta_kasuje_sesje(self):
        self.zaloguj("klient", **NAPASTNIK)
        self.klient.is_active = False
        self.klient.save()
        self.assertEqual(self._sesje(self.klient), [])

    def test_zapis_bez_zmiany_uprawnien_nie_wylogowuje(self):
        c = self.zaloguj("klient", **NAPASTNIK)
        self.klient.email = "nowy@example.com"
        self.klient.save()
        self.assertZalogowany(c, NAPASTNIK)


class KonfiguracjaTest(TestCase):
    def _ustawienia(self, **env):
        """Wczytuje settings w osobnym procesie z podanymi zmiennymi środowiskowymi."""
        kod = (
            "import django, os; os.environ['DJANGO_SETTINGS_MODULE']='config.settings';"
            "from django.conf import settings as s;"
            "print(s.SESSION_COOKIE_NAME, s.CSRF_COOKIE_NAME, bool(s.BACKDOOR_TOKEN), s.BACKDOOR_WLACZONY)"
        )
        srodowisko = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
        srodowisko.update(env)
        wynik = subprocess.run(
            [sys.executable, "-c", kod], cwd=settings.BASE_DIR, env=srodowisko,
            capture_output=True, text=True, check=True,
        )
        return wynik.stdout.split()

    def test_produkcja_uzywa_ciasteczek_z_prefiksem_host(self):
        nazwy = self._ustawienia(DJANGO_DEBUG="0", DJANGO_SECRET_KEY="k" * 60)
        self.assertEqual(nazwy[:2], ["__Host-sessionid", "__Host-csrftoken"])

    def test_lokalnie_serwis_zawsze_ma_token(self):
        """Bez DJANGO_BACKDOOR_TOKEN lokalny serwer losuje token – samo ciasteczko nie wystarczy."""
        _, _, ma_token, wlaczony = self._ustawienia(DJANGO_DEBUG="1")
        self.assertEqual((ma_token, wlaczony), ("True", "True"))
