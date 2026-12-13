# Backdoory — materiał dydaktyczny (wykrywanie i obrona)

Materiał dla kierunku bezpieczeństwo. **Nie zawiera działającego backdoora.**
Uczy trzech rzeczy, których wymaga się od specjalisty ds. bezpieczeństwa:

1. **Rozpoznać** backdoora w cudzym kodzie (code review).
2. **Wykryć** go automatycznie (audyt — `konta/tests/test_audyt_backdoor.py`).
3. **Obronić się** — i zrozumieć, dlaczego `bezpieczny_portal` jest odporny.

> **Zasada zawodowa.** Pentester nigdy nie zostawia działającego backdooru w
> cudzym systemie ani we własnym kodzie produkcyjnym. Backdoor „na zaliczenie”,
> wrzucony do katalogu, który trafia na serwer, to realna luka — działa tak samo
> jak prawdziwe malware. Dlatego ćwiczymy **rozpoznawanie i łatanie**, a atak
> uruchamiamy wyłącznie jako kontrolowaną, odwracalną zmianę w kodzie (patrz
> sekcja „Ćwiczenie”).

---

## Co czyni endpoint backdoorem?

Backdoor to funkcja, która daje dostęp lub działanie **z pominięciem normalnej
kontroli**. W aplikacji webowej prawie zawsze ma tę samą sygnaturę. Ucz
studentów wypatrywać tych pięciu cech razem:

| Cecha w kodzie | Dlaczego to sygnał alarmowy |
| --- | --- |
| brak `@login_required` / `LoginRequiredMixin` | każdy z internetu może wywołać |
| `@csrf_exempt` przy operacji zmieniającej dane | wyłączona ochrona CSRF |
| brak sprawdzenia roli / właściciela | pomija autoryzację |
| operacja destrukcyjna lub uprzywilejowana (`.delete()`, `set_password`, `rola=…`) | wysoki wpływ |
| „dziwny”, nieoczywisty adres URL (`/backdoor/…`, `/debug/…`, `/__x/`) | ukrycie przed okiem |

**Reguła code review:** każdy widok, który **zmienia dane** (POST/PUT/DELETE)
albo **zwraca dane wrażliwe**, musi mieć widoczną kontrolę dostępu w pierwszych
liniach. Jej brak = podejrzenie backdooru.

---

## Anatomia technik z instrukcji „do przerobienia”

Dla każdej pozycji: **co robi**, **po czym ją poznać** i **jak broni się nasz
projekt**. To jest treść do omówienia na tablicy i do code review.

### 1–4, 6. Masowe kasowanie / blokowanie / tworzenie super-admina / zmiana roli

- **Co robi:** nieuwierzytelniony endpoint wykonuje `User.objects.all().delete()`,
  `update(is_active=False)`, tworzy konto z `rola=ADMINISTRATOR`, albo podnosi
  rolę istniejącego konta.
- **Sygnatura:** funkcja widoku bez logowania, operująca na całym `QuerySet`
  użytkowników lub ustawiająca `rola`/`is_superuser` z danych żądania.
- **Obrona w projekcie:**
  - zmiana roli jest w `konta/views.py` → `ZmianaRoliView`, za
    `WymaganaRolaMixin` z `minimalna_rola = ADMINISTRATOR`;
  - rola **nigdy** nie pochodzi z formularza rejestracji — `RejestracjaForm.save()`
    twardo ustawia `rola = KLIENT`, `is_staff = is_superuser = False`;
  - administrator nie podniesie/odbierze roli sam sobie (wykluczenie z queryset).
- **Test obrony:** `konta/tests/test_konta.py::test_nie_mozna_nadac_sobie_roli_przez_dopisanie_pola`.

### 5, 11. Reset / backup / przywracanie / zerowanie bazy przez HTTP

- **Co robi:** endpoint kasuje lub nadpisuje plik bazy, albo zrzuca ją do pliku
  na dysku serwera.
- **Sygnatura:** widok operujący na ścieżkach plików (`backup_path`,
  `open(...)`, `shutil`, `os.remove`) na podstawie danych z żądania — dodatkowo
  **path traversal** (`../../`).
- **Obrona:** operacje na bazie robi się przez `manage.py` (lokalnie, z shella),
  **nigdy** przez widok HTTP. Backup to zadanie administratora serwera, nie route.

### 7, 14. „Generator haseł / tokenów JWT”

- **Co robi:** w tej instrukcji to przykrywka — realnie służy do podsunięcia
  pretekstu („wygeneruj sobie hasło i zaloguj jako haker”). JWT w tym projekcie
  w ogóle nie występuje.
- **Sygnatura:** endpoint zwracający „sekrety” albo opisujący, jak przejąć sesję.
- **Obrona:** sekrety generuje się po stronie serwera i nigdy nie zwraca klientowi;
  hasła trzyma się jako hash (Django robi to domyślnie — `set_password`).

### 8. Tworzenie posta bez logowania (spam)

- **Co robi:** `Post.objects.create(...)` z nieuwierzytelnionego widoku, autor `None`.
- **Sygnatura:** zapis do modelu treści bez `request.user`.
- **Obrona:** `NowyPostView` ma `WymaganaRolaMixin` (`minimalna_rola = PRACOWNIK`),
  a autor jest ustawiany w `form_valid()` z `request.user`, nie z żądania.

### 9. „Generatory ataków” SQLi / XSS / CSRF / DDoS

- **SQL injection** — **obrona:** ORM Django parametryzuje zapytania. Groźne jest
  tylko ręczne `.raw()` / `.extra()` ze sklejanym stringiem — w projekcie nie
  występuje. To właśnie pokazuj: „dopóki używasz ORM, SQLi tu nie wejdzie”.
- **XSS** — **obrona:** szablony Django auto-escapują `{{ }}`; treści użytkownika
  renderujemy bez `|safe` (patrz `post_szczegoly.html` → `{{ post.tresc|linebreaks }}`).
- **CSRF** — **obrona:** `CsrfViewMiddleware` + `{% csrf_token %}`, wylogowanie
  tylko POST-em. Backdoor te ochrony *wyłącza* (`@csrf_exempt`) — to sygnatura.
- **DDoS / generator ataku na serwer** — to **nie jest** materiał obronny, tylko
  narzędzie do atakowania osób trzecich. Nie budujemy go. Obrona po stronie
  serwera: rate limiting (nginx `limit_req`, Cloudflare), nie kod aplikacji.

### 10. Zrzut listy użytkowników „z hasłami” (data exfiltration)

- **Co robi:** zwraca wszystkich użytkowników i ich dane. „Z hasłami” jest
  nierealne — Django trzyma **hash**, nie hasło. To i tak poważny wyciek (loginy,
  e-maile, hashe do złamania offline).
- **Sygnatura:** endpoint zwracający `User.objects.all().values(...)` bez autoryzacji.
- **Obrona:** listy w projekcie używają `.only(...)` (bez hashy, bez zbędnych pól),
  lista użytkowników jest tylko dla administratora, API ma jawną listę pól i nie
  zwraca e-maili (`tresci/api.py`).

### 12, 13. Podmiana dowolnego pola / zmiana właściciela obiektu

- **Co robi:** uniwersalny endpoint ustawia dowolne pole dowolnego modelu, albo
  przepisuje `autor`/`owner` na inną osobę (przejęcie treści).
- **Sygnatura:** `getattr`/`setattr` na modelu z nazw pól przekazanych w żądaniu;
  brak sprawdzenia, czy użytkownik jest właścicielem.
- **Obrona:** właściciel (`autor`, `nadawca`) jest ustawiany w widoku, nigdy z
  żądania; edycja idzie przez `edytowalne_przez(user)`, więc cudzego obiektu nie
  da się nawet wczytać (ochrona IDOR, `ObiektDlaUzytkownikaMixin`).

### 15. „Wyłączanie backdooru / plik konfiguracyjny”

- To element kamuflażu: sugeruje, że backdoor ma „tryb”, który czyni go
  akceptowalnym. Nie czyni. Każdy ukryty kanał dostępu jest luką niezależnie od
  flagi — a flagę i tak ustawia atakujący.

---

## Jak to przerobić na zajęciach

### A. Code review (bez uruchamiania niczego)

Rozdaj studentom tabelę „Co czyni endpoint backdoorem?” i każ w parach
przejrzeć `konta/views.py`, `tresci/views.py`, `tresci/api.py`. Pytanie: wskaż,
gdzie w każdym widoku jest kontrola dostępu. Gdzie jej brakuje = potencjalny
backdoor.

### B. Uruchom audyt wykrywający backdoory

```bash
python manage.py test konta.tests.test_audyt_backdoor -v 2
```

Audyt puka anonimowo i jako zbyt niska rola we wszystkie endpointy zmieniające
dane i sprawdza, że **żaden** nie wykonał akcji. Na czystej aplikacji — przechodzi.

### C. Ćwiczenie „wprowadź i wykryj lukę” (kontrolowane, odwracalne)

Zamiast instalować backdoora, **osłab jedną linię** i zobacz, jak audyt to łapie:

1. W `tresci/views.py`, w `SzczegolyPostuView.get_queryset`, zamień
   `Post.objects.widoczne_dla(self.request.user)` na `Post.objects.all()`.
   (To jest klasyczny IDOR — „mały backdoor”: widok przestaje sprawdzać dostęp.)
2. Uruchom:
   ```bash
   python manage.py test tresci.tests.test_dostep.PostyOdczytTest
   ```
   Testy IDOR teraz **oblewają się** — student widzi, że luka jest wykrywalna.
3. **Przywróć** oryginalną linię. Testy znów przechodzą.

Wniosek dla studenta: backdoor/IDOR to zwykle *brakująca linia kontroli*, a dobry
test bezpieczeństwa wykrywa go natychmiast. Tak wygląda praca po „jasnej stronie”.

---

## Zasoby

- OWASP WebGoat / Juice Shop — legalne, izolowane aplikacje do nauki ataków.
- OWASP Top 10 — A01 Broken Access Control (nasz główny temat).
- Django security: <https://docs.djangoproject.com/en/stable/topics/security/>
