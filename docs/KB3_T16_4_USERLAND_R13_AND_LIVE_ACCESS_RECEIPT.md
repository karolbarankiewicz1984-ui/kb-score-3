# T16.4 — odbiór kickoffu R13 i odczyt uprawnień P0/R13

Podstawa badawcza `bf0b2c941db6339c798f204c3e9452a02219cdc5`. Odbiór konfliktów kickoffu pochodzi z UserLAnd z 28.12.2026 i został zgłoszony przez właściciela. Odbiór efektywnych uprawnień żywych P0/R13 pozostaje zablokowany dla wszystkich ośmiu lig. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#odbiór-rozbieżności-kickoffu-i-zegarów--userland-28122026) · [Plan odbioru](KB3_T16_4_P0_R13_TRAIN_EVAL_ACCEPTANCE_PLAN.md)

## Kickoff, cutoff i dojrzałość

| Status harmonogramu | Mecze | Wystąpienia |
|---|---:|---:|
| DOCUMENTED_KICKOFF_CHANGE | 19 | 69 |
| DOCUMENTED_POSTPONEMENT | 8 | 19 |
| INSUFFICIENT_EVIDENCE | 11 | 48 |
| SOURCE_CONFLICT | 3 | 12 |
| Rozstrzygnięte | 27 | 88 |
| Nierozstrzygnięte, wszystkie ESP | 14 | 60 |
| Wszystkie konflikty kickoffu | 41 | 148 |

Łącznie **288/302 różnych meczów oraz 746/806 wystąpień** ma potwierdzoną tożsamość lub wyjaśnioną chronologię harmonogramu. Pełny PIT wymaga osobnego dowodu dla każdego użytego wystąpienia.

| Kontrola cutoffu | PASS | FAIL |
|---|---:|---:|
| Oryginalny R13, według zapisanego kickoffu | 148/148 | 0/148 |
| Wcześniejszy kickoff, reguła R13 | 138/148 | 10/148 |
| Wcześniejszy kickoff, reguła T16.4 | 138/148 | 10/148 |

W obu konserwatywnych kontrolach wszystkie 10 FAIL wystąpiło w GER, w tym 6 `HISTORY_FEATURE` i 4 `SETTLED`. Zrewidowana dojrzałość `HISTORY_FEATURE` obejmuje 66 zweryfikowanych wystąpień i 60 z nierozstrzygniętym kickoffem. W `SETTLED` zweryfikowano 22. `history_order` dotyczy 126 wystąpień historii: 27 `PRESERVED` i 99 `UNRESOLVED`. To osobne kontrole, więc pozytywna dojrzałość nie uchyla FAIL cutoffu. [Reguły zegarów](KB3_T16_4_R13_KICKOFF_REVIEW_2026-12-28.md#wpływ-na-historię-cech-i-rozliczenia)

## Pozostałe 14 przypadków ESP

| Dostępny dowód | Wniosek badawczy |
|---|---|
| 11 meczów i 48 wystąpień `INSUFFICIENT_EVIDENCE` | Zgłoszony odbiór nie wykazał wystarczającej chronologii. Rozstrzygnięcie wymaga zachowanych list sprzed właściwych terminów, powiązania z tym samym źródłem i zgodnej obserwacji zakończenia. |
| 3 mecze i 12 wystąpień `SOURCE_CONFLICT` | Źródła podają sprzeczne terminy. Zachowana dokumentacja odbioru nie daje podstaw do wyboru jednej wersji ani potwierdzenia błędu strefy czasowej. |

Kwarantanna badawcza obejmuje 14 meczów ESP, 60 wystąpień i zależne prognozy. Wykluczenia zastosowane z powodu 10 konserwatywnych FAIL w GER również obowiązują. Podane liczby wystąpień nie są liczbą odrębnych prognoz. Statusy istniejących danych produkcyjnych wynikają z dotychczasowych rejestrów.

Cloud nie ma kopii `~/KB3/t16-4-r13-kickoff-research/`. Dlatego powyższa analiza jest ograniczona do grup z odbioru właściciela. Szczegółowy odczyt na UserLAnd porównuje istniejącą, właścicielską projekcję i jej pin ze zgłoszonym zakresem. Dla każdej z dwóch grup nierozstrzygniętych ESP zlicza przypadki bez listy utrwalonej przed kickoffem, bez dwóch różnych terminów zapisanych w tym samym źródle, bez czasowo powiązanej listy końcowej oraz ze sprzecznymi terminami list końcowych. Liczniki mogą się pokrywać. Raport pokazuje deklarowany pin eksportu z projekcji. Weryfikacja rzeczywistych bajtów pierwotnego eksportu pozostaje częścią wcześniejszej procedury. Brak pliku albo rozbieżność zachowują kwarantannę. Odczyt nie wywołuje odszyfrowywania, odbudowy projekcji ani tworzenia rozliczeń. [Poprzednia procedura](KB3_T16_4_R13_KICKOFF_REVIEW_2026-12-28.md)

## Odczyt żywych P0/R13

| Dowód | Co zbiera runner | Co pozostaje do odbioru |
|---|---|---|
| Tożsamość wykonania | Rozpoznane skrypty, powiązanie z dokładną ścieżką konfiguracji P0, potomkowie, znani przodkowie harmonogramu, liczność grup, relacje efektywnych UID/GID i FSUID/FSGID, liczniki capabilities, seccomp i kontekstu LSM. Weryfikuje tożsamość procesu i stabilność obserwacji z dwóch odczytów. | Kompletność launcherów, harmonogramów i krótkotrwałych procesów. Porównanie cwd i plików z faktycznie załadowaną rewizją. |
| Przestrzenie, rewizja i magazyny | Agregaty widocznych namespace i montowań, pin HEAD i pliku entrypointu na dysku, gdy można powiązać checkout. Metadane typów plików, kopii, cache, baz, WAL/SHM, archiwów, historii, freeze, settlementów, eksportów i obecności POSIX ACL w ograniczonych katalogach P0/R13 oraz cache źródłowym. | Autorytatywne reguły ACL/LSM dla każdej tożsamości i wszystkie magazyny poza tym zakresem, zewnętrzne kopie, widoki i zasady retencji. |
| Deskryptory i źródła | Liczniki trybów otwartych deskryptorów, kategorii danych i transportu Unix/IP, gdy można dopasować inode do tablic proc. Obecność kategorii argumentów źródłowych R13. | Uprawnienia dostawcy, role brokera, rzeczywiste pochodzenie odziedziczonych i przekazanych deskryptorów, nieaktywne ścieżki awaryjne. |
| Granica brokera | `DIRECT_DATA_PATH_DESCRIPTOR_OBSERVED` wskazuje otwarty uchwyt do ścieżki zaklasyfikowanej jako związana z danymi. `EXCLUSIVE_BROKER_ACCESS_UNPROVEN` utrzymuje blokadę także przy braku takiego uchwytu w próbce. | Właścicielski dowód ograniczenia gniazd i widoków, zakresów źródeł oraz zgodność izolowanej repliki z żywym wdrożeniem na aktualnych pinach. |

Metadane prywatnych ścieżek, PID, argumenty uruchomienia, nazwy gniazd i adresy pozostają lokalne. Raport wypisuje tylko agregaty, piny i statusy. Runner nie odczytuje `/proc/*/environ`, nie otwiera zawartości baz lub cache, nie łączy się z usługami i nie wysyła sygnałów. Odczyt zawartości plików jest ograniczony do metadanych proc, konfiguracji do wskazania stanu P0, rozpoznanego pliku kodu i zachowanej projekcji. Dopuszczone polecenie Git sprawdza lokalny HEAD. Widoczność w proc pod UserLAnd/PRoot może być częściowa. `NO_STABLE_PROCESS_OBSERVED` obejmuje także brak widocznej pętli w oknie próby. Opcjonalne flagi `--p0-pid` i `--r13-pid` pozwalają dodać znany właścicielowi PID działającej pętli. Przypisanie bez potwierdzonego entrypointu lub konfiguracji jest oznaczane jako niepowiązane.

**Bramka odbioru:** BEL, ESP, FRA, GER, ITA, NED, POL i TUR mają status `BLOCKED`. Dowód wymaga jeszcze kompletnych praw dostępu przed pobraniem i po dojrzałości, dopasowania syntetycznych prób do rzeczywistych entrypointów i niezmienionych reguł wdrożenia, pinu rosteru, sprawdzenia rozłączności i PIT. Stan wdrożenia izolacji nie został potwierdzony. Rezerwacje TRAIN/EVAL pozostają zamknięte, a kalibracja nie jest dopuszczona.

## Jedno polecenie na UserLAnd

Uruchom w istniejącym klonie `kb-score-3`. Polecenie pobierze wyłącznie referencję badawczą z GitHub, sprawdzi SHA256 kodu i wykona go z pamięci. Git zapisze pobrane obiekty i `FETCH_HEAD` w tym klonie. Runner wypisze jedną linię JSON i zakończy się kodem `3`, gdy blokada pozostaje. Do przekazania wystarczy ta linia. Brak JSON oznacza, że procedura zatrzymała się przed wygenerowaniem raportu.

```bash
bash -c '
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
git fetch --quiet --no-tags --no-recurse-submodules origin refs/heads/research/t16-4-append-only
ref=$(git rev-parse --verify "FETCH_HEAD^{commit}")
runner=$(git cat-file blob "$ref:research/t16/p0_r13_live_access.py")
pin=$(printf "%s\n" "$runner" | sha256sum)
test "${pin%% *}" = 9359f3e9060a81178c17f533c3399cf4fd894bde343f10b6884bc05c2e43d6cd || { printf "%s\n" T16_RUNNER_PIN_MISMATCH >&2; exit 2; }
printf "%s\n" "$runner" | "$HOME/KB3/private/laliga-venv-128/bin/python" -I -B - --code-ref "$ref"
'
```

## Weryfikacja offline i zakres zmian

`python3 -B -m unittest -v research.t16.test_p0_r13_live_access` zakończył 7/7 testów. Zakres obejmuje rzeczywisty proces syntetyczny z otwartą atrapą bazy i gniazdem Unix, potomków, zmianę tożsamości PID, prywatny zakres inwentarza, brak lub zmianę projekcji, redakcję i blokadę operacji zapisu oraz sieci w runnerze. Cloud odrzucił tworzenie interfejsu loopback w nowej przestrzeni sieciowej `bubblewrap`, więc w tej instancji nie przeprowadzono odbioru równoważnej izolacji. Wcześniejsze testy projektu zachowują swój udokumentowany zakres.

Zmiany obejmują rejestr, ten raport i kod testowy na `research/t16-4-append-only`. Odbiór nie dodał wyników ani rezerwacji i nie wykonał operacji na procesach P0/R13, produkcji, HOLDOUT50, ENG TEST, sportowym API, treningach ani promocjach.
