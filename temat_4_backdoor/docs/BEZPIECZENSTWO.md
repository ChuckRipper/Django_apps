# Mechanizmy bezpieczeństwa – opis techniczny

Dokument wyjaśnia, **przed czym** aplikacja się broni, **jak** to robi
i **gdzie w kodzie** to znaleźć.

---

## 1. Ochrona przed podmianą ID w adresie (IDOR)

### Problem

Użytkownik widzi swój post pod adresem `/posty/5/`. Zmienia adres na
`/posty/6/` i czyta cudzy post. To najczęstszy błąd kontroli dostępu w
aplikacjach webowych (OWASP Top 10: *A01 Broken Access Control*).

### Rozwiązanie – trzy warstwy

**Warstwa 1: obiekt jest szukany tylko wśród dozwolonych rekordów**
(`konta/uprawnienia.py` → `ObiektDlaUzytkownikaMixin`, `tresci/models.py` → QuerySety)

Zamiast:

```python
post = Post.objects.get(pk=pk)                 # ŹLE – znajdzie każdy post
```

aplikacja robi:

```python
post = Post.objects.widoczne_dla(user).get(pk=pk)   # DOBRZE
```

Zapytanie SQL ma wtedy postać
`WHERE id = '…' AND minimalna_rola <= <rola użytkownika>`. Cudzy obiekt
**nie zostaje nawet wczytany z bazy**, więc nie ma jak „wyciec” do szablonu.

Reguły dostępu są zapisane w jednym miejscu – w metodach QuerySetów:

| Metoda                                  | Reguła                                            |
|-----------------------------------------|---------------------------------------------------|
| `Post.objects.widoczne_dla(user)`       | `minimalna_rola <= user.rola`                     |
| `Post.objects.edytowalne_przez(user)`   | administrator: wszystkie; pracownik+: własne      |
| `Wiadomosc.objects.dostepne_dla(user)`  | `nadawca = user OR odbiorca = user`               |

Dla niezalogowanego lub zablokowanego użytkownika każda z nich zwraca pusty
zbiór (`.none()`).

**Warstwa 2: „bezpieczne domyślnie”**

`ObiektDlaUzytkownikaMixin.get_queryset()` domyślnie rzuca
`ImproperlyConfigured`. Programista, który zapomni zawęzić zbiór obiektów,
dostanie błąd od razu – a nie cichy wyciek danych na produkcji.

**Warstwa 3: identyfikatory UUID**

Wszystkie modele mają klucz główny typu UUID
(`3f2a9c1e-7b4d-4e8a-9c2f-…`), a adresy używają konwertera `<uuid:pk>`.
Nie da się „przeklikać” kolejnych numerów. To tylko utrudnienie, a nie
zabezpieczenie – UUID może wyciec (np. w udostępnionym linku). Dlatego
zawsze działa też warstwa 1.

---

## 2. Minimalna informacja przy odmowie

### Jeden komunikat dla wszystkiego

Gdy użytkownik nie ma dostępu, dostaje stronę 403 z tekstem:

> Ta treść nie jest przeznaczona dla Ciebie.

- Strona (`templates/403.html`, widok `konta.views.brak_dostepu`) **nie
  otrzymuje żadnych danych obiektu** – ani tytułu, ani autora, ani wymaganej
  roli.
- Handler **ignoruje treść wyjątku** i zawsze pokazuje stały komunikat
  (`KOMUNIKAT_BRAK_DOSTEPU`). Nawet jeśli ktoś w przyszłości napisze
  `raise PermissionDenied(post.tytul)`, tytuł nie trafi do użytkownika.

### „Nie istnieje” = „nie dla Ciebie”

Obiekt nieistniejący i obiekt cudzy dają **identyczną** odpowiedź (403,
ta sama treść). Gdyby nieistniejący dawał 404, a cudzy 403, atakujący mógłby
sprawdzać, które identyfikatory istnieją (enumeracja). Test
`test_nieistniejace_id_daje_identyczna_odpowiedz` pilnuje tej zasady.

### Szczegóły tylko w logu serwera

Informacja *kto*, *kiedy*, *z jakiego IP* i *który obiekt* próbował otworzyć
trafia do loggera `bezpieczenstwo` (konsola + `bezpieczenstwo.log`):

```
2026-11-14 15:35:24 [WARNING] bezpieczenstwo: ODMOWA DOSTĘPU | użytkownik=klient |
ip=127.0.0.1 | GET /posty/6ad2fcc8-…/ | powód: obiekt Post id=6ad2fcc8-… poza zakresem użytkownika
```

Logowane są też zmiany ról (`ZMIANA UPRAWNIEŃ | administrator=… | użytkownik=…`).

---

## 3. Minimalizacja danych (użytkownik nie dostaje „za dużo”)

| Miejsce                     | Co robimy                                                          |
|-----------------------------|--------------------------------------------------------------------|
| Listy postów i wiadomości   | `.only(...)` – tylko tytuł, data, login autora; bez pełnej treści  |
| API (`tresci/api.py`)       | jawna lista pól w `_post_do_slownika()`; autor = sam login         |
| Szczegóły wiadomości        | tylko loginy nadawcy/odbiorcy, bez e-maili                         |
| Formularz wiadomości        | odbiorca wpisywany loginem – **brak listy wszystkich użytkowników** |
| Panel kierownika            | tylko liczby (agregaty), bez danych osobowych                      |
| Profil                      | `/konta/profil/` bez ID – zawsze dane zalogowanej osoby            |
| Panel admina Django         | model `Wiadomosc` celowo niezarejestrowany                         |

Zasada dla API: nowa kolumna w modelu **nie pojawi się** w odpowiedzi JSON,
dopóki ktoś świadomie nie dopisze jej do funkcji serializującej.

---

## 4. Ochrona przed dopisywaniem pól (mass assignment)

Atakujący może dodać do żądania POST dowolne pola, np. `rola=40` przy
rejestracji albo `autor=<id admina>` przy tworzeniu posta.

Obrona:

- Każdy `ModelForm` ma **jawną listę pól** (`fields = [...]`), nigdy
  `"__all__"`. Django ignoruje pola spoza listy.
- Pola wrażliwe ustawia **serwer**:
  - `RejestracjaForm.save()` → `rola = KLIENT`, `is_staff = is_superuser = False`,
  - `NowyPostView.form_valid()` → `autor = request.user`,
  - `WiadomoscForm.save()` → `nadawca = self.nadawca` (z sesji).
- Wartości wyboru są walidowane po stronie serwera –
  `PostForm.clean_minimalna_rola()` nie pozwala ustawić widoczności powyżej
  własnej roli, nawet jeśli ktoś zmodyfikuje listę `<select>` w przeglądarce.

---

## 5. Kontrola dostępu do stron według roli

```python
class PanelKierownikaView(WymaganaRolaMixin, TemplateView):
    minimalna_rola = Rola.KIEROWNIK
```

albo dla widoków funkcyjnych:

```python
@wymagana_rola(Rola.KIEROWNIK)
def raport(request): ...
```

- niezalogowany → przekierowanie na logowanie,
- za niska rola → strona 403 + wpis w logu.

Ukrywanie linków w menu (`{% if user.jest_kierownikiem %}`) to tylko
wygoda. Bezpieczeństwo zapewnia sprawdzenie w widoku – wpisanie adresu
ręcznie i tak kończy się odmową.

Sprawdzenie dotyczy **wszystkich metod HTTP**. Edycja cudzego posta jest
blokowana zarówno przy wyświetleniu formularza (GET), jak i przy zapisie
(POST) – oba wywołują `get_object()`.

---

## 6. Pozostałe zabezpieczenia

| Zagrożenie                     | Ochrona                                                         | Gdzie                    |
|--------------------------------|-----------------------------------------------------------------|--------------------------|
| CSRF                           | `CsrfViewMiddleware`, `{% csrf_token %}`, wylogowanie tylko POST | settings, szablony       |
| XSS                            | automatyczne escapowanie szablonów, brak `|safe` na treściach   | szablony                 |
| Słabe hasła                    | min. 10 znaków, lista popularnych haseł, nie tylko cyfry        | `AUTH_PASSWORD_VALIDATORS` |
| Przechwycenie sesji            | `HttpOnly`, `SameSite=Lax`, `Secure` na produkcji, wygasanie 8h | settings                 |
| Session fixation               | `login()` zmienia ID sesji po rejestracji/logowaniu             | `RejestracjaView`        |
| Clickjacking                   | `X_FRAME_OPTIONS = "DENY"`                                      | settings                 |
| Dane w cache przeglądarki      | `Cache-Control: no-store` dla zalogowanych                      | `konta/middleware.py`    |
| Enumeracja kont                | ogólne komunikaty przy logowaniu, rejestracji (e-mail), wiadomościach | formularze          |
| Wyciek sekretów                | `SECRET_KEY` ze zmiennej środowiskowej; brak = błąd startu      | settings                 |
| Brak HTTPS                     | `SECURE_SSL_REDIRECT`, HSTS przy `DEBUG=0`                       | settings                 |
| Skanowanie `/admin/`           | niestandardowy adres panelu (`DJANGO_ADMIN_URL`)                | `config/urls.py`         |

---

## 7. Ograniczenia i co warto dodać

- **Brak limitu prób logowania** – na produkcji dodaj `django-axes` lub
  limit na poziomie serwera (nginx `limit_req`).
- **Formularz wiadomości ujawnia, czy login istnieje** (komunikat „nie można
  wysłać do tego odbiorcy”). Komunikat jest wspólny dla kilku przypadków,
  ale świadomy atakujący nadal może tak sprawdzać loginy. Jeśli to problem –
  wysyłaj wiadomość „w próżnię” bez komunikatu błędu.
- **Brak weryfikacji adresu e-mail** przy rejestracji.
- **Brak 2FA** – dla administratorów warto dodać `django-otp`.
