# Sprawdzenie wymagań Andrzeja i pokaz obsługi

Sprawdzenie interfejsu: **3 grudnia 2026**. Projekt utworzony przez interfejs:
**Kopernik — pokaz obsługi** (`ae0fe9abaa2141a3863ecff6743d430f`).
To lokalna aplikacja dla jednej osoby, obsługiwana na komputerze w przeglądarce.

**Aktualizacja po pokazie:** dodano przegląd planu przed zastosowaniem zmian,
szerszą składnię polskich poleceń, opcjonalny interpreter OpenAI i poprawiono
obsługę przerwanych żądań odtwarzania. Poniższe nagranie dokumentuje wcześniejszy
interfejs. [Nowe funkcje i zakres ich weryfikacji](REVIEWED_PROMPT_EDITING.md)
opisano oddzielnie. [Sprawdzenia z 11–12 grudnia](BROWSER_ACCEPTANCE.md) potwierdzają
przegląd i zastosowanie polskiego polecenia, podmianę zdjęcia zachowaną po
przebudowie narracji oraz odtwarzanie i pobieranie MP4. Po ręcznym przekazaniu
obsługi importu w bibliotece było sześć plików; z nich przygotowano przez interfejs
film z lektorem, muzyką i automatycznymi napisami. Samego wyboru plików nie
obserwowano. Ten dodatkowy test używał angielskiego nagrania, nie polskiego eseju.

**Wniosek:** można pokazać działające MVP. Nie należy deklarować pełnej obsługi
dowolnych promptów ani automatycznego przygotowania filmu bez kontroli zdjęć.

| Wymaganie | Stan z perspektywy użytkownika | Co rzeczywiście sprawdzono |
| --- | --- | --- |
| 1. Esej → lektor → długości scen | Działa w MVP | Wklejono polski esej i uruchomiono **Build narrated film**. Powstało 6 scen o łącznym czasie 73,9 s. Czas pierwszej sceny to 11,93 s, wyznaczony przez nagranie tekstu. |
| 2. Automatyczny dobór zdjęć online | Działa, wymaga przeglądu | Program pobrał 6 ilustracji z Commons, ze źródłami i licencjami. Wynik wyszukiwania nie gwarantuje trafności historycznej ani najlepszego kadru. Przykładowo zdjęcie Collegium Maius pokazuje głównie portal wejściowy. |
| 3. Muzyka ambient i ustawienia | Działa w MVP | Wygenerowano lokalny podkład; suwak zmieniono z 12% na 8%. Polecenie później przywróciło 12%. Podgląd uruchomił jednocześnie elementy audio lektora i muzyki. Ostateczny balans wymaga odsłuchu. |
| 4. Dwa style napisów | Działa w MVP | Pokazano Classic i Cinematic w podglądzie. Wcześniejsze pliki MP4 zawierają oba style; wygląd podglądu nie jest identyczny piksel w piksel z eksportem. |
| 5. Edycja przede wszystkim promptem | Częściowo | Przez **Apply prompt** wykonano przybliżenie, podział sceny i zmianę muzyki. Działa ograniczony zestaw komend, bez interpretacji dowolnych wypowiedzi. Sam brak LLM nie przeczy specyfikacji, bo był on przykładową metodą; ograniczeniem jest zakres rozumianych poleceń. |
| 6. Najpierw komputer | Działa | Test w desktopowej przeglądarce, obszar 1440 × 900. To aplikacja webowa uruchamiana lokalnie, bez osobnego instalatora desktopowego. |

## Co pokazuje nagranie

Plik: `storage/demos/copernicus/kopernik-pokaz-obslugi.mp4`.
Towarzyszy mu `kopernik-pokaz-obslugi.credits.txt` ze źródłami ilustracji.
Nagranie trwa około **3 min 8 s** i zajmuje **5,3 MB**.

| Czas orientacyjny | Krok użytkownika |
| --- | --- |
| 00:00 | Nowy projekt i wklejenie eseju |
| 00:12 | Uruchomienie budowania filmu, postęp zadania |
| 00:37 | Gotowy projekt, zdjęcia z Commons |
| 00:50 | Długość sceny wynikająca z narracji |
| 00:57 | Podgląd filmu przed eksportem |
| 01:06 | Regulacja głośności muzyki |
| 01:13 | Dwa style napisów |
| 01:34 | Edycja poleceniem i wynik: 7 scen |
| 01:55 | Eksport przez interfejs: Render video, postęp, gotowy MP4 |
| 02:32 | Odtwarzanie wyeksportowanego filmu w aplikacji |
| 02:41 | Fragment tego samego MP4 z polskim lektorem i muzyką |
| 02:59 | Podsumowanie ograniczeń MVP |

Polecenie wykonane przez interfejs:

```text
Przybliż scenę 2; Podziel scenę 2 po 5 s; Muzyka 12%
```

Po zastosowaniu druga scena ma 5 s, a jej druga część około 6,07 s.
Całkowita długość pozostaje równa 73,9 s. Projekt i zakończone zadania
`build_story` / `prompt_edit` odczytano dodatkowo przez lokalne API, aby
potwierdzić zapis efektów w bazie.

Następnie przez interfejs uruchomiono **Render video**. Zadanie
`6832617daae9472bad6799b5979fef19` zakończyło się pomyślnie: 1920 × 1080,
30 kl./s, 73,9 s, 24 bloki napisów. Eksport wykorzystał 5 istniejących warstw
obrazu i przeliczył 2 części podzielonej sceny; dźwięk został zmiksowany ponownie.
Uruchomiono odtwarzanie gotowego MP4 w aplikacji: czas odtwarzania rósł,
odtwarzacz nie był wyciszony i miał załadowane dane. Odczyt zakończonego zadania
z bazy potwierdził wynik.

Nagranie zmontowano z rzeczywistych kadrów działań w przeglądarce; skrócono
przerwy między krokami i dodano polskie objaśnienia. Pierwsza część nie zawiera
dźwięku przeglądarki. Na końcu jest wyraźnie oznaczony 18-sekundowy fragment
filmu z projektu **Kopernik — pokaz obsługi**, wyeksportowanego przez interfejs
w tym pokazie, z jego oryginalnym dźwiękiem.
Rozdzielczość nagrania: 1440 × 1080; interfejs zajmuje
1440 × 900, a pozostałe miejsce przeznaczono na objaśnienia.

## Ograniczenia nagrania z 3 grudnia i późniejsze sprawdzenia

- Podczas szybkiej zmiany stylu i pozycji podglądu pojawił się komunikat
  **Preview playback was blocked**. Po ponowieniu odtwarzania podgląd działał.
  Komunikatu nie usunięto z nagrania. Później poprawiono obsługę przerwanych żądań
  odtwarzania; 11 grudnia odtwarzanie, przewijanie i zmiana stylu przeszły
  sprawdzenie bez tego ostrzeżenia.
- Przy przygotowaniu ręcznego importu narzędzie przeglądarki przestało odpowiadać.
  Po odzyskaniu połączenia udało się dokończyć eksport i odtworzyć wynik.
  Importu/podmiany zdjęcia oraz zapisania pobranego MP4 **nie zweryfikowano
  w tym przejściu przez interfejs**; widoczne były odnośniki do filmu i źródeł.
  To luka w dowodach, nie potwierdzona awaria tych funkcji aplikacji.
  Wcześniejsze testy API opisano w [NARRATED_STORIES.md](NARRATED_STORIES.md).
  Późniejsze sprawdzenia potwierdziły podmianę zdjęcia, obecność nowych plików
  po ręcznym przekazaniu importu oraz pobranie obu formatów MP4 ze zgodnymi
  sumami kontrolnymi. Szczegóły i granice tych dowodów opisano powyżej.
- Polski głos w pokazie pochodzi z lokalnego Pipera. W tej sesji nie sprawdzano
  płatnych usług ani publikacji na YouTube.
- Przed użyciem zewnętrznym warto odsłuchać głos i muzykę, sprawdzić napisy,
  ilustracje oraz dołączyć informacje o ich autorach i licencjach.
- Podgląd proponowanych zmian już dodano i sprawdzono. Nadal potrzebne są
  rzeczywiste próby OpenAI, ElevenLabs i publikacji na YouTube po skonfigurowaniu
  kont. Automatyczny dobór zdjęć wymaga oceny redakcyjnej: w przeglądzie dziesięciu
  kadrów 12 grudnia polskie napisy były czytelne, ale zdjęcie portalu Collegium
  Maius nadal miało mało korzystny kadr. Ten przegląd nie obejmował odsłuchu.

Surowe kadry, manifest nagrania i odczyt projektu zapisano w ignorowanym
`.logs/end-user-demo-20261203/`. W tej sesji nie zmieniano kodu aplikacji;
dodano dokumentację i nagranie. Wyników wcześniejszych testów jednostkowych
nie należy traktować jako ponownie uruchomionych w tej sesji.

Gotowe nagranie i świeży eksport przeszły pełne dekodowanie FFmpeg z `-xerror`.
Potwierdzono H.264/AAC, czas 187,691 s dla pokazu i 73,9 s / 2217 klatek
dla eksportu. Sprawdzono kadry z napisami, poleceniem, wynikiem eksportu i planszą
końcową. Kontrola próbek audio potwierdziła ciszę w części opisowej i obecność
dźwięku we fragmencie filmu; nie zastępuje to oceny jakości głosu przez słuchacza.
Dowody są w `.logs/end-user-demo-20261203/verification.json`.
