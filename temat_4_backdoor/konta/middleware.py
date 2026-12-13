"""
Middleware bezpieczeństwa aplikacji `konta`.
"""


class BrakCacheDlaZalogowanychMiddleware:
    """
    Zakazuje przeglądarce (i serwerom pośrednim) zapisywania w pamięci
    podręcznej stron wyświetlanych zalogowanym użytkownikom.

    Problem, który rozwiązuje: ktoś loguje się na wspólnym komputerze,
    czyta prywatną wiadomość i się wylogowuje. Bez tego nagłówka kolejna
    osoba mogłaby kliknąć „Wstecz” i zobaczyć stronę z cache przeglądarki.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        uzytkownik = getattr(request, "user", None)
        if uzytkownik is not None and uzytkownik.is_authenticated:
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response["Pragma"] = "no-cache"
        return response
