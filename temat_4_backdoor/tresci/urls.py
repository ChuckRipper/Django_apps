"""
Adresy aplikacji `tresci`.

* Obiekty identyfikowane są przez <uuid:pk> – nie da się „przeklikać”
  kolejnych numerów 1, 2, 3...
* Skrzynki wiadomości (odebrane/wysłane) NIE mają ID użytkownika w adresie –
  zawsze dotyczą zalogowanej osoby.
"""

from django.urls import path

from . import api, views

app_name = "tresci"

urlpatterns = [
    # Posty
    path("posty/", views.ListaPostowView.as_view(), name="lista_postow"),
    path("posty/nowy/", views.NowyPostView.as_view(), name="nowy_post"),
    path("posty/<uuid:pk>/", views.SzczegolyPostuView.as_view(), name="post_szczegoly"),
    path("posty/<uuid:pk>/edycja/", views.EdycjaPostuView.as_view(), name="post_edycja"),
    path("posty/<uuid:pk>/usun/", views.UsunieciePostuView.as_view(), name="post_usun"),
    # Wiadomości
    path("wiadomosci/", views.SkrzynkaOdbiorczaView.as_view(), name="odebrane"),
    path("wiadomosci/wyslane/", views.SkrzynkaNadawczaView.as_view(), name="wyslane"),
    path("wiadomosci/nowa/", views.NowaWiadomoscView.as_view(), name="nowa_wiadomosc"),
    path("wiadomosci/<uuid:pk>/", views.SzczegolyWiadomosciView.as_view(), name="wiadomosc_szczegoly"),
    # Panel z ograniczeniem roli
    path("panel-kierownika/", views.PanelKierownikaView.as_view(), name="panel_kierownika"),
    # API JSON
    path("api/posty/", api.lista_postow, name="api_lista_postow"),
    path("api/posty/<uuid:pk>/", api.szczegoly_postu, name="api_post_szczegoly"),
]
