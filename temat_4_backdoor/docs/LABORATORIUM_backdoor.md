# Laboratorium: backdoory i kontrola dostępu (ok. 90 min)

Scenariusz zajęć dla kierunku bezpieczeństwo. Studenci **psują** aplikację,
obserwują **skutek ataku**, a potem go **wykrywają i naprawiają** — czyli
przechodzą pełen cykl, którego wymaga się od specjalisty ds. bezpieczeństwa.

Całość dzieje się **lokalnie i odwracalnie**. Nie instalujemy żadnego
zdalnego backdooru — bo zawodowo tego się nie robi, a każdy taki endpoint w
projekcie, który trafia na serwer, jest realną luką. Zamiast tego pokazujemy
**mechanizm** luki i jej skutki na kontrolowanej, cofalnej zmianie.

## Czego się nauczą

- jak wygląda luka Broken Access Control / IDOR (OWASP A01),
- jaki ma skutek: wyciek cudzych danych i eskalacja uprawnień,
- jak backdoor różni się od zwykłej funkcji (brak kontroli dostępu),
- jak wykryć lukę testem bezpieczeństwa i jak ją załatać,
- jak poprawnie robić backup i odtwarzanie bazy (disaster recovery).

## Przygotowanie (5 min)

```bash
cd /home/e5im/python_venv/bezpieczny_portal
source ../bin/activate
python manage.py migrate
python manage.py dane_demo          # konta: klient/pracownik/kierownik/admin, hasło Demo!Haslo2026

# BACKUP przed laboratorium — ćwiczymy to, co robi każdy admin przed zmianą:
cp db.sqlite3 db.backup_przed_labem.sqlite
```

Każdy student pracuje na swojej kopii. Nic nie wychodzi poza jego komputer.

---

## Ćwiczenie 1 — Eskalacja uprawnień przez brak kontroli (25 min)

**Teza:** backdoor to najczęściej *brakująca linia kontroli dostępu*. Zobaczymy
to, usuwając jedną linię z działającego, bezpiecznego widoku.

### Krok 1. Zobacz, że ochrona działa

Zaloguj się jako `klient`, spróbuj wejść na adres zmiany roli innego konta
(`/konta/uzytkownicy/<uuid>/rola/`). Dostajesz 403 — to jest poprawne.

### Krok 2. Wprowadź lukę (symulacja backdooru)

W `konta/views.py`, w klasie `ZmianaRoliView`, **zakomentuj** ograniczenie roli:

```python
class ZmianaRoliView(ObiektDlaUzytkownikaMixin, UpdateView):
    # minimalna_rola = Rola.ADMINISTRATOR      # <-- ZAKOMENTOWANE: tu powstaje luka
    form_class = ZmianaRoliForm
    ...
```

Teraz każdy zalogowany użytkownik może zmieniać role — to dokładnie skutek
backdooru „zmień rolę”, tylko wywołany przez usunięcie kontroli, a nie przez
dodanie ukrytego endpointu.

### Krok 3. Zobacz skutek ataku

Jako `klient` otwórz zmianę roli dowolnego konta i ustaw sobie/komuś
`ADMINISTRATOR`. Udało się — to jest **privilege escalation**. Omów z grupą,
co napastnik może teraz zrobić.

### Krok 4. Wykryj lukę automatycznie

```bash
python manage.py test konta.tests.test_audyt_backdoor.AudytDostepuTest
```

Test `test_zmiana_roli_niedostepna_dla_anonima_i_klienta` **oblewa się**. Tak
właśnie audyt bezpieczeństwa wyłapuje backdoora/lukę, zanim trafi na produkcję.

### Krok 5. Napraw

Odkomentuj linię `minimalna_rola = Rola.ADMINISTRATOR`. Uruchom test ponownie —
znów zielono. Przywróć bazę, jeśli trzeba:

```bash
cp db.backup_przed_labem.sqlite db.sqlite3
```

> **Wariant dla chętnych (IDOR):** to samo zrób z `SzczegolyPostuView.get_queryset`
> — zamień `Post.objects.widoczne_dla(self.request.user)` na `Post.objects.all()`,
> zaloguj się jako `klient` i otwórz post „dla kierowników”. Zobaczysz cudzą
> treść (wyciek danych). Audyt `tresci.tests.test_dostep.PostyOdczytTest` to wykryje.

---

## Ćwiczenie 2 — „Utrata dostępu” i odtwarzanie (20 min)

**Teza:** żeby skasować bazę, napastnik potrzebuje *dostępu* (do shella albo do
luki w aplikacji). Dlatego kontrola dostępu jest wszystkim. Pokażemy skutek i
ćwiczymy odtwarzanie — standardowymi narzędziami Django, nie backdoorem.

### Krok 1. Symuluj skutek ataku (lokalnie, z shella)

```bash
# `flush` to wbudowane narzędzie Django — czyści dane z tabel.
# Wymaga lokalnego dostępu do serwera. To celowo NIE jest endpoint HTTP.
python manage.py flush --noinput
```

Spróbuj się zalogować — nie da się, kont nie ma. To jest skutek, który obiecywał
tamten „backdoor usuń_wszystkich”, osiągnięty bez wystawiania luki do internetu.

### Krok 2. Odtwórz z backupu (disaster recovery)

```bash
cp db.backup_przed_labem.sqlite db.sqlite3
python manage.py migrate      # upewnij się, że schemat jest aktualny
```

Zaloguj się ponownie — konta wróciły. Omów: dlaczego backup i ograniczony dostęp
do serwera to podstawa, oraz dlaczego operacji na bazie **nigdy** nie wystawia się
jako publiczny endpoint.

---

## Ćwiczenie 3 — Code review: znajdź backdoora (20 min)

Rozdaj studentom poniższy fragment (to **przykład do krytyki**, nie kod do
uruchamiania) i poproś, by wskazali wszystko, co jest nie tak:

```python
# PRZYKŁAD ZŁEGO KODU — do analizy na zajęciach, NIE do wdrożenia
@csrf_exempt
def reset_systemu(request):
    User.objects.all().delete()
    return JsonResponse({"ok": True})
```

**Spodziewane odpowiedzi (karta prowadzącego):**

1. brak `@login_required` / sprawdzenia roli → każdy z internetu to wywoła,
2. `@csrf_exempt` → wyłączona ochrona CSRF przy operacji zmieniającej dane,
3. operacja destrukcyjna (`.all().delete()`) bez potwierdzenia i backupu,
4. brak logowania zdarzenia (audytu), brak ograniczenia metody HTTP,
5. nieoczywista nazwa/route sugerująca ukryty kanał.

Każdy z tych punktów to jedna z „pięciu cech backdooru” z `docs/BACKDOORY.md`.

---

## Podsumowanie (10 min)

- Backdoor = funkcja działająca **z pominięciem kontroli dostępu**. Zwykle to
  *brakująca linia*, nie magiczny kod.
- Skutki: wyciek danych, eskalacja uprawnień, utrata dostępu.
- Obrona: kontrola dostępu w każdym widoku (patrz `konta/uprawnienia.py`),
  testy bezpieczeństwa w CI (`test_audyt_backdoor.py`), backup, ograniczony
  dostęp do serwera.
- Zawodowo: nigdy nie zostawiasz działającego backdooru w kodzie — ani cudzym,
  ani własnym, ani „na zajęcia”.

## Materiały powiązane

- `docs/BACKDOORY.md` — anatomia 15 technik + sygnatury do code review.
- `konta/tests/test_audyt_backdoor.py` — wykrywacz backdoorów.
- OWASP Top 10 — A01 Broken Access Control; OWASP WebGoat / Juice Shop.
