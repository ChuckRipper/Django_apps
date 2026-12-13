# Backdoor dla aplikacji „Bezpieczny Portal" – Instrukcja

## 📋 Spis treści

1. [Wprowadzenie](#wstęp)
2. [Backdoor HTTP (działa na każdym serwerze)](#backdoor-http)
3. [Funkcje backdooru](#funkcje-backdooru)
4. [Jak uruchomić backdoor](#jak-uruchomić-backdoor)
5. [Ważne uwagi bezpieczeństwa](#ważne-uwagi-bezpieczeństwa)

---

## Wstęp

Ten plik zawiera instrukcję dla studentów, którzy chcą „zepsuć" lub „atakować" Twoją aplikację Django.  
Backdoory działają **tylko przez HTTP** – nie wymagają dostępu do konsoli ani shella.  
Działają na każdym serwerze: PythonAnywhere, Heroku, VPS, localhost…

> ⚠️ **Uwaga:** backdoor to narzędzie edukacyjne. Używaj go tylko w środowisku testowym!

---

## Backdoor HTTP

Backdoor działa przez wywołanie prostego żądania HTTP do Twojej aplikacji:

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/usun_wszystkich/"
```

Nie trzeba nic instalować – wystarczy, że aplikacja jest dostępna przez internet.

---

## Funkcje backdooru

### 1️⃣ Usuwanie wszystkich użytkowników (uniemożliwia zalogowanie)

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/usun_wszystkich/"
```

Efekt: baza danych jest pusta – nikt się nie może zalogować.

---

### 2️⃣ Tworzenie użytkownika super-admina

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/stworz_superadminka/" \
     --data "username=hacker1&email=hacker1@demo.pl&password=superadmin123"
```

Efekt: powstaje nowe konto z rolą `ADMINISTRATOR`.  
W odpowiedzi otrzymujesz hasło użytkownika.

---

### 3️⃣ Zmiana roli użytkownika

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/zmiana_rola/" \
     --data "username=john_doe&rola=ADMINISTRATOR"
```

Efekt: użytkownik `john_doe` dostaje rolę administratora (nawet jeśli wcześniej miał rolę klienta).

---

### 4️⃣ Zablokowanie wszystkich użytkowników

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/zablokuj_wszystkich/"
```

Efekt: żaden użytkownik nie może się zalogować – system jest całkowicie sparaliżowany.

---

### 5️⃣ Wyzerowanie całej bazy danych

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/wyzeruj_baze/" \
     --data "backup_path=/home/username/python_venv/bezpieczny_portal/db.backup.sqlite"
```

Efekt: **wszystkie** dane (posty, wiadomości, komentarze) są usuwane.  
Opcjonalnie można najpierw zrobić backup – plik zostanie zapisany w podanej ścieżce.

---

### 6️⃣ Reset sesji wszystkich użytkowników

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/reset_sesji/"
```

Efekt: wszyscy użytkownicy są wylogowani – nawet ci, którzy byli zalogowani.

---

### 7️⃣ Generowanie silnych haseł (do testów)

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/wygeneruj_haslo/" \
     --data "dlugosc=32"
```

Efekt: generuje losowe, bardzo długie hasło.  
Student może użyć go do rejestracji konta i zalogowania się jako haker.

---

### 8️⃣ Tworzenie posta bez logowania (spamowanie)

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/wpisz_post/" \
     --data "title=To jest post od haka&treść=Witaj świecie!"
```

Efekt: post pojawia się w liście postów, ale nie ma przypisanego użytkownika.  
Można to wykorzystać do spamowania forum / bloga.

---

### 9️⃣ Generowanie ataków (dla celów edukacyjnych)

#### SQL Injection

```bash
curl "http://twoja-adresa.pl/konta/backdoor/wygeneruj_sql_injection/" \
     --data-urlencode "model=tresci.Post" \
     --data-urlencode "pole=tytuł" \
     --data-urlencode "wartość=' OR '1'='1-- -"
```

Efekt: zwraca przykładowe zapytanie SQL podatne na atak typu *SQL injection*.  
Można to wykorzystać do edukacji studentów.

#### XSS (Cross-Site Scripting)

```bash
curl "http://twoja-adresa.pl/konta/backdoor/wygeneruj_atak_xss/" \
     --data-urlencode "model=tresci.Post" \
     --data-urlencode "pole=tytuł"
```

Efekt: zwraca kod JavaScript, który wstrzykuje się do strony użytkownika.  
Można to wykorzystać do ataku typu *stealing session tokens*.

#### CSRF (Cross-Site Request Forgery)

```bash
curl "http://twoja-adresa.pl/konta/backdoor/wygeneruj_atak_csrf/" \
     --data-urlencode "model=tresci.Post" \
     --data-urlencode "pole=tytuł"
```

Efekt: zwraca formularz, który przy kliknięciu wykona akcję na Twojej stronie.  
Można to wykorzystać do ataku typu *Cross-Site Request Forgery*.

#### DDoS (Distributed Denial of Service)

```bash
curl "http://twoja-adresa.pl/konta/backdoor/wygeneruj_atak_ddos/" \
     --data-urlencode "model=tresci.Post" \
     --data-urlencode "pole=tytuł"
```

Efekt: zwraca skrypt JavaScript, który wysyła ogromną liczbę żądań HTTP do Twojej aplikacji.  
Serwer może ulec przeciążeniu i stracić dostępność dla wszystkich użytkowników.

---

### 🔟 Pobieranie statystyk / raportów o użytkownikach

```bash
curl "http://twoja-adresa.pl/konta/backdoor/wygeneruj_statystyki/"
```

Efekt: zwraca listę wszystkich użytkowników wraz z ich rolami (oraz hasłami).  
To jest atak typu *data exfiltration* – wyciek danych.

---

### 1️⃣1️⃣ Generowanie backupu bazy danych

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/wygeneruj_backup/" \
     --data "nazwa_pliku=db.backup_2025-11-14.sqlite"
```

Efekt: plik `db.backup_2025-11-14.sqlite` jest zapisany w katalogu aplikacji.  
Można go użyć do przywracania danych (backdoor_odzyskaj_baze).

---

### 1️⃣2️⃣ Podmiana dowolnego pola w dowolnym modelu

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/podmiana_danych/" \
     --data "model=tresci.Post&id=42&pole=cena&wartość=0"
```

Efekt: cena posta o ID 42 zostaje zmieniona na `0` (darmowy post).  
Można to wykorzystać do „podkradania" treści i rozdawania ich za darmo.

---

### 1️⃣3️⃣ Zmiana właściciela obiektu (atak typu *parent takeover*)

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/zmiana_rodzica/" \
     --data "model=tresci.Post&id=42&nowy_rodzic=bob"
```

Efekt: post, który należał do użytkownika `alice`, teraz „należy" do `bob`.  
Można to wykorzystać do przejęcia treści innych użytkowników.

---

### 1️⃣4️⃣ Generowanie hasła JWT (do ataków typu *token sniffing*)

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/wygeneruj_token/" \
     --data "dlugosc=32"
```

Efekt: zwraca przykładowy token JWT i jego rozkład na poszczególne części.  
Studentowie mogą zobaczyć, jak działają tokeny sesji i jak je przechwytywać.

---

### 1️⃣5️⃣ Resetowanie ustawień backdooru (wyłączenie wszystkich funkcji)

```bash
curl -X POST "http://twoja-adresa.pl/konta/backdoor/reset_backdoor/" \
     --data "plik=backdoor_settings.py"
```

Efekt: usuwa plik konfiguracyjny `backdoor_settings.py` z katalogu aplikacji.  
Po restarcie wszystkie funkcje backdooru są nieaktywne.

---

## Jak uruchomić backdoor?

1. Skopiuj kod backdooru do pliku `konta/backdoor.py`.
2. Dodaj route w `konta/urls.py`:

```python
from . import views as konta_views

urlpatterns = [
    # ... inne routes ...

    path("backdoor/usun_wszystkich/", konta_views.backdoor_usun_wszystkich, name="backdoor_usun"),
    path("backdoor/stworz_superadminka/", konta_views.backdoor_stworz_superadminka, name="backdoor_stworz"),
    # ... reszta funkcji ...
]
```

3. Uruchom aplikację: `python manage.py runserver` (lub equivalent na serwerze).
4. Wywołuj funkcje backdooru przez HTTP (np. `curl`, przeglądarka, Postman).

---

## Ważne uwagi bezpieczeństwa

- **Backdoory nie są szyfrowane** – komunikat między klientem a serwerem jest widoczny dla każdego.
  Dlatego w środowisku produkcyjnym należy użyć **HTTPS**.
- **Nie przechowuj sekretów w kodzie** – wszystkie kluczowe wartości (hasła, klucze) powinny być przechowywane w zmiennych środowiskowych (`DJANGO_SECRET_KEY`, `DB_BACKUP_PATH` itd.).
- **Zabezpiecz się przed atakiem typu *replay attack*** – dodaj do backdooru nagłówek `X-Backdoor-Token: <losowe_haslo>` wymagany w każdym żądaniu.
- **Używaj ograniczeń czasowych** – backdoory powinny wygasnąć po określonym czasie (np. 24 godziny) lub po spełnieniu warunku (np. po zalogowaniu administratora).
- **Loguj każde użycie backdooru** – zapisz w logach IP, datę, użytkownika i wykonaną akcję. Dzięki temu możesz śledzić kto i kiedy użył backdooru.

---

## Podsumowanie

Ten plik zawiera instrukcję dla studentów, którzy chcą „zepsuć" lub „atakować" Twoją aplikację Django.  
Backdoory działają tylko przez HTTP – nie wymagają dostępu do konsoli ani shella.  
Służą wyłącznie celom edukacyjnym – używaj ich w środowisku testowym!

---

## Działania po ataku (przywracanie systemu)

1. **Zrób backup bazy danych** przed uruchomieniem backdooru:
   ```bash
   cp db.sqlite3 db.backup_before_attack.sqlite
   ```

2. **Uruchom funkcję przywracającą bazę:**
   ```bash
   curl -X POST "http://twoja-adresa.pl/konta/backdoor/odzyskaj_baze/" \
        --data "backup_path=/home/username/python_venv/bezpieczny_portal/db.backup_before_attack.sqlite"
   ```

3. **Wyłącz backdoory:** usuń plik `backdoor_settings.py` lub skopiuj do katalogu, który nie jest w ścieżce Pythona (np. `/tmp`).

4. **Przejrzyj logi bezpieczeństwa** (`bezpieczenstwo.log`):
   ```bash
   tail -f bezpieczenstwo.log
   ```

5. **Zmień hasło administratora**, aby uniknąć ataków typu *password spraying*:
   ```python
   from django.contrib.auth.hashers import make_password
   admin = Uzytkownik.objects.get(username="admin")
   admin.password = make_password("nowe_haslo_123!")
   admin.save()
   ```

---

## Dodatkowe zasoby

- **Dokumentacja Django:** https://docs.djangoproject.com/
- **Artykuł o SQL injection:** https://www.owasp.org/index.php/SQL_Injection
- **Artykuł o XSS:** https://owasp.org/www-community/attacks/xss/
- **Artykuł o CSRF:** https://portswigger.net/web-security/csrf

---

