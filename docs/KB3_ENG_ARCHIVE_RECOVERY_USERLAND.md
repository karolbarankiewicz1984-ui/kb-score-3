# Premier League — odzysk historycznych statystyk w UserLAnd

Baza decyzji to main `a2491d4ad631084daf6bbb5df0a68bd1bf4a282c`. [Rejestr KB3 i odbiór audytu ENG](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md)

## Ustalenia zakończonego audytu

Przyjęto liczby z odbioru zapisanego w rejestrze. Pełnego pierwotnego raportu lokalnego ani jego manifestu 911 pakietów nie było w udostępnionym checkoutcie. Poniższe wyniki przeniesiono z rejestru bez przeliczania terminarza.

| Faza | Górna granica last5 | last10 | last15 |
|---|---:|---:|---:|
| TRAIN ENG | 366 | 353 | 338 |
| VALIDATION | 176 | 166 | 156 |
| Retrospektywny HOLDOUT | 194 | 194 | 194 |

- Trzy historyczne sezony zawierają 1140 spotkań. Audyt wskazał 911 unikatowych pakietów celów i poprzedników dla wspólnej próby. To rozmiar do sprawdzenia na dokładnej liście kluczy z audytu.
- Żadne okno nie było kwalifikowane na wspólnych faulach, rożnych, strzałach ogółem i celnych obu drużyn w 90 min. Odzysk z istniejącej kopii oszacowano na 3–6 h pracy i 0 wywołań dostawców.
- ENG pozostaje **BLOCKED** przed benchmarkiem. Jeśli diagnostyka wykaże kandydata, następny krok to osobny preflight wyłącznie w dozwolonym archiwum. Potwierdzi integralność pakietów, zgodność definicji, dojrzałość obserwacji i pokrycie wspólnych okien. Wspólny R13 czeka na odbiór ENG.

## UserLAnd po `ENG_METADATA_DIRECTORY_MISSING`

Uruchom w UserLAnd. Polecenia pobierają kod draftu #238 z GitHuba i kopiują wyłącznie wymienione pliki źródłowe i testy. Jako argument podaj ścieżkę istniejącego checkoutu repozytorium KB3.

```sh
KB3_REPO="/ścieżka/do/kb-score-3"
umask 077
mkdir -p "$HOME/KB3/private"
KB3_ENG_CODE=$(mktemp -d "$HOME/KB3/private/eng-238-code.XXXXXX")
(
  set -eu
  git -C "$KB3_REPO" fetch --filter=blob:none origin refs/heads/codex/kb3-eng-archive-plan
  KB3_ENG_REF=$(git -C "$KB3_REPO" rev-parse FETCH_HEAD)
  mkdir "$KB3_ENG_CODE/scripts" "$KB3_ENG_CODE/tests"
  for KB3_ENG_FILE in \
    scripts/kb3_eng_archive_plan.py scripts/kb3_eng_archive_recover.py \
    scripts/kb3_eng_soccer_pilot.py scripts/kb3_eng_soccer_collect.py \
    scripts/kb3_soccer_data_schema.py scripts/kb3_soccer_data_collector.py \
    scripts/kb3_soccer_data_autorun.py tests/test_kb3_eng_archive_plan.py \
    tests/test_kb3_eng_archive_recover.py tests/test_kb3_eng_soccer_pilot.py \
    tests/test_kb3_eng_soccer_collect.py
  do
    git -C "$KB3_REPO" show "$KB3_ENG_REF:$KB3_ENG_FILE" > "$KB3_ENG_CODE/$KB3_ENG_FILE"
  done
  printf 'Kod %s w %s\n' "$KB3_ENG_REF" "$KB3_ENG_CODE"
  cd "$KB3_ENG_CODE"
  python3 -m unittest discover -s tests -p 'test_kb3_eng_*.py' -v
)
```

Utwórz prywatny katalog wejścia poleceniem `install -d -m 700 "$HOME/KB3/private/eng-archive-intake"`. Umieść tam wyłącznie dopuszczone eksporty metadanych i zapis odbioru opisane poniżej. Zachowaj dokładną przynależność do wykazu audytu. Jeśli audyt zapisał listę w innym formacie, przepisz zachowane klucze bez ponownego wyznaczania okien, dobierania meczów albo otwierania terminarza TEST. Potwierdź zgodność przekonwertowanej listy z oryginalnym artefaktem audytu przy odbiorze. Brak oryginalnego wykazu zatrzymuje odzysk.

### Dane wejściowe i dowód zakresu

Każdy eksport JSON ma `schema: 1` i `league: "ENG"`. Pliki mogą leżeć w podkatalogach prywatnego katalogu wejścia.

| Typ w dowodzie | Pola eksportu poza `schema` i `league` |
|---|---|
| `audit` | `audit_reference` wskazuje zakończony audyt, a `required_ids` zawiera dokładnie 911 stałych kluczy celów i poprzedników z jego zachowanego wykazu. |
| `fixtures` | `fixtures: [{id, season, kickoff_utc, home, away}]` z dopuszczonego historycznego indeksu. Zawiera co najmniej wszystkie 911 kluczy. `home` i `away` to stałe lokalne klucze klubów. |
| `archive` | Oddzielny eksport na dostawcę i sezon. Pola `provider` (`pitchapi` albo `soccer-data`), `season`, `mappings` i `packets`. Wpis `mappings` zawiera `id, native_id, kickoff_utc, home, away`. Dla Soccer Data dochodzą `competition_id, season_id, home_team_id, away_team_id`. `packets: [{native_id, payload_sha256, verified_90m, both_sides_fields}]` pochodzi z odebranych indeksów i pokwitowań tej kopii. Pusta lista oznacza brak potwierdzonych pakietów w danym eksporcie. |
| `soccer_catalog` | Opcjonalne wejście dla odzysku, wymagane dla pilota. Zatwierdzony lokalny wyciąg katalogu i pokrycia zawiera `competition_id` oraz `coverage: [{season, season_id, covered_team_stats}]` dla trzech historycznych sezonów. |

W mapowaniach zapisz uzgodniony kickoff UTC, kolejność drużyn i sezon. Zmiany terminarza uzgodnij z metadanymi źródłowymi przed odbiorem. Wpisz pole do `both_sides_fields` wyłącznie po potwierdzeniu wartości dla obu stron w tej samej wersji odpowiedzi. Nazwy pól to `fouls`, `corners`, `shots_total`, `shots_on_target`, `yellow_cards`, `red_cards`. Import korzysta z eksportów metadanych przygotowanych z zatwierdzonych kopii, indeksów i pokwitowań. Gdy kopia zawiera tylko zaszyfrowany pakiet, globalny indeks albo same skróty payloadów, pozostaw pakiety bez potwierdzenia.

**Odbiór rozłączności** wykonuje osoba z uprawnieniami na podstawie zapisów pochodzenia i granicy chronionego zakresu. Musi potwierdzić, że każdy dopuszczony plik zawiera wyłącznie zatwierdzone historyczne rekordy i identyfikatory źródłowe i że zakres wyklucza rekordy chronione także wtedy, gdy były umieszczone we wcześniejszej kopii. Powołaj się na niezależny zapis tej kontroli i użyj jego identyfikatora jako `review_reference`. W `provenance` podaj identyfikator zapisu pochodzenia i uprawnienia dla konkretnego pliku. Zablokuj wejście, jeśli posiadasz tylko daty, nazwę pliku lub jego SHA albo jeśli do potwierdzenia potrzebny byłby odczyt chronionego TEST.

Po potwierdzeniu zapisz w `scope-evidence.json` pola `schema: 1`, `league: "ENG"`, `seasons: ["2023/24","2024/25","2025/26"]`, `protected_scope: "ENG_TEST_2026_27"`, `review_reference`, `method: "CUSTODIAN_VERIFIED_RECORD_AND_NATIVE_ID_EXCLUSION"` i `sources: [{kind,file,sha256,provenance,record_disjoint}]`. `record_disjoint: true` odpowiada temu konkretnemu dowodowi i przypiętemu plikowi. SHA zapisu uzyskaj od osoby odbierającej zakres. Narzędzie sprawdza dowód dla wskazanych eksportów, zgodność kluczy, zakres historyczny, mapowania i SHA. Wartości dowodu i dane wejściowe pozostają na telefonie.

### Odzysk i weryfikacja offline

Ustaw `KB3_ENG_PROOF_SHA256` na wartość otrzymaną od osoby odbierającej. Poniższe polecenie odtwarza listę i wypisuje pokrycie osobno dla dostawcy i sezonu.

```sh
cd "$KB3_ENG_CODE"
python3 -m scripts.kb3_eng_archive_recover \
  --proof-sha256 "${KB3_ENG_PROOF_SHA256:?wstaw SHA dowodu z niezależnego odbioru}" \
  --write-candidate
```

Artefakt `~/KB3/private/eng-archive-intake/manifest.candidate.json` zawiera dowód przypiętych źródeł, dokładną listę w `required_fixture_ids`, mapowanie i metadane. Jego status to `CANDIDATE_REQUIRES_INDEPENDENT_ACCEPTANCE`. Do akceptacji porównaj wykaz z audytem oraz dowód i przypięte źródła z zapisem odbioru, a następnie przekaż operatorowi zatwierdzony SHA kandydata. Wznowienie z identycznym wejściem jest powtarzalne. Przy zmianie wejść zachowaj poprzedni plik i użyj nowego prywatnego katalogu wraz z pasującym dowodem, podając `--root`. Raport przeznaczony do przekazania zawiera wyłącznie agregaty. Wcześniejszy `scripts.kb3_eng_archive_plan` zachowuje obsługę osobno odebranych zestawów v1.

## Plan źródła i zakres pobrania

Jeśli PitchAPI daje dość zweryfikowanych pakietów, użyć wyłącznie PitchAPI dla tego badania. Przy brakach sprawdzić najpierw rzeczywisty plan konta, uprawnienie do wykorzystania archiwum i koszt ewentualnego uzupełnienia w tym samym źródle. Koszt PitchAPI w pustym cache to do 911 lub 1140 odczytów stats i ewentualne odczyty indeksu zależne od udokumentowanych endpointów, filtrów i istniejącego indeksu. Nie przenosić limitów Soccer Data na PitchAPI. Jeśli PitchAPI nie wystarczy, Soccer Data Pro tworzy odrębną kohortę ENG. Cache, mapy, zgody, checkpoints i raporty rozdzielić według dostawcy; żadnych uzupełnień między nimi.

Dla Soccer Data najpierw ustalić dokładne `competition_id` Premier League i trzy `season_id` w katalogu i w `GET /v1/coverage/leagues/{competition_id}`. Zatwierdzony cache katalogu może zastąpić GET. Odczyt odpowiedzi pokrycia ograniczyć do metadanych tych trzech sezonów. Wycena zakłada native match ID znane z odrębnego, dozwolonego indeksu. Dozwolone mecze kierować po dokładnym `GET /v1/matches/{match_id}` w pilocie i `GET /v1/matches/{match_id}/stats`. Strony listy rozważyć wyłącznie po udokumentowaniu, że zapytanie i odpowiedź mieszczą się w dozwolonej próbie. Jeżeli brakuje zweryfikowanego mapowania i brak gwarancji bezpiecznego filtrowania po stronie dostawcy, kolekcja pozostaje zablokowana. W przypadku pełnej, udowodnionej rozłączności całych sezonów koszt orientacyjny indeksu to 4 strony na sezon przy 100/page. Nie pobierać detali masowo, events, lineups ani shotmap w ramach tej wyceny. [R11d: schema i collector](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/228) · [R11f: kontrolowany kolektor](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/231)

**Kontrola pakietu.** Sprawdzić ukończony mecz, competition/season ID, native match ID, kickoff UTC, tożsamość obu drużyn, regulaminowy wynik oraz jawne flagi czasu dodatkowego według `regulation_score` z R11d. Dopasować identyfikatory stats do żądania i wszystkich obecnych echo pól. Brak powiązania kieruje do ręcznego odbioru; nie zgadywać po kolejności. Użyć `data.overview.<pole>.all.{home,away}` i walidacji `schema.stats` z R11d. Null pozostaje brakiem, zero liczbą, bool błędem typu; liczby całkowite nieujemne i celne ≤ ogółem po każdej stronie. W raporcie podać coverage per pole, sezon, oba zespoły i wspólny pakiet, z oddzielną liczbą konfliktów. Payload i identyfikatory lokalnie w licencjonowanym archiwum.

**Kartki zbierać do odbioru semantyki.** Przed dopuszczeniem do modelowania zapisać osobną potwierdzoną definicję dla żółtej, drugiej żółtej, bezpośredniej czerwonej i czerwonej wynikającej z drugiej żółtej. Ustalić wliczanie ławki, sztabu i zdarzeń po końcowym gwizdku, doliczony czas, korekty, przypisanie do drużyny i ewentualne liczenie punktów kartkowych. Potwierdzić dokumentacją/odpowiedzią dostawcy i przykładami z już dozwolonych źródeł z wieloma typami kar. Same klucze i zgodność pojedynczego wyniku nie zdejmują blokady. Jeśli docelowy rynek ma reguły rozliczenia, potrzebny osobny dowód ich zgodności.

## Limit kolejnych etapów

Pierwszy pilot obejmuje po jednym zmapowanym brakującym meczu na sezon spośród 911, wybranym deterministycznie wg lokalnego klucza. Katalog i pokrycie pochodzą z zatwierdzonej lokalnej kopii. Plan zawiera trzy dokładne odczyty detalu, trzy odczyty stats i probe limitów. Pierwsza pełna partia zużywa 7 prób. Z pułapu 9 pozostają maksymalnie dwie dodatkowe kontrole limitów przy wznowieniu. Brak zatwierdzonego pokrycia lub kwalifikowanego meczu w którymkolwiek sezonie blokuje pilot. Po trzech potwierdzonych pakietach pilot się kończy.

W historycznych oszacowaniach poniżej, sporządzonych przed wyborem wariantu z lokalnym katalogiem, ujęto możliwość dwóch GET metadanych oraz łącznie 9 prób w pilocie. Te liczby służą do wyceny dalszych etapów. Aktualna zgoda obejmuje 0 prób.

| Wariant Soccer Data przy pustym cache | Stats | Katalog / coverage / detale pilota | Probe | Suma przed błędami |
|---|---:|---:|---:|---:|
| Pilot w trzech sezonach | 3 | 5 | 1 | 9 |
| Wspólna próba z audytu | 911 | 5 | 47 | 963 |
| Pełne trzy sezony | 1140 | 5 | 58 | 1203 |

Suma obu kampanii zawiera pilot. Partie do 20 statystyk i jedna kontrola salda na partię. Dodatkowy bezpiecznie dostępny indeks trzech sezonów dodałby do 12 stron + 1 probe, czyli odpowiednio 976 lub 1216 prób przy reużyciu pilota. Przed drugim etapem odjąć wyłącznie zaakceptowane pokwitowania tego dostawcy i sprawdzić czy są w zamrożonym zakresie. Przedłożyć do zatwierdzenia po odbiorze pilota wariant maks. 1000 łącznych prób dla 911 albo maks. 1250 dla 1140 (wliczając pilot, probe, rezerwacje i margines na odrębnie rozpatrywane zdarzenia). Oba wymagają minimum dwóch dób UTC przy pustym cache i limicie 800/dobę. Więcej dni lub probe może być potrzebne przy użyciu wspólnego konta, zatrzymaniu lub zbyt małym saldzie. Autoryzowany budżet tego draftu to **0 wywołań i 0 dodatkowych zakupów**. Przy obecnej ważnej subskrypcji i wykorzystaniu w limicie założenie kosztorysu to 0 dodatkowej opłaty. Rejestr podaje katalogowo 4,99 USD w pierwszym miesiącu i 19 USD/mies. potem; należność, podatki, warunki prywatnego użycia i brak dodatkowych kosztów potwierdzić przed akceptacją. [Cennik](https://soccer-data.co/pricing) · [Warunki](https://soccer-data.co/terms)

## Plan pilota i odrębna zgoda

Po niezależnym odbiorze dowodu i kandydata uruchom polecenie planowania. Jest offline, nie otwiera księgi ani klucza API.

```sh
python3 -m scripts.kb3_eng_soccer_collect plan \
  --proof-sha256 "${KB3_ENG_PROOF_SHA256:?wstaw SHA dowodu}" \
  --manifest-sha256 "${KB3_ENG_MANIFEST_SHA256:?wstaw SHA zaakceptowanego manifestu}"
```

Opcja `--show-requests` pokazuje dokładne ścieżki do lokalnego przeglądu. Operator odbiera SHA planu, konto Pro, okno ważności, zakres endpointów i limit. Gdy archiwum jednego dostawcy daje komplet 911 pakietów, polecenie kieruje do osobnego preflight archiwum. Niespójne pokwitowania Soccer Data blokują dobór pilota.

Po osobnej, przyszłej zgodzie plik `pilot-approval.json` wskazuje `schema: 1`, `phase: "eng-pilot-v1"`, `plan_sha256`, `manifest_sha256`, `account_key_sha256` (SHA-256 bajtów klucza bez otaczających białych znaków), `max_attempts` (7–9) i `expires_utc`. Potwierdzenia `terms_reviewed`, `pro_account_verified`, `exclusive_account_use`, `wire_contract_reviewed` i `userland_offline_reviewed` wymagają odrębnego odbioru. Zatwierdzający przekazuje SHA tego pliku. Polecenie poniżej jest przeznaczone do wykonania dopiero po tej zgodzie i wykonuje rzeczywiste GET.

```sh
python3 -m scripts.kb3_eng_soccer_collect run \
  --proof-sha256 "${KB3_ENG_PROOF_SHA256:?wstaw SHA dowodu}" \
  --manifest-sha256 "${KB3_ENG_MANIFEST_SHA256:?wstaw SHA zaakceptowanego manifestu}" \
  --approval-sha256 "${KB3_ENG_APPROVAL_SHA256:?wstaw SHA odrębnej zgody na pilot}"
```

Adapter korzysta z `~/KB3/private/soccer-data/history.sqlite` i blokady R11d. Zużycie danych, probe i nierozstrzygnięte rezerwacje liczą się do wspólnych 800/dobę UTC i 30 na ruchomą minutę. Partie stosują świeże saldo, rezerwę R11f i co najmniej 61 sekund odstępu. Pokwitowania ENG są przypięte do dostawcy, ligi, sezonu i endpointu. Przy wznowieniu użyj identycznej zgody. Zaakceptowane pokwitowania przechodzą ponownie kontrolę SHA i zakresu, a ich GET nie są powtarzane. Błąd HTTP, brak pokwitowania, błędna tożsamość lub niekompletny pakiet rdzenia zatrzymuje automat. Przegląd ręczny korzysta z istniejącej księgi.

Do odbioru pilota wymagane są 3 kompletne pakiety rdzenia, jednoznaczne ID, regulaminowe 90 min oraz komplet zgodnych pokwitowań. Kartki oczekują potwierdzenia odrębnych definicji. ENG pozostaje zablokowany przed benchmarkiem do osobnego odbioru.
