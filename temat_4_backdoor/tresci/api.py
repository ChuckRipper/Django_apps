"""
Proste API JSON (tylko odczyt) dla postów.

Pokazuje dwie zasady bezpiecznego API:

1. MINIMALIZACJA DANYCH – odpowiedź budujemy z JAWNEJ listy pól
   (`_post_do_slownika`). Nie serializujemy całego modelu, bo przy każdej
   nowej kolumnie w bazie (np. „notatka wewnętrzna”) automatycznie
   wyciekłaby ona do API. Autor jest zwracany jako sam login – bez e-maila,
   ID ani roli.

2. TA SAMA REGUŁA DOSTĘPU co w widokach HTML – `Post.objects.widoczne_dla`.
   Obiekt spoza zakresu => 403 z neutralnym komunikatem, bez danych.

Odpowiedzi dla niezalogowanych to 401 w formacie JSON (a nie przekierowanie
na stronę logowania, które w API nie ma sensu).
"""

from functools import wraps

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from konta.uprawnienia import KOMUNIKAT_BRAK_DOSTEPU, zapisz_odmowe

from .models import Post

MAKS_WYNIKOW = 50  # limit rekordów w jednej odpowiedzi listy


def api_wymaga_logowania(widok):
    """Dekorator: niezalogowany/zablokowany użytkownik dostaje 401 JSON."""

    @wraps(widok)
    def opakowanie(request, *args, **kwargs):
        if not (request.user.is_authenticated and request.user.is_active):
            return JsonResponse({"detail": "Wymagane zalogowanie."}, status=401)
        return widok(request, *args, **kwargs)

    return opakowanie


def _post_do_slownika(post: Post, pelna_tresc: bool) -> dict:
    """
    JAWNA lista pól zwracanych przez API.

    Dodając pole do modelu Post, NIE pojawi się ono w API, dopóki ktoś
    świadomie nie dopisze go tutaj.
    """
    dane = {
        "id": str(post.id),
        "tytul": post.tytul,
        "autor": post.autor.username if post.autor else None,
        "utworzono": post.utworzono.isoformat(),
    }
    if pelna_tresc:
        dane["tresc"] = post.tresc
    return dane


@require_GET
@api_wymaga_logowania
def lista_postow(request):
    """GET /api/posty/ – lista (bez pełnej treści) postów widocznych dla użytkownika."""
    posty = Post.objects.widoczne_dla(request.user).select_related("autor")[:MAKS_WYNIKOW]
    return JsonResponse({"wyniki": [_post_do_slownika(p, pelna_tresc=False) for p in posty]})


@require_GET
@api_wymaga_logowania
def szczegoly_postu(request, pk):
    """GET /api/posty/<uuid>/ – pełny post albo 403, jeśli nie jest dla tego użytkownika."""
    post = Post.objects.widoczne_dla(request.user).select_related("autor").filter(pk=pk).first()
    if post is None:
        zapisz_odmowe(request, f"API: post id={pk} poza zakresem użytkownika")
        return JsonResponse({"detail": KOMUNIKAT_BRAK_DOSTEPU}, status=403)
    return JsonResponse(_post_do_slownika(post, pelna_tresc=True))
