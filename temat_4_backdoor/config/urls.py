"""
Główny routing projektu.

Ważne dla bezpieczeństwa:
  * `handler403` wskazuje NASZ widok błędu. Każde `PermissionDenied` (w tym
    próba podmiany ID w adresie) kończy się tą samą neutralną stroną
    „Ta treść nie jest przeznaczona dla Ciebie” – bez żadnych danych obiektu.
  * Panel administracyjny Django ma niestandardowy adres (ADMIN_URL), żeby
    automatyczne skanery nie trafiały w /admin/.
"""

import os

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

ADMIN_URL = os.environ.get("DJANGO_ADMIN_URL", "zaplecze-admin/")

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="tresci:lista_postow", permanent=False)),
    path("konta/", include("konta.urls")),
    path("", include("tresci.urls")),
    path(ADMIN_URL, admin.site.urls),
]

# Jedna, wspólna strona dla odmowy dostępu (status 403).
handler403 = "konta.views.brak_dostepu"
