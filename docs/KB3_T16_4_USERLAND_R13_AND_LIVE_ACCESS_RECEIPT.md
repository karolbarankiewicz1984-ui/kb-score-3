# T16.4 — odbiór kickoffu R13 i odczyt uprawnień P0/R13

Podstawa badawcza `bf0b2c941db6339c798f204c3e9452a02219cdc5`. Odbiór konfliktów kickoffu pochodzi z UserLAnd z 28.12.2026 i został zgłoszony przez właściciela. Odbiór efektywnych uprawnień żywych P0/R13 pozostaje zablokowany dla wszystkich ośmiu lig. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#odbiór-rozbieżności-kickoffu-i-zegarów--userland-28122026) · [Plan odbioru](KB3_T16_4_P0_R13_TRAIN_EVAL_ACCEPTANCE_PLAN.md)

## Odbiór wznowienia R13 w UserLAnd, 29.12.2026, 09:20 CET

Właściciel zatwierdził wznowienie jednej godzinowej pętli R13 z trwałym logiem `r13-cycle.log` i przekazał wynik rzeczywistego odbioru w UserLAnd.

| Kontrola | Dowód przekazany przez właściciela |
|---|---|
| Integralność kodu | SHA256 launchera PASS, SHA256 workera PASS |
| Zgoda na wznowienie | `R13_RESUME_APPROVED` |
| Weryfikacja zamrożeń | `R13_FROZEN_VERIFIED 26 MATCHES 12` |
| Rozliczenia | `R13_SETTLEMENT_NEW 0`, `SETTLED 26`, `DISTINCT_MATURE_MISSING 0` |
| Nowe zamrożenia | `R13_FROZEN_NEW 0` |
| Zakończenie pierwszego cyklu po wznowieniu | `R13_CYCLE_READY NO_PROVIDER_CALLS NO_METRICS NO_PRODUCTION_CHANGES` |
| Oczekiwanie pętli | `R13_NEXT_CYCLE_IN_3600_SECONDS` |

Przyczyna wcześniejszego zakończenia procesu pozostaje nieustalona. Marker oczekiwania odnotowuje przejście pętli do przerwy po zakończonym cyklu. **Odbiór kolejnego automatycznego cyklu pozostaje oczekiwany.** Kolejny odbiór może oprzeć się na odczycie późniejszych markerów z tego samego logu. Odbiór efektywnych uprawnień P0/R13, PIT, dopuszczenie TRAIN80/EVAL100 i aktywacja rezerwacji pozostają zablokowane. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#t164--odbiór-wznowienia-r13-w-userland-29122026-0920-cet)

## Rzeczywisty odbiór 29.12.2026, 08:20 CET

Właściciel zgłosił `LOCAL_PROJECTION_PIN_AND_RECEIPT_SCOPE_MATCH` dla runnera z rewizji `563fcae9600b066d85b33a5e284e5abaed0565e0`. Rzeczywisty plik miał **27 490 598 B**. **Problem techniczny `FILE_LIMIT` zamknięty.** Odbiór potwierdza odczyt zachowanego pliku, sumę kontrolną jego ciała i zakres receipt. Zgodność deklarowanego pinu eksportu z pierwotnym eksportem pozostaje oddzielnym dowodem. Źródłem wpisu jest wynik przekazany przez właściciela.

P0 `matched_roots=1`. R13 `matched_roots=0`, `matched_cycle_launcher_roots=0`, `NO_STABLE_PROCESS_OBSERVED`. Odbiór zakończył się `QUARANTINE_RETAINED`, `admission_proof=false`, `reservation_activation=false` i kodem 3. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#t164--odbiór-rzeczywistej-projekcji-userland-29122026-0820-cet)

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

## Diagnostyka ESP

### Trzy przypadki SOURCE_CONFLICT

Odbiór 08:20 potwierdza 3 mecze i 12 wystąpień. Wszystkie 3 mają listę `finished` z `kickoff ≤ observed ≤ host`. Wszystkie 3 mają `NO_ORIGINAL_ZONE_AND_PARSER_LINEAGE_RECHECKED`. Zbiorczy odbiór nie wskazuje, które pary list są sprzeczne. Kod źródłowy przypisuje ten status przy różnych czasach kickoffu na listach końcowych, różnym kickoffie w równoczesnych zapowiedziach lub więcej niż jednym terminie na listach przedmeczowych po wykluczeniu wcześniej obsłużonych przypadków. Te trzy ścieżki wymagają odczytu po meczu i zasobie. [Klasyfikator chronologii](../research/t16/r13_kickoff_review.py)

W Cloud sprawdzono 52 opublikowane paczki Step17. W każdej rozmiar i SHA256 pliku `XG_SOURCE.enc` zgadzają się z manifestem, a SHA256 zgadza się też z readiness receipt. W rewizjach dodających te manifesty workflow deklaruje `pitchapi==0.1.6`. Kod przechwytujący przekazuje do receipt wynik `to_plain` z SDK. Projekcja z rewizji `bf0b2c94` zachowuje pole `time_utc` z tego payloadu jako `raw`, hash payloadu i czasy obserwacji oraz hosta. Normalizuje zapis z jawnym offsetem do UTC przez `datetime.fromisoformat` i `astimezone`. Opublikowane metadane nie wiążą pierwotnych bajtów odpowiedzi i faktycznie użytej wersji parsera z oboma konkurencyjnymi zapisami. Deklaracja zależności i poprawne przeliczenie offsetu w zachowanym zapisie nie wystarczają do przypisania różnicy błędowi parsera lub zmianie harmonogramu. [Archiwa Step17](../data/pit_sidecar/step17_native_xg_eight) · [Konfiguracja SDK](../.github/workflows/kb3-step17-native-xg-eight-daily.yml) · [Przechwytywanie](../src/kb3_step17_xg_capture.py) · [Projekcja źródła](../research/t16/r13_retained_sources.py)

### Jedenaście przypadków INSUFFICIENT_EVIDENCE

| Warunek w odbiorze 08:20 | Mecze |
|---|---:|
| Brak listy `scheduled` z `observed ≤ host < kickoff` | 8 |
| Brak dwóch różnych terminów zapisanych przed kickoffem w tym samym zasobie | 11 |
| Brak zgodnego terminu `finished` i przedmeczowej listy tego samego zasobu | 10 |
| Brak listy `finished` osadzonej w czasie | 0 |
| Oryginalna strefa i wersja parsera bez ponownego potwierdzenia | 11 |

Odbiór obejmuje 48 wystąpień. Przedmeczowy zapis istnieje dla 3 meczów. Dla 1 meczu termin z listy przedmeczowej da się powiązać z listą końcową tego samego zasobu. Dla żadnego nie ma dwóch różnych kwalifikujących się zapowiedzi z tego zasobu. Wcześniejszy przegląd wykorzystał 24 zweryfikowane archiwa w cache Step17/R13, odebrany #249, A7 i T04 oraz przypięte katalogi M0-720 i Step17. #249 i A7 poświadczają zachowane obserwacje statystyk, a katalogi dostarczają zachowanych terminów i osobnych zegarów. Do rozstrzygnięcia zmiany godziny nadal potrzeba uporządkowanej chronologii list. Plik projekcji, prywatny cache i mapowanie 14 spraw są dostępne na telefonie. Publiczne piny zaszyfrowanych paczek nie pozwalają przypisać list do konkretnych spraw w Cloud. [Pochodzenie dowodów i reguły](KB3_T16_4_R13_KICKOFF_REVIEW_2026-12-28.md#dowody-i-chronologia)

### Odczyt poszczególnych przypadków i warunki rozstrzygnięcia

Tryb `--esp-details` po weryfikacji projekcji grupuje najpierw 3 konflikty, potem 11 przypadków z brakami dowodów. Numery spraw są w obrębie grupy i projekcji. Pokazuje terminy per źródło, role wystąpień, luki, zakwalifikowanie list przedmeczowych i końcowych, zachowany zapis `raw`, przeliczenie jawnego offsetu oraz skrajne pary czasów obserwacji i hosta z pinami list i ZIP. Osobno ujęte są zegary katalogowe oraz statystyki Step17, #249 i A7. Żadna rozbieżność ani zgodność offsetu sama nie weryfikuje pochodzenia parsera. Odczyt używa zachowanej projekcji i nie odbudowuje jej z prywatnych plików. Wyniki szczegółowe powinny pozostać lokalne.

**Nowe rozstrzygnięcia offline wynoszą 0.** Ponowna kwalifikacja wymaga udowodnionej sekwencji zmiany w tym samym zasobie albo odtworzenia rozbieżności parsera z tych samych oryginalnych bajtów i jawnej strefy lub offsetu. Wtedy dla każdego zależnego freeze trzeba powiązać harmonogram, indeks i proof oraz przeliczyć cutoff od najwcześniejszego właściwego kickoffu. R13 wymaga `source_as_of ≤ captured ≤ host < kickoff − 120 min`. T16.4 wymaga `captured < kickoff − 90 min` i `host ≤ kickoff − 90 min`. Dojrzałość należy sprawdzić od potwierdzonego końcowego terminu z progiem 3 h, odrębnym sprawdzeniem granic źródła/hosta i zgodnością tożsamości historycznego rozliczenia. Dla historii cech sprawdzić całe właściwe okno poprzedników i ścisłą kolejność, z proof sprzed `source_as_of`. W tym odbiorze nie wykonano tych obliczeń na nierozstrzygniętym ESP. Utrzymano 14 kwarantann ESP, 10 wykluczeń GER oraz 3 historyczne kwarantanny FRA/POL. [Reguły i wcześniejsze zegary](KB3_T16_4_R13_KICKOFF_REVIEW_2026-12-28.md#wpływ-na-historię-cech-i-rozliczenia)

### Uzupełnienie odczytowej analizy ESP, 29.12.2026

Porównano liczniki z odbioru o 08:20 z definicjami w `fixture_list_gaps`. Zgodne powiązanie wymaga tego samego terminu i zasobu w przedmeczowej liście `scheduled` i późniejszej liście `finished`. Osiem meczów bez kwalifikującej się zapowiedzi należy więc do dziesięciu bez zgodnego powiązania. Wśród pozostałych trzech dwie sprawy mają zapowiedź bez powiązania, a jedna ma zapowiedź i zgodną listę końcową. W żadnej z 11 spraw nie ma dwóch różnych kwalifikujących się zapowiedzi w tym samym zasobie. Dla tej jednej sprawy zgodna para potwierdza zachowanie jednego terminu w dwóch listach. Do udokumentowania zmiany potrzebna jest dodatkowo wcześniejsza, odmienna zapowiedź z tego zasobu i spójna kolejność dowodów. [Czytnik zachowanej projekcji](../research/t16/p0_r13_live_access.py) · [Klasyfikator chronologii](../research/t16/r13_kickoff_review.py)

Sprawdzono zakres zachowanych dowodów uzupełniających. Manifest publicznej obserwacji z 28.12 obejmuje dwa mecze FRA i jeden POL. Generator sidecaru OpenFootball Step14 wskazuje terminarz `2026-27/en.1.json`. To samo źródło potwierdzono w zachowanych plikach z 27.10, 24.11 i 27.12. Te materiały nie dostarczają chronologii dla rozpatrywanych 14 meczów ESP. Szczegóły wiążące pary skonfliktowanych list z poszczególnymi meczami oraz oryginalnym offsetem i parserem pozostają w dowodach do odczytu w UserLAnd. [Manifest obserwacji](../research/t16/evidence/public-observation-2026-12-28T181732Z/public-observation-manifest.json) · [Generator sidecaru](../src/kb3_step14_public_sidecar.py) · [Zachowane obserwacje Step14](../data/pit_sidecar/step14_openfootball)

**Wynik przeglądu: 0 nowych rozstrzygnięć.** Utrzymano 3 `SOURCE_CONFLICT` i 11 `INSUFFICIENT_EVIDENCE`, łącznie 14 meczów i 60 wystąpień z zależnymi prognozami w kwarantannie. Brak nowych zaliczeń cutoffów R13 i T16.4, dojrzałości i historii cech. Obowiązują 10 wykluczeń GER, trzy historyczne kwarantanny FRA/POL, ochrona HOLDOUT50 i ENG TEST oraz blokady TRAIN80/EVAL100. TRAIN 0/8, niezależne EVAL 0/8, rezerwacje 0.

## Monitoring M0-720

Najnowszy stan od właściciela to **532 prognozy, 498 rozliczeń, 531 host proof, 28/28 proof propozycji TRAIN i 0/8 lig zakwalifikowanych**. W przypiętych receipts 28.12 odczytano wcześniejsze 531 prognoz i 498 rozliczeń. Zachowana propozycja 28 ma w poprzednim snapshocie 16 weryfikacji host proof i 12 braków. Wynik 28/28 zapisano jako aktualizację monitoringu przekazaną przez właściciela, bez przepisywania pinu ani stanu tej wcześniejszej propozycji. Aktualizacja nie spełnia wymogów rozłączności i PIT. TRAIN 0/8, niezależne EVAL 0/8, aktywne rezerwacje 0. [Forecast receipt](../data/pit_sidecar/m0_720_eight/2026-12-28/forecast-022300091376/RECEIPT.json) · [Settlement receipt](../data/pit_sidecar/m0_720_eight/2026-12-28/settle-021047794182/RECEIPT.json) · [Przypięta propozycja](../research/t16/evidence/forward-cohort-proposal-2026-12-28.json)

## Odczyt żywych P0/R13

| Dowód | Co zbiera runner | Co pozostaje do odbioru |
|---|---|---|
| Tożsamość wykonania | Rozpoznane skrypty, powiązanie z dokładną ścieżką konfiguracji P0, potomkowie, znani przodkowie harmonogramu, liczność grup, relacje efektywnych UID/GID i FSUID/FSGID, liczniki capabilities, seccomp i kontekstu LSM. Weryfikuje tożsamość procesu i stabilność obserwacji z dwóch odczytów. | Kompletność launcherów, harmonogramów i krótkotrwałych procesów. Porównanie cwd i plików z faktycznie załadowaną rewizją. |
| Przestrzenie, rewizja i magazyny | Agregaty widocznych namespace i montowań, pin HEAD i pliku entrypointu na dysku, gdy można powiązać checkout. Metadane typów plików, kopii, cache, baz, WAL/SHM, archiwów, historii, freeze, settlementów, eksportów i obecności POSIX ACL w ograniczonych katalogach P0/R13 oraz cache źródłowym. | Autorytatywne reguły ACL/LSM dla każdej tożsamości i wszystkie magazyny poza tym zakresem, zewnętrzne kopie, widoki i zasady retencji. |
| Deskryptory i źródła | Liczniki trybów otwartych deskryptorów, kategorii danych i transportu Unix/IP, gdy można dopasować inode do tablic proc. Obecność kategorii argumentów źródłowych R13. | Uprawnienia dostawcy, role brokera, rzeczywiste pochodzenie odziedziczonych i przekazanych deskryptorów, nieaktywne ścieżki awaryjne. |
| Granica brokera | `DIRECT_DATA_PATH_DESCRIPTOR_OBSERVED` wskazuje otwarty uchwyt do ścieżki zaklasyfikowanej jako związana z danymi. `EXCLUSIVE_BROKER_ACCESS_UNPROVEN` utrzymuje blokadę także przy braku takiego uchwytu w próbce. | Właścicielski dowód ograniczenia gniazd i widoków, zakresów źródeł oraz zgodność izolowanej repliki z żywym wdrożeniem na aktualnych pinach. |

Metadane prywatnych ścieżek, PID, argumenty uruchomienia, nazwy gniazd i adresy pozostają lokalne. Raport wypisuje tylko agregaty, piny i statusy. Runner nie odczytuje `/proc/*/environ`, nie otwiera zawartości baz lub cache, nie łączy się z usługami i nie wysyła sygnałów. Odczyt zawartości plików jest ograniczony do metadanych proc, konfiguracji do wskazania stanu P0, rozpoznanego pliku kodu i zachowanej projekcji. Dopuszczone polecenie Git sprawdza lokalny HEAD. Widoczność w proc pod UserLAnd/PRoot może być częściowa. `NO_STABLE_PROCESS_OBSERVED` obejmuje także brak widocznej pętli w oknie próby. Opcjonalne flagi `--p0-pid` i `--r13-pid` pozwalają dodać znany właścicielowi PID działającej pętli. Przypisanie bez potwierdzonego entrypointu lub konfiguracji jest oznaczane jako niepowiązane.

## Diagnostyka R13 na telefonie

Kod z 07:42 pomijał `kb3_r13_shadow_cycle_userland.sh`. Odbiór 08:20 używał już rozpoznawania launchera i nadal zwrócił 0 korzeni launchera oraz 0 dopasowanych korzeni R13. W udokumentowanej pętli worker działa w czasie cyklu, a między cyklami pozostają launcher i `sleep 3600`. Wyłącznie z tej próbki nie da się ustalić, czy pętla zakończyła się, czy była poza widocznością `/proc` tej sesji. [Referencyjny launcher](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/5a53ee364d81d228243b444db399519e1db5656c/scripts/kb3_r13_shadow_cycle_userland.sh)

Osobny runner `r13_phone_diagnose.py` zlicza widoczne launchery i workery, porównuje istniejące pliki w `r13-shadow-v1/cycle-code/scripts` z referencją i sprawdza istniejący inode pliku `lock` w `/proc/locks`. Obserwacja blokady odbywa się bez jej zajmowania, więc nie koliduje z nieblokującą blokadą wyłączną cyklu. `NO_MATCHING_FLOCK_VISIBLE` oznacza brak dopasowanego wpisu w dostępnym widoku. `LOCK_TABLE_UNAVAILABLE` pozostawia stan nieustalony. Raport pomija argumenty i identyfikatory procesów. Kod launchera i workera służy wyłącznie do porównania sum kontrolnych. [Runner R13](../research/t16/r13_phone_diagnose.py) · [Referencyjny worker](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/e9dcaa46e812d6d82c370fb57c211279050fa53b/scripts/kb3_r13_shadow_cycle.py)

Jeśli istnieje dokładnie jeden log z domyślnych lokalizacji `~/KB3/private/r13-shadow-v1/{cycle,r13-cycle}.log` lub `~/KB3/private/r13-cycle.log`, runner odczyta jego ostatnie 256 KiB. Dla innego istniejącego logu, albo kilku domyślnych, można przed uruchomieniem ustawić `R13_CYCLE_LOG` na pełną ścieżkę pod `~/KB3`. Obsługiwane są pliki właściciela z rozszerzeniem `.log`, `.txt` lub `.out`. W raporcie pojawiają się tylko znane markery, daty obecne przy markerach i osobno czas modyfikacji pliku. `R13_CYCLE_INPUT_NOT_UNIQUE` umożliwia wskazanie błędu wejścia w danym uruchomieniu, a `R13_CYCLE_STOPPED` potwierdza ogólny błąd cyklu. Po `R13_CYCLE_READY` lub markerze uśpienia bez późniejszego błędu przyczyna późniejszego zakończenia pozostaje nieznana. Ustalenie związku z zakończeniem sesji, restartem urządzenia lub presją pamięci wymaga zachowanego śladu systemowego, który da się skorelować z logiem. Odczyt nie uruchamia cyklu ani pętli R13.

**Bramka odbioru:** BEL, ESP, FRA, GER, ITA, NED, POL i TUR mają status `BLOCKED`. Dowód wymaga jeszcze kompletnych praw dostępu przed pobraniem i po dojrzałości, dopasowania syntetycznych prób do rzeczywistych entrypointów i niezmienionych reguł wdrożenia, pinu rosteru, sprawdzenia rozłączności i PIT. Stan wdrożenia izolacji nie został potwierdzony. Rezerwacje TRAIN/EVAL pozostają zamknięte, a kalibracja nie jest dopuszczona.

## Jedno polecenie na UserLAnd

Uruchom w istniejącym klonie `kb-score-3` w drugiej sesji UserLAnd. Polecenie pobiera wyłącznie referencję badawczą z GitHub, sprawdza przynależność commitu i SHA256 obu czytników, a następnie wykonuje je z pamięci. Git zapisze pobrane obiekty i `FETCH_HEAD`. Pierwszy JSON zawiera odczyt projekcji i szczegóły ESP, a drugi diagnostykę R13. Kod 3 oznacza utrzymanie bramki T16.4. Do dalszej analizy wystarczą liczniki, statusy i rozpoznane markery. Szczegółowe zegary i piny list można obejrzeć lokalnie.

```bash
bash <<'KB3_USERLAND'
set -euo pipefail
export GIT_TERMINAL_PROMPT=0
ref=8a34aad89b2e845748aeed0921ff7e679b1486ae
git fetch --quiet --no-tags --no-recurse-submodules https://github.com/karolbarankiewicz1984-ui/kb-score-3.git refs/heads/research/t16-4-append-only
git merge-base --is-ancestor "$ref" FETCH_HEAD || { printf "%s\n" T16_RESEARCH_REF_MISMATCH >&2; exit 2; }
"$HOME/KB3/private/laliga-venv-128/bin/python" -I -B - "$ref" <<'KB3_PY'
import hashlib
import os
import subprocess
import sys
from types import ModuleType

ref = sys.argv[1]
pins = {
    "p0_r13_live_access": "76ad3713c03a7f600f119423caac2214e217ff7e174c8864315f64cb12139e93",
    "r13_phone_diagnose": "232349b00168bc17b3873aa298634447b80d1ad3b457ca3867a41cbf602a45aa",
}
sources = {}
for name, expected in pins.items():
    path = f"research/t16/{name}.py"
    raw = subprocess.check_output(["git", "cat-file", "blob", f"{ref}:{path}"])
    if hashlib.sha256(raw).hexdigest() != expected:
        sys.exit("T16_RUNNER_PIN_MISMATCH")
    sources[name] = compile(raw, path, "exec")

for name in ("research", "research.t16"):
    package = sys.modules[name] = ModuleType(name)
    package.__path__ = []
sys.modules["research"].t16 = sys.modules["research.t16"]
for name, code in sources.items():
    module = ModuleType(f"research.t16.{name}")
    sys.modules[module.__name__] = module
    setattr(sys.modules["research.t16"], name, module)
    exec(code, module.__dict__)

log = os.environ.get("R13_CYCLE_LOG")
arguments = ["--code-ref", ref]
live = sys.modules["research.t16.p0_r13_live_access"].main(arguments + ["--esp-details"])
phone = sys.modules["research.t16.r13_phone_diagnose"].main(
    arguments + (["--cycle-log", log] if log else [])
)
sys.exit(3 if (live, phone) == (3, 3) else 2)
KB3_PY
KB3_USERLAND
```

## Weryfikacja offline i zakres zmian

W aktualnym sprawdzeniu przeszło **131/131 testów offline**, w tym 23 testy izolacji Linux z syntetycznymi danymi w osobnych przestrzeniach. Do testu izolacji workera R13 użyto pięciu plików z rewizji `e9dcaa46e812d6d82c370fb57c211279050fa53b`, zgodnych z istniejącymi pinami testu. Weryfikacja obejmuje strumieniowy odczyt projekcji powyżej 16 MiB z grupami ESP, replay offsetu, odmowę przy złym pinie projekcji, interpretację logu, obserwację blokady po inode oraz odmowę odczytu dowiązania. Przypięte polecenie przetestowano z lokalną referencją Git i syntetycznym katalogiem telefonu. Zwróciło dwa JSON i kod 3. Zmieniony pin kodu zatrzymał wykonanie przed raportem. Wcześniejsza próba syntetyczna odczytała 130 034 594 B, a rzeczywisty odbiór 08:20 potwierdził plik 27 490 598 B.

Zmiany obejmują rejestr, raport i diagnostykę na `research/t16-4-append-only`. Przyrost rozliczeń i rezerwacji wynosi 0. HOLDOUT50, ENG TEST, TRAIN80/EVAL100 oraz dotychczasowe wykluczenia zachowują ochronę.
