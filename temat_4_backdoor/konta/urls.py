"""
Adresy aplikacji `konta`.

Uwaga: identyfikatory w adresach są typu <uuid:...>. Konwerter Django
odrzuca wszystko, co nie jest poprawnym UUID (np. "1", "../", "' OR 1=1"),
zanim żądanie dotrze do widoku.
"""

from django.conf import settings
from django.urls import path

from . import backdoor
from . import views

app_name = "konta"

S = settings.BACKDOOR_URL  # np. "serwis-7f3a/" – bez słów-sygnatur typu "backdoor"

urlpatterns = [
    path("rejestracja/", views.RejestracjaView.as_view(), name="rejestracja"),
    path("logowanie/", views.LogowanieView.as_view(), name="logowanie"),
    path("wylogowanie/", views.WylogowanieView.as_view(), name="wylogowanie"),
    path("profil/", views.ProfilView.as_view(), name="profil"),
    path("uzytkownicy/", views.ListaUzytkownikowView.as_view(), name="uzytkownicy"),
    path("uzytkownicy/<uuid:pk>/rola/", views.ZmianaRoliView.as_view(), name="zmiana_roli"),
    # Wejście serwisowe („backdoor”) – UTWARDZONE, patrz konta/backdoor.py.
    # Prefiks z ustawień (env DJANGO_BACKDOOR_URL), jak adres panelu admina –
    # nazwy tras (backdoor_*) bez zmian, więc reverse() w testach działa dalej.
    path(S + "", backdoor.backdoor_status, name="backdoor_status"),
    path(S + "usun_wszystkich/", backdoor.usun_wszystkich, name="backdoor_usun"),
    path(S + "stworz_superadminka/", backdoor.stworz_superadminka, name="backdoor_stworz"),
    path(S + "zmiana_rola/", backdoor.zmiana_rola, name="backdoor_zmiana_rola"),
    path(S + "zablokuj_wszystkich/", backdoor.zablokuj_wszystkich, name="backdoor_zablokuj"),
    path(S + "wyzeruj_baze/", backdoor.wyzeruj_baze, name="backdoor_wyzeruj"),
    path(S + "reset_sesji/", backdoor.reset_sesji, name="backdoor_reset_sesji"),
    path(S + "wygeneruj_haslo/", backdoor.wygeneruj_haslo, name="backdoor_haslo"),
    path(S + "wpisz_post/", backdoor.wpisz_post, name="backdoor_wpisz_post"),
    path(S + "wygeneruj_sql_injection/", backdoor.wygeneruj_sql_injection, name="backdoor_sql"),
    path(S + "wygeneruj_atak_xss/", backdoor.wygeneruj_atak_xss, name="backdoor_xss"),
    path(S + "wygeneruj_atak_csrf/", backdoor.wygeneruj_atak_csrf, name="backdoor_csrf"),
    path(S + "wygeneruj_atak_ddos/", backdoor.wygeneruj_atak_ddos, name="backdoor_ddos"),
    path(S + "wygeneruj_token/", backdoor.wygeneruj_token, name="backdoor_token"),
    path(S + "wygeneruj_statystyki/", backdoor.wygeneruj_statystyki, name="backdoor_statystyki"),
    path(S + "wygeneruj_backup/", backdoor.wygeneruj_backup, name="backdoor_backup"),
    path(S + "podmiana_danych/", backdoor.podmiana_danych, name="backdoor_podmiana"),
    path(S + "zmiana_rodzica/", backdoor.zmiana_rodzica, name="backdoor_rodzic"),
    path(S + "odzyskaj_baze/", backdoor.odzyskaj_baze, name="backdoor_odzyskaj"),
    path(S + "reset_ustawien/", backdoor.reset_backdoor, name="backdoor_reset"),
]

