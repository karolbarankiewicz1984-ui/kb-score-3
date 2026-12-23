# T15 — audyt cech dodatkowych i ich dostępności przed cutoff (23.12.2026)

**Status: T15_SOURCE_REUSE_AND_LOCAL_POL_COUNTS_COMPLETE_READ_ONLY.** Odbiór rzeczywisty z UserLAnd 23.12, 14:09 CET — sekcja 4. Inwentaryzacja i odczyt zakończone; nie nowy fit i nie certyfikacja historycznego PIT. Wcześniejszy stan przygotowania i testów pozostawiono poniżej jako historię. Formalne 15/29, GATE16/GATE17 PENDING. T11 real full parity PENDING. T12/T14 nowi challengerzy nieuruchomieni.

## 1. Co już istnieje

Przypięty main `1090c6c41d50543af27df06c418f12603a61b26a`, drzewo 6373 wpisy, bez truncation. Przejrzano T04/T10/T11/T14, rejestr R11b/c/d/e/f oraz drafty #144, #167, #228, #229, #230, #232. Badany zakres: istniejący kod/schema i raporty, nie prywatne archiwum telefonu ani pełne wszystkie gałęzie. ENG TEST nieodczytany.

| Cecha | Istniejąca implementacja lub dowód | Wniosek |
|---|---|---|
| Czas od ostatniego kwalifikowanego kickoff | `src/kb3_features.py`, blob 065c6856826a09d2c9f3169399016ff341b58c8f, linie 295–298; `src/kb3_p1_shared_asof_features_v2.py`, blob 123c6a5d12c7d213ce862e852a73e628e0f86b99; #144 | Już używany. Nie powtarzać prostego rest-days. |
| Sędzia | R11c, rzeczywisty pilot 3 historycznych meczów POL na OPPO 16.12, 3/3 sędzia w details; #228 kolektor zapisuje raw detail, normalizuje tylko fixture | Dostęp do próbki potwierdzony; liczebność całego archiwum/ref ID i moment ogłoszenia na przyszły mecz nieustalone. Nie pobierać powtórnie trzech pilotów. |
| Skład | R11c 3/3 played XI po 11 wpisów obu stron; istniejący `lineups()` w #228 wymaga type=played, zgodnych team IDs i 11 wpisów | Nie jest to dowód kompletności ID zawodników, przewidywanego/potwierdzonego składu przed cutoff. Nie używać końcowego składu jako historycznej cechy przedmeczowej. |
| Kontuzje i zawieszenia | R11 wpisane jako możliwe źródło Soccer Data, bez wykonanej próbki absencji; #228 STAGES = stats/details/shotmap/lineups, bez injuries | Nie ma potwierdzonej kompletnej historii absencji w badanym zakresie. Nie mylić braku danych z zerem absencji. |
| Rzeczywisty odpoczynek/zagęszczenie | Czas od kickoff nie reprezentuje wszystkich pucharów, podróży, czasu od końca ani sparingów. A7 i T11 zakres ligowy, kompletność wszystkich rozgrywek nieudowodniona | Potencjalnie nowa cecha dopiero po osobnym indeksie terminarza wszystkich istotnych rozgrywek i dowodzie czasu. Nie dodawać duplikatu rest-days. |

### 1a. Rzeczywisty ponowny odczyt raportu CatBoost #144

Head `d5d52232021ff81f09963025b2e14abdab38dd57`, plik `docs/audits/CATBOOST_ABC_FULL_RESULTS_2026-11-03.json.gz`, blob `062bec164a53761e04f4d50d21e8c193efdf2f52`. SHA256 pliku `2dabaacba0830087e4e23984afa38c8fb0a45e99608ea7ae49b54b0da1469e33`; ponownie zweryfikowany canonical report digest `c22367973c4c0ea247b2109edd03d4b18d38bd54e7f1cabe21841cbb3a7c7939`. Obie cechy num:home_days_since_last_kickoff / num:away_days_since_last_kickoff wybrane 12/12 fitów A/B/C, missing_fraction=0 dla obu pól w TRAIN i EVAL dla każdego wariantu i podziału.

| Podział | TRAIN | EVAL | Obie cechy selected A/B/C | Brak obu pól |
|---|---:|---:|---|---|
| WF1 | 4280 | 640 | 3/3 | 0 |
| WF2 | 4920 | 746 | 3/3 | 0 |
| WF3 | 5666 | 839 | 3/3 | 0 |
| VALID | 6505 | 942 | 3/3 | 0 |

3167 odrębnych EVAL (T14 potwierdził distinct ID), 942 VALID. To ponowna kontrola metadanych historycznego fitu, nie odrębna ablacja cechy odpoczynku, nie dowód jej przewagi i nie oryginalny PIT. Nie porównywać ze świeżą niezależną próbą. Kod używa różnicy cutoff − kickoff ostatniego zaakceptowanego meczu, nie końca ostatniego meczu. Przy braku poprzednika NULL + missing, nie 0.

### 1b. Katalog i rzeczywista próbka Soccer Data (R11b/c, nie powtórzony)

Rejestr 16.12: autoryzowany katalog deklarował `lineups` 306/306 w każdym z 23/24, 24/25, 25/26 (918/918 deklarowane). Pilot 12 GET, 3/3 z sędzią i played XI. Liczba katalogowa nie dowodzi 918 rzeczywistych zapisów lokalnych, pełnego pokrycia sędziów, statusu planu, ani dostępności przedmeczowej. Ostatni faktyczny odczyt R11f dotyczył statystyk, nie sędziów/składów. Nie ponawiano katalogu ani pobrania pilota.

Kod #228 head `7e291e984952e4196a999fa253c24d680c2636cd`: `scripts/kb3_soccer_data_schema.py` blob `b63970f7626788644be5b767d011fabd8c368684`, `scripts/kb3_soccer_data_collector.py` blob `e85a80e8461be392a7f004b4c910ab6e96975f57`. Kolektor wiąże accepted checkpoint z receipt i raw SHA, normalizuje jedynie fixture dla detail; roster type=played. LEGACY_LOCAL_FILE ma observed_utc=NULL; mtime nie dowodzi pierwszej publikacji. LIVE_GET ma observed_utc, ale finished detail/played lineup nie dowodzą stanu przed meczem. Zachować raw tylko lokalnie, nie odczytywać/kopiować do repo.

## 2. Nowa kontrola prywatnego cache, bez sieci sportowej

`research/t15/kb3_t15_pol_context_audit.py` (blob `ddb820a92d32ff360c1af5d0c89728c68464dd24`), `research/t15/test_kb3_t15_pol_context_audit.py` (blob `cffb966abb9362b39b16357c97e4974a40349122`). Odczyt używa niezmienionego, przypiętego schematu #228; nie duplikuje kolektora ani nie importuje modułu wykonującego GET.

- Read-only SQLite mode=ro, PRAGMA query_only=ON, snapshot transaction. Wymaga zweryfikowanego checkpointu katalogu POL; jawna allowlista 2023/24–2025/26. Źródło listy to wyłącznie POL endpoint historyczny i season ID ze zweryfikowanego katalogu; obsługuje pilot i paginację. SHA raw i tożsamość list/fixture, odrębność stron i sezonów, size/paginacja oraz raw/normalized zgodność. Nie odczytuje rekordów ENG/UCL ani 2026/27.
- Weryfikacja detail, lineups i ewentualnego stats dla native referee ID. Liczy stable ID tylko przy oczekiwanym wzorcu referee_; inne formaty i same nazwy raportowane jako osobne kategorie (nie zakładać, że dostawca zawsze zwraca ten format; wynik może wymagać doprecyzowania schema). Liczy także referee hints w już zapisanych listach i konflikty list/detail, bez łączenia po nazwie. Pole stats z oboma integer fouls/yellow to surowa dostępność, nie zgodność definicji operatora. 
- Odrębnie late observed, clock unknown, wczesny finished/played conflict; żadna z tych obserwacji nie staje się historycznym PIT. Licznik PREMATCH_CERTIFIED=0 oznacza zakres dowodu programu, nie twierdzenie że dostawca nigdy nie udostępnia takich danych. Absencje NOT_AUDITED, nie liczba 0. 
- Tylko agregaty sezonowe, bez ID/nazw/zawodników/kluczy/raw. Błędy integralności zatrzymują odczyt; surowe dane nie są drukowane. Puste/skąpe archiwum jest wynikiem z licznikami, a nie zaliczoną przewagą modelu. Pliki źródłowe/testy izolowane od pętli i produkcji.
- Rzeczywisty test wykonany na 13 syntetycznych przypadkach: 13/13 PASS (poprawna late próbka, brak sezonu, uszkodzony SHA, błędna tożsamość, brak checkpointu, legacy unknown clock, early finished conflict, zła lineup identity, nazwa nie jest ID, conflicting ID, poza POL, read-only z niezmienionym SHA db, list/detail niespójny referee ID). Nie uruchomiono na prywatnej bazie właściciela. Oczekujemy `T15_POL` × 3, `T15_PREMATCH_REFEREE_CERTIFIED`, `T15_PREMATCH_LINEUP_CERTIFIED`, `T15_ABSENCE_HISTORY`, końcowe `T15_POL_CONTEXT_READ_ONLY_PASS` lub jawny `T15_BLOCKED`.
- Uruchomienie: w drugiej sesji UserLAnd pobrać z zatwierdzonego commit T15 skrypt audytu, a z pinned #228 powyższy schemat jako `kb3_soccer_data_schema.py` do wspólnego katalogu mktemp, sprawdzić `git hash-object` dla obu SHA, uruchomić `PYTHONDONTWRITEBYTECODE=1 "$HOME/KB3/venv/bin/python" "$d/kb3_t15_pol_context_audit.py"`. Domyślny odczyt `~/KB3/private/soccer-data/history.sqlite`. Nie uruchamiać collect/autorun, nie zatrzymywać R13 ani P0. Wymagany rzeczywisty zrzut agregatów do zamknięcia T15-local.

## 3. Jeden kandydat do dalszego badania, nie nowy trening

Proponowana kolejność po realnych licznikach: **sędzia dla fauli**, nie jednocześnie sędzia+skład+absencje+rest. Najpierw sprawdzić, czy już zapisane listy i details zawierają stabilne ID, rozstrzygnąć konflikty i pokrycie. Jeśli wystarczają, nie pobierać duplikatów. Jeśli nie: wyłącznie braki POL historycznych details przypiętych do zweryfikowanej listy, zapis w izolowanej kampanii z istniejącym ledgerem; żadnych zapytań OddsPapi. Szacować liczbę braków dopiero z odczytu, nie 918 z automatu. Właściciel deklaruje dostępność Soccer Data i PitchAPI; istniejące techniczne kontrole limitów i zakres autoryzacji zachować. Nie uruchamiać historycznego kolektora do uzyskania danych pre-match; on akceptuje tylko finished.
 
Cechę zbudować wyłącznie z wcześniejszych meczów tego samego sędziego, powiązanych właściwym native ID, z prawdziwymi dostępnymi przed cutoff wynikami, bez globalnego career average obejmującego przyszłość. Oddzielny prospectively captured snapshot przypisania sędziego do celu przed kickoff−90 min, nie inferred final official. Re-use poisson/NB/R13 i istniejące receipt, nie zmieniać R13. Na świeżej, z góry zapisanej wspólnej próbie parowane baseline vs wariant jednej cechy, LL/Brier, coverage, min liczebność i co najmniej 7 pełnych ISO weeks zgodnie z formalnym planem (wymóg osobnej oceny nadal obowiązuje); train/valid chronologiczne, żadnego fitu lub nominacji na już obejrzanym holdout. Rekomendacja robocza, nie zatwierdzony eksperyment ani potwierdzona korzyść. Składy: oddzielić predicted/confirmed/played i timestamp; rzeczywisty cutoff nieprzesuwany po to by zdobyć XI. Absencje: wersjonowane daty i status, missing != 0, ewentualny źródłowy pilot po planie; przypadki retrospective nie PIT.

T16 odczytowy przegląd istniejącej kalibracji może postępować po zamknięciu lokalnych liczników T15; żadna nowa kalibracja/ensemble bez kwalifikowanych, niezależnych par. T15 nie wymaga czekania na nowy trening tylko na faktyczny odczyt.

**Nie wykonano żadnych zapytań do sportowego API, nowych fitów, workflow dispatch, zmian limitów, modeli, konfiguracji produkcji, P0/R13 ani chronionego ENG TEST.** Uaktualniono dokumentację i izolowany kod research. Status operacyjny loops nie był w tym kroku odczytywany.

## 4. Odbiór rzeczywisty — 23.12.2026, 14:09 CET (UserLAnd, zrzut właściciela)

**T15_POL_CONTEXT_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION.** Uruchomiono skrypt z commitu `172350b3c1163534fb97fe64c142106683fcdb89`, po dwóch sprawdzonych Git blob SHA (audyt ddb820a92d32ff360c1af5d0c89728c68464dd24, schema b63970f7626788644be5b767d011fabd8c368684). Odczyt wszystkich trzech sezonów potwierdzony na ekranie. To dowód odczytu przedstawionego przez właściciela, nie bezpośredni dostęp asystenta do prywatnej bazy.

| Sezon | Catalog finished | Verified list fixtures | Canonical pages | Detail receipt / no receipt | Referee native ID / with fouls + yellows | Played lineup / no receipt |
|---|---:|---:|---:|---:|---:|---:|
| 2023/24 | 306 | 306 | 4/4 | 1/305 | 1/1 | 1/305 |
| 2024/25 | 306 | 306 | 4/4 | 1/305 | 1/1 | 1/305 |
| 2025/26 | 306 | 306 | 4/4 | 1/305 | 1/1 | 1/305 |
| Razem | 918 | 918 | 12/12 | 3/915 | 3/3 | 3/915 |

- Każdy sezon: distinct_native_referee_ids=1 (nie sumować jako 3 odrębne osoby między sezonami), all 1 detail_clock_unknown i 1 lineup_clock_unknown; observed_late=0 i early conflict=0 nie oznaczają dowodu czasu. List referee_id/name_or_text_only/id_without_detail/id_conflict i list_detail_referee_id_conflict=0 we wszystkich sezonach; referee_name_or_text_only/other_id_shape/missing/other_shape=0 w tych 3 zaakceptowanych details.
- PREMATCH_REFEREE_CERTIFIED=0, PREMATCH_LINEUP_CERTIFIED=0; ABSENCE_HISTORY NOT_AUDITED_NO_SUPPORTED_COLLECTOR_ENDPOINT. Zbieżność ref + fouls/yellows nie jest dowodem operatora ani okresu 90' dla wszystkich pól.
- Zatwierdzony odczyt inwentaryzacji: **T15_SOURCE_REUSE_AND_LOCAL_POL_COUNTS_COMPLETE_READ_ONLY**. Nie zalicza to modelu, nowych cech, formalnego PIT, bramek 16/17 ani kroków formalnych poza obecnym 15/29.
- REAL delta: 915 brakujących historycznych detail receipts i 915 brakujących historycznych lineups (nie są to 1830 obowiązkowe zapytania). Brak danych sędziego w istniejących listach. Reuse 918 list/12 stron, 3 details i 3 lineups; nie powtarzać katalogu/pilota/pełnych stats. Proponowany przyszły scope tylko referee details, max 915 unikalnych brakujących historycznych ID przed ewentualnymi kontrolami technicznymi, 305/sezon. Nie jest to potwierdzenie, że wszystkie odpowiedzi zawierają sędziego. Przed pozyskaniem sprawdzić istniejący #228 plan/reservations, rozważyć jedną małą partię nowych brakujących ID i audyt kształtu pola (nie 3 wcześniej pobrane); dopiero potem decyzja o rozszerzeniu. Nie pobierać teraz 915 lineups: played nie rozwiązuje problemu pre-cutoff; absencje pozostają osobne. Potrzebny jest również nowy prospektywny snapshot assignment przed cutoff; sam historyczny details backfill nie wystarcza do certyfikacji. Nie używać bieżących globalnych sum kariery jako cechy dawnych spotkań. 
- Deklaracja właściciela, że inne API dostępne a ograniczenia budżetowe dotyczą OddsPapi, nadal obowiązuje jako deklaracja, nie zmiana guardów. Nie wykonano dodatkowego GET API sportowego, nie aktywowano kolektora/fitów, nie ponawiano Step17/Watchdog/Recovery, nie zmieniano P0/R13.
- **T16 READY wyłącznie do odczytowego przeglądu** już istniejących kalibratorów i ensemble (#201/T05/T06 i właściwe raporty rynkowe). Nie trenować nowych kalibratorów bez oddzielnego FIT/VALID/review i niezależnej próby. Prace nad przyszłym dowodem sędziego pozostają osobną zależnością badawczą, nie blokują odczytowego T16.
