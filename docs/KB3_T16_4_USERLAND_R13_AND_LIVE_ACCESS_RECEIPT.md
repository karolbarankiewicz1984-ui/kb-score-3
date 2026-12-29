# T16.4 — odbiór kickoffu R13 i odczyt uprawnień P0/R13

Podstawa badawcza `bf0b2c941db6339c798f204c3e9452a02219cdc5`. Odbiór konfliktów kickoffu pochodzi z UserLAnd z 28.12.2026 i został zgłoszony przez właściciela. Odbiór efektywnych uprawnień żywych P0/R13 pozostaje zablokowany dla wszystkich ośmiu lig. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#odbiór-rozbieżności-kickoffu-i-zegarów--userland-28122026) · [Plan odbioru](KB3_T16_4_P0_R13_TRAIN_EVAL_ACCEPTANCE_PLAN.md)

## Odbiór 29.12.2026, 07:42 CET

Właściciel zgłosił dla `0b3df6a92c93de1206d239964c991815cecd3631` zgodny SHA256 runnera, `R13_MATCHED_PID_COUNT=0` i `LOCAL_PROJECTION_UNVERIFIED`. W odczycie `projection_report` (linia 542) `read_bounded` zatrzymał się na `FILE_LIMIT` (linia 56) po przekroczeniu 16 MiB. Błąd wystąpił przed weryfikacją SHA256 i zakresu projekcji.

Runner czyta ten sam plik `~/KB3/t16-4-r13-kickoff-research/retained-20261228-id-only-v1.json` przez jeden deskryptor, porcjami po 64 KiB. Limit pliku wynosi 128 MiB. Pojedyncza wartość dekodowana w całości ma limit 256 Ki znaków JSON. Tablice meczów, dowodów, harmonogramów i indeksów są przetwarzane po elementach. Kanoniczny SHA256 ciała jest liczony przy odczycie zgodnie z kolejnością kluczy zapisaną przez producenta pliku. Runner sprawdza właściciela i tryb katalogu oraz pliku, pojedynczy link, tożsamość ścieżki i stabilność metadanych deskryptora i katalogu. Zachowuje kontrole zasięgu receipt, ról, unikalności meczów i deklarowanego pinu eksportu. Pole `projection_bytes` pokaże rozmiar zaobserwowany na telefonie, a `reason` rozróżni m.in. `FILE_LIMIT`, `FILE_CHANGED` i `PROJECTION_SHA256_MISMATCH`. Przy odmowie pozostaje kwarantanna. Do ponownego odbioru służy wyłącznie czytnik poniżej.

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

Cloud nie ma kopii projekcji. Po `LOCAL_PROJECTION_PIN_AND_RECEIPT_SCOPE_MATCH` runner wypisze `esp_unresolved` osobno dla 11 przypadków niedostatku dowodów i 3 konfliktów. Liczy braki list sprzed kickoffu, braki dwóch różnych zapowiedzi z tego samego zasobu, braki i sprzeczności list końcowych oraz brak powiązania końcowego terminu z wcześniejszą listą tego samego zasobu. Oznacza też przypadki z dokładnie dwoma kandydatami oddalonymi o godzinę lub dwie. Liczniki mogą się pokrywać. Różnica czasu wyznacza przypadki do sprawdzenia oryginalnego zapisu strefy i parsera. Raport zawiera deklarowany pin eksportu, a jego zgodność z oryginałem pozostaje odrębnym dowodem.

W dalszym przeglądzie lokalnym dla każdego z 14 meczów zestawić po natywnym ID zachowane listy tego samego zasobu, ich czasy obserwacji i utrwalenia na hoście oraz listę `finished` dla tego samego terminu. Szukać wcześniejszej i późniejszej zapowiedzi sprzed kickoffu oraz późniejszego, zgodnego potwierdzenia zakończenia. Dla trzech konfliktów porównać sprzeczne terminy z zachowanym zapisem źródłowym `raw`, jawnym offsetem i wersją parsera. Jeśli łańcuch jest kompletny, ponownie sprawdzić cutoff R13 i T16.4 od najwcześniejszego właściwego terminu, dojrzałość od potwierdzonego terminu końcowego i kolejność historii dla każdego zależnego wystąpienia. Brak dowodu utrzymuje kwarantannę 14 meczów oraz zależnych prognoz. Odbiór odczytu pozostawia w mocy 10 wykluczeń GER i trzy historyczne kwarantanny FRA/POL. [Reguły chronologii i zegarów](KB3_T16_4_R13_KICKOFF_REVIEW_2026-12-28.md)

## Odczyt żywych P0/R13

| Dowód | Co zbiera runner | Co pozostaje do odbioru |
|---|---|---|
| Tożsamość wykonania | Rozpoznane skrypty, powiązanie z dokładną ścieżką konfiguracji P0, potomkowie, znani przodkowie harmonogramu, liczność grup, relacje efektywnych UID/GID i FSUID/FSGID, liczniki capabilities, seccomp i kontekstu LSM. Weryfikuje tożsamość procesu i stabilność obserwacji z dwóch odczytów. | Kompletność launcherów, harmonogramów i krótkotrwałych procesów. Porównanie cwd i plików z faktycznie załadowaną rewizją. |
| Przestrzenie, rewizja i magazyny | Agregaty widocznych namespace i montowań, pin HEAD i pliku entrypointu na dysku, gdy można powiązać checkout. Metadane typów plików, kopii, cache, baz, WAL/SHM, archiwów, historii, freeze, settlementów, eksportów i obecności POSIX ACL w ograniczonych katalogach P0/R13 oraz cache źródłowym. | Autorytatywne reguły ACL/LSM dla każdej tożsamości i wszystkie magazyny poza tym zakresem, zewnętrzne kopie, widoki i zasady retencji. |
| Deskryptory i źródła | Liczniki trybów otwartych deskryptorów, kategorii danych i transportu Unix/IP, gdy można dopasować inode do tablic proc. Obecność kategorii argumentów źródłowych R13. | Uprawnienia dostawcy, role brokera, rzeczywiste pochodzenie odziedziczonych i przekazanych deskryptorów, nieaktywne ścieżki awaryjne. |
| Granica brokera | `DIRECT_DATA_PATH_DESCRIPTOR_OBSERVED` wskazuje otwarty uchwyt do ścieżki zaklasyfikowanej jako związana z danymi. `EXCLUSIVE_BROKER_ACCESS_UNPROVEN` utrzymuje blokadę także przy braku takiego uchwytu w próbce. | Właścicielski dowód ograniczenia gniazd i widoków, zakresów źródeł oraz zgodność izolowanej repliki z żywym wdrożeniem na aktualnych pinach. |

Metadane prywatnych ścieżek, PID, argumenty uruchomienia, nazwy gniazd i adresy pozostają lokalne. Raport wypisuje tylko agregaty, piny i statusy. Runner nie odczytuje `/proc/*/environ`, nie otwiera zawartości baz lub cache, nie łączy się z usługami i nie wysyła sygnałów. Odczyt zawartości plików jest ograniczony do metadanych proc, konfiguracji do wskazania stanu P0, rozpoznanego pliku kodu i zachowanej projekcji. Dopuszczone polecenie Git sprawdza lokalny HEAD. Widoczność w proc pod UserLAnd/PRoot może być częściowa. `NO_STABLE_PROCESS_OBSERVED` obejmuje także brak widocznej pętli w oknie próby. Opcjonalne flagi `--p0-pid` i `--r13-pid` pozwalają dodać znany właścicielowi PID działającej pętli. Przypisanie bez potwierdzonego entrypointu lub konfiguracji jest oznaczane jako niepowiązane.

## Diagnostyka R13 i warunki późniejszego wznowienia

Kod z 07:42 pomijał `kb3_r13_shadow_cycle_userland.sh`. W udokumentowanym launcherze proces Pythona pracuje tylko w trakcie cyklu, a między cyklami pozostają launcher i `sleep 3600`. Nowy odczyt rozpoznaje launcher i raportuje go jako `live.roles.R13.matched_cycle_launcher_roots`. Warto porównać ten licznik z `matched_roots`, `processes.OBSERVED` i `live.unobserved_proc_entries`. Zero w pojedynczej próbce może wynikać z zakończenia procesu, niepełnej widoczności `/proc`, opakowania komendy przez inny launcher lub przerwy między obserwacjami. [Przypięty launcher](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/5a53ee364d81d228243b444db399519e1db5656c/scripts/kb3_r13_shadow_cycle_userland.sh)

1. W drugiej sesji tego samego UserLAnd sprawdzić lokalnie launcher, proces cyklu i ich pochodzenie. Gdy widać jedną żywą pętlę lub aktywny cykl, pozostawić je w ruchu. Przy niepełnym `/proc` porównać z lokalnym `ps` w sesji właściciela i ponowić wyłącznie odczyt. Brak zgodności pozostawia stan nieustalony.
2. Porównać czas ostatniego `R13_CYCLE_READY`, `R13_NEXT_CYCLE_IN_3600_SECONDS` albo pierwszego błędu w zachowanym logu z zamknięciem sesji, restartem urządzenia i dostępną historią zakończeń aplikacji w Androidzie. Jawny ślad systemowy może wskazać zatrzymanie przez Androida lub pod presją pamięci. Przerwa w logu sama nie wskazuje przyczyny. Launcher ma `set -e`, więc także błąd cyklu lub brak unikalnego wejścia może zakończyć pętlę.
3. Przed decyzją wznowienia potwierdzić brak aktywnego launchera i workera z sesji właściciela. Sprawdzić istniejącą rewizję i piny launchera, entrypointu, protokołu, wejść, zamrożeń, rozliczeń i zachowanych archiwów. Użyć wcześniejszego odczytowego odbioru R13 z blokadą współdzieloną. Gdy zgłosi `R13_DIAG_CYCLE_BUSY_RETRY_LATER`, poczekać na naturalny koniec cyklu. Zachować plik blokady, cache, dowody i księgi także po przerwaniu procesu. [Wcześniejszy odczyt R13](KB3_T03_LEDGER_RECONCILIATION_2026-12-23.md#odbiór-telefonu--druga-sesja-userland)
4. Ewentualny start wymaga osobnej decyzji właściciela. Po pozytywnym odczycie uruchomić ręcznie tylko jedną instancję zatwierdzonego, przypiętego launchera w jego istniejącym prywatnym stanie, z zachowaniem blokady cyklu. Oryginalny launcher ma opcje odświeżenia istniejącego źródła GitHub i publikacji następnego freeze R13, więc tej komendy nie zawiera odczyt poniżej. Po pierwszym cyklu sprawdzić `R13_CYCLE_READY`, zgodność receipt i brak duplikatów, a po 3600 s potwierdzić utrzymanie jednej pętli. Jeśli Android kończy sesję, zachować prywatny log i przy osobnym wznowieniu utrzymać sesję na pierwszym planie na czas tego odbioru. Brak poświadczenia cyklu nie uzasadnia uruchomienia drugiej instancji.

**Bramka odbioru:** BEL, ESP, FRA, GER, ITA, NED, POL i TUR mają status `BLOCKED`. Dowód wymaga jeszcze kompletnych praw dostępu przed pobraniem i po dojrzałości, dopasowania syntetycznych prób do rzeczywistych entrypointów i niezmienionych reguł wdrożenia, pinu rosteru, sprawdzenia rozłączności i PIT. Stan wdrożenia izolacji nie został potwierdzony. Rezerwacje TRAIN/EVAL pozostają zamknięte, a kalibracja nie jest dopuszczona.

## Jedno polecenie na UserLAnd

Uruchom w istniejącym klonie `kb-score-3` na telefonie. Polecenie pobierze wyłącznie wskazaną gałąź z GitHub i sprawdzi, czy przypięty commit do niej należy. Po weryfikacji SHA256 wykona z pamięci dokładnie kod z tego commitu. Git zapisze pobrane obiekty i `FETCH_HEAD`. Runner wypisze jedną linię JSON i zwróci kod `3`, który oznacza utrzymanie blokady T16.4 także po udanym odczycie projekcji. Do przekazania wystarczy linia JSON.

```bash
bash -c '
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
ref=563fcae9600b066d85b33a5e284e5abaed0565e0
git fetch --quiet --no-tags --no-recurse-submodules https://github.com/karolbarankiewicz1984-ui/kb-score-3.git refs/heads/research/t16-4-append-only
git merge-base --is-ancestor "$ref" FETCH_HEAD || { printf "%s\n" T16_RESEARCH_REF_MISMATCH >&2; exit 2; }
runner=$(git cat-file blob "$ref:research/t16/p0_r13_live_access.py")
pin=$(printf "%s\n" "$runner" | sha256sum)
test "${pin%% *}" = 4aee155bf4d1531212bf9b50f924c117d1e202c0f5adbd40843a30b780ced479 || { printf "%s\n" T16_RUNNER_PIN_MISMATCH >&2; exit 2; }
printf "%s\n" "$runner" | "$HOME/KB3/private/laliga-venv-128/bin/python" -I -B - --code-ref "$ref"
'
```

## Weryfikacja offline i zakres zmian

86 testów offline oraz 23 istniejące testy izolacji Linux z syntetycznymi danymi zakończyły się PASS. W tym 14 testów runnera obejmuje poprawną projekcję powyżej 16 MiB, odmowę przy nowym limicie i błędnym SHA256, podmianę pliku, uprawnienia, linki, duplikaty, zakres receipt oraz wykrycie launchera R13 w przerwie między cyklami. Osobny odczyt całym runnerem syntetycznego pliku o wielkości 130 034 594 B (124,0 MiB) w Cloud uzyskał PASS przy szczytowym RSS 13 888 KiB. Rzeczywisty rozmiar i wynik odczytu prywatnego pliku oraz stan R13 pozostają do potwierdzenia w UserLAnd.

Zmiany obejmują rejestr, ten raport i kod testowy na `research/t16-4-append-only`. Odbiór nie dodał wyników ani rezerwacji i nie wykonał operacji na procesach P0/R13, produkcji, HOLDOUT50, ENG TEST, sportowym API, treningach ani promocjach.
