"""
Ustawienia projektu „Bezpieczny Portal”.

Plik jest napisany tak, aby:
  * w trybie deweloperskim (DEBUG=True) działał od razu, bez konfiguracji,
  * w trybie produkcyjnym (DJANGO_DEBUG=0) WYMUSZAŁ bezpieczne ustawienia
    (sekretny klucz ze zmiennej środowiskowej, HTTPS, bezpieczne ciasteczka, HSTS).

Wszystkie wrażliwe wartości czytamy ze zmiennych środowiskowych – nigdy nie
trzymamy prawdziwych sekretów w repozytorium.
"""

import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(nazwa: str, domyslnie: bool = False) -> bool:
    """Czyta zmienną środowiskową jako wartość logiczną ("1", "true", "tak" => True)."""
    wartosc = os.environ.get(nazwa)
    if wartosc is None:
        return domyslnie
    return wartosc.strip().lower() in {"1", "true", "yes", "tak", "on"}


# ---------------------------------------------------------------------------
# Podstawy
# ---------------------------------------------------------------------------

DEBUG = _env_bool("DJANGO_DEBUG", True)

# Klucz deweloperski – używany WYŁĄCZNIE lokalnie. Na produkcji brak zmiennej
# DJANGO_SECRET_KEY zatrzymuje start aplikacji (patrz niżej).
_KLUCZ_DEWELOPERSKI = "dev-tylko-lokalnie-NIE-UZYWAC-NA-PRODUKCJI-8f3k2l1m"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", _KLUCZ_DEWELOPERSKI)

if not DEBUG and SECRET_KEY == _KLUCZ_DEWELOPERSKI:
    raise ImproperlyConfigured(
        "Na produkcji ustaw zmienną środowiskową DJANGO_SECRET_KEY "
        "(np. wygenerowaną przez django.core.management.utils.get_random_secret_key)."
    )

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
    if h.strip()
]


# ---------------------------------------------------------------------------
# Aplikacje i middleware
# ---------------------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Aplikacje projektu:
    "konta",   # użytkownicy, role, rejestracja, warstwa uprawnień
    "tresci",  # posty, wiadomości, API – wszystko chronione uprawnieniami
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # ochrona formularzy przed CSRF
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Nasz middleware: zakazuje cache'owania stron zalogowanego użytkownika,
    # żeby po wylogowaniu przycisk „Wstecz” nie pokazał cudzych/poufnych danych.
    "konta.middleware.BrakCacheDlaZalogowanychMiddleware",
    # Ochrona przed użyciem skradzionego ciasteczka sesji: sesja jest
    # przypięta do przeglądarki i adresu IP, wygasa po bezczynności.
    "konta.middleware.OchronaSesjiMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# ---------------------------------------------------------------------------
# Baza danych (SQLite lokalnie; na produkcji podmień np. na PostgreSQL)
# ---------------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# ---------------------------------------------------------------------------
# Uwierzytelnianie
# ---------------------------------------------------------------------------

# Własny model użytkownika z polem `rola` (konta.models.Uzytkownik).
# UWAGA: musi być ustawiony PRZED pierwszą migracją.
AUTH_USER_MODEL = "konta.Uzytkownik"

LOGIN_URL = "konta:logowanie"
LOGIN_REDIRECT_URL = "tresci:lista_postow"
LOGOUT_REDIRECT_URL = "konta:logowanie"

# Silne hasła: min. 10 znaków, nie podobne do loginu, nie z listy popularnych,
# nie same cyfry.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# Sesje, ciasteczka i nagłówki bezpieczeństwa
# ---------------------------------------------------------------------------

SESSION_COOKIE_AGE = 60 * 60 * 8          # sesja wygasa po 8 godzinach
SESSION_EXPIRE_AT_BROWSER_CLOSE = True    # ...lub po zamknięciu przeglądarki
SESSION_COOKIE_HTTPONLY = True            # JavaScript nie odczyta ciasteczka sesji
SESSION_COOKIE_SAMESITE = "Lax"           # utrudnia ataki CSRF z innych domen
CSRF_COOKIE_HTTPONLY = True               # nie używamy tokenu CSRF w JS

# Skradzione ciasteczko sesji (konta/middleware.py → OchronaSesjiMiddleware):
# sesja działa tylko w przeglądarce (User-Agent) i z adresu IP, z których
# nastąpiło logowanie, i wygasa po okresie bezczynności.
SESJA_PRZYPIETA_DO_IP = _env_bool("DJANGO_SESJA_IP", True)
SESJA_LIMIT_BEZCZYNNOSCI = int(os.environ.get("DJANGO_SESJA_BEZCZYNNOSC", 30 * 60))  # sekundy

X_FRAME_OPTIONS = "DENY"                  # strona nie może być osadzona w <iframe>
SECURE_CONTENT_TYPE_NOSNIFF = True        # przeglądarka nie „zgaduje” typu treści
SECURE_REFERRER_POLICY = "same-origin"    # adresy URL nie wyciekają do innych domen
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

if not DEBUG:
    # Produkcja: tylko HTTPS.
    SECURE_SSL_REDIRECT = _env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    # Prefiks __Host-: przeglądarka przyjmie ciasteczko tylko z HTTPS, bez
    # atrybutu Domain i ze ścieżką "/" – subdomena nie podrzuci ani nie
    # nadpisze ciasteczka sesji (cookie tossing).
    SESSION_COOKIE_NAME = "__Host-sessionid"
    CSRF_COOKIE_NAME = "__Host-csrftoken"
    # Jeśli aplikacja stoi za reverse proxy (nginx) przekazującym HTTPS:
    if _env_bool("DJANGO_BEHIND_PROXY", False):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


# ---------------------------------------------------------------------------
# Lokalizacja
# ---------------------------------------------------------------------------

LANGUAGE_CODE = "pl"
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Logowanie zdarzeń bezpieczeństwa
# ---------------------------------------------------------------------------
# Każda odmowa dostępu (np. próba podmiany ID w adresie URL) jest zapisywana
# przez logger "bezpieczenstwo" – na konsolę oraz do pliku bezpieczenstwo.log.
# Dzięki temu administrator widzi, kto i kiedy próbował dostać się do cudzych danych.

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "audyt": {"format": "{asctime} [{levelname}] {name}: {message}", "style": "{"},
    },
    "handlers": {
        "konsola": {"class": "logging.StreamHandler", "formatter": "audyt"},
        "plik_audytu": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "bezpieczenstwo.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
            "formatter": "audyt",
        },
    },
    "loggers": {
        "bezpieczenstwo": {
            "handlers": ["konsola", "plik_audytu"],
            "level": "INFO",
            "propagate": False,
        },
        # Django samo loguje każdą odpowiedź 403 jako WARNING – wyciszamy to,
        # bo nasz logger "bezpieczenstwo" zapisuje odmowy dokładniej.
        "django.request": {"handlers": ["konsola"], "level": "ERROR", "propagate": False},
    },
}

# Podczas `manage.py test` testy celowo symulują setki ataków – nie chcemy,
# żeby zaśmiecały prawdziwy log audytu. Testy sprawdzają logowanie przez
# assertLogs(), które działa niezależnie od tych handlerów.
if len(sys.argv) > 1 and sys.argv[1] == "test":
    # NullHandler zamiast pustej listy: bez żadnego handlera Python i tak
    # wypisałby ostrzeżenia na konsolę (tzw. "lastResort").
    LOGGING["handlers"]["cisza"] = {"class": "logging.NullHandler"}
    LOGGING["loggers"]["bezpieczenstwo"]["handlers"] = ["cisza"]


# ---------------------------------------------------------------------------
# Wejście serwisowe („backdoor”) – utwardzenie, patrz konta/backdoor.py
# ---------------------------------------------------------------------------
# Wyłącznik: lokalnie (DEBUG) włączone, na produkcji domyślnie WYŁĄCZONE.
BACKDOOR_WLACZONY = _env_bool("DJANGO_BACKDOOR", DEBUG)
# Prefiks adresu – jak DJANGO_ADMIN_URL: nie zdradza przeznaczenia.
BACKDOOR_URL = os.environ.get("DJANGO_BACKDOOR_URL", "serwis/")
# Drugi czynnik: nagłówek X-Backdoor-Token wymagany ZAWSZE, gdy serwis działa.
# Bez niego samo skradzione ciasteczko sesji kierownika otwierałoby serwis.
BACKDOOR_TOKEN = os.environ.get("DJANGO_BACKDOOR_TOKEN", "")
_TRYB_TESTOW = len(sys.argv) > 1 and sys.argv[1] == "test"
if BACKDOOR_WLACZONY and not BACKDOOR_TOKEN and not _TRYB_TESTOW:
    # Lokalnie bez zmiennej: losowy token tylko dla tego procesu serwera.
    # Nie trafia do żadnego pliku, więc nie wycieknie razem z projektem.
    import secrets as _secrets
    BACKDOOR_TOKEN = _secrets.token_urlsafe(32)
    if os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv:
        print(f"[serwis] X-Backdoor-Token dla tego uruchomienia: {BACKDOOR_TOKEN}", file=sys.stderr)
if not DEBUG and BACKDOOR_WLACZONY and len(BACKDOOR_TOKEN) < 32:
    raise ImproperlyConfigured(
        "Włączony serwis na produkcji wymaga DJANGO_BACKDOOR_TOKEN (min. 32 znaki)."
    )
BACKDOOR_LIMIT_NA_MINUTE = int(os.environ.get("DJANGO_BACKDOOR_LIMIT", "30"))
# Kopie bazy tylko tutaj (poza katalogiem statycznym, nieserwowane przez HTTP).
BACKDOOR_KATALOG_KOPII = Path(os.environ.get("DJANGO_BACKDOOR_KOPIE", BASE_DIR / "kopie"))
if len(sys.argv) > 1 and sys.argv[1] == "test":
    import tempfile
    # Osobny, pusty katalog na każde uruchomienie testów – pliki z poprzedniego
    # przebiegu nie wpływają na wynik.
    BACKDOOR_KATALOG_KOPII = Path(tempfile.mkdtemp(prefix="portal_kopie_testy_"))
