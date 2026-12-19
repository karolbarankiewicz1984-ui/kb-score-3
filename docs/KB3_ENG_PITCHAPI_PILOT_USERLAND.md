# Jednorazowy pilot PitchAPI dla historycznego ENG

Plan UserLAnd odwołuje się do kohorty `ENG_HIST_2023_2026_RETRO_V1` liczącej 1140 meczów. Obejmuje 18 meczów, po sześć na sezon, oraz 36 pozycji w `planned_http_attempts`. Przypięty SHA-256 oryginalnego pliku to `2367e6bcd31a4cb4b7e8741bdfa9f60a5d5c99fba6f59cdd2b9936ed33ce425e`. Bieżące potwierdzenie z UserLAnd obejmuje obecność klucza i wykorzystanie 0/36 prób. Uruchomienie wymaga odrębnego odbioru.

Adapter łączy `planned_http_attempts` z `matches` po `match_id`. Każdej pozycji `matches.stats` odpowiada jeden zatwierdzony `GET /v1/matches/{id}/stats`, czyli najwyżej 18 z 36 prób. Adapter sprawdza pozycje `matches.shots` podczas walidacji planu i pomija je przy odczycie. Przy błędzie zatrzymuje się i zachowuje zaszyfrowany raport częściowy. Używa wyłącznie statystyk `All` z potwierdzoną tożsamością meczu i kolejnością obu drużyn. Przelicza kompletność fauli, rożnych, strzałów ogółem i strzałów celnych. Pole liczy się do kompletu, jeśli ma poprawną liczbę dla każdej strony. Raport obejmuje każde pole oraz wspólny komplet czterech pól względem 18 zaplanowanych meczów. Odpowiedź zbiorcza PitchAPI może zawierać kartki. Kolektor pomija je i archiwizuje wyłącznie cztery pola oraz metadane odczytu. Wynik ma charakter retrospektywny.

## Odbiór przed uruchomieniem

1. W prywatnym UserLAnd sprawdzić oryginały planu i kohorty poleceniem poniżej. Walidator porównuje SHA-256 obu plików, sprawdza po 380 meczów kohorty i po sześć meczów pilota w każdym z sezonów `2023-24`, `2024-25` i `2025-26`, a następnie porównuje identyfikator meczu, obie drużyny, sezon, kickoff UTC i pozycję chronologiczną. Kod działa lokalnie i odczytuje pliki bez ich modyfikowania. Dopiero po wyniku `PILOT_COHORT_VERIFIED` wpisać zweryfikowany `cohort_sha256` do zgody.

   ```bash
   python3 -I scripts/kb3_eng_pitchapi_pilot.py --verify-cohort /ścieżka/plan.json /ścieżka/kohorta.json
   ```

2. Właściciel może zachować odbiór bez dopłat (zgoda zgodna z pierwotnym kontraktem) lub wyraźnie zaakceptować ewentualne koszty wyłącznie jednorazowego pilota 18 odczytów stats. Drugi tryb nie wymaga ani nie stwierdza braku dopłat; nie stanowi zgody na dalsze pobieranie. Kod nie wykonuje dodatkowych prób HTTP do weryfikacji kwoty i nie może sam zweryfikować warunków rozliczeniowych.
3. Przed wprowadzeniem sekretów skonfigurować GitHub Environment `eng-pitchapi-pilot-v1`: jedynym wymaganym zatwierdzającym jest właściciel `karolbarankiewicz1984-ui`, z dozwolonym samodzielnym zatwierdzeniem (jednoosobowy odbiór, nie niezależny przegląd), dostęp wyłącznie z `main`. Zarówno warunek joba, jak i adapter wymagają, by inicjator oraz uruchamiający byli tym samym właścicielem. Ręczne zatwierdzenie środowiska pozostaje dodatkowym krokiem po ręcznym dispatchu; nie używać obejścia reguł ochronnych. Dodać regułę chroniącą tag `kb3-eng-hist-2023-2026-retro-v1-reserved` przed aktualizacją i usunięciem, z dozwolonym utworzeniem przez workflow. Tag powstaje atomowo przed pierwszym odczytem i zużywa następne uruchomienie nawet po przerwaniu. Zachować tag także wtedy, gdy upload artefaktu się nie powiedzie lub artefakt wygaśnie.
4. W tym dedykowanym środowisku umieścić `ENG_PILOT_PLAN_B64` z oryginalnymi bajtami planu zakodowanymi w Base64 bez zawijania linii oraz `ENG_PILOT_RECIPIENT` z publicznym kluczem OpenPGP odbiorcy. Niezależnie potwierdzić w UserLAnd odcisk klucza i możliwość odszyfrowania. Klucz prywatny zostaje w UserLAnd. Workflow korzysta z istniejącego sekretu repozytorium `PITCHAPI_API_KEY`.
5. Po osobnym odbiorze umieścić w tym środowisku sekret `ENG_PILOT_APPROVAL` w formacie JSON z polami poniżej. Workflow wymaga ręcznego `workflow_dispatch` na `main` z dokładnym SHA-256 planu oraz akceptacji zadania w dedykowanym środowisku.

| Pole zgody | Wartość |
| --- | --- |
| `plan_sha256` | SHA-256 podany powyżej |
| `cohort_sha256` | SHA-256 kohorty zweryfikowanej offline względem planu |
| `route` | `GET_MATCH_STATS_ALL` |
| `used_http_attempts` | `0` |
| `max_http_attempts` | `18` w trybie jawnej akceptacji kosztów (pierwotny tryb 0 EUR: `36` pozycji zamrożonego planu, faktycznie 18 odczytów) |
| `cost_policy` | `owner_accepts_possible_cost` po zgodzie na ewentualne koszty tego pilota |
| `max_additional_eur` | wyłącznie w pierwotnym trybie 0 EUR: `0` |
| `pitchapi_included_without_overage` | wyłącznie w pierwotnym trybie 0 EUR: `true` po potwierdzeniu rozliczeń PitchAPI |
| `github_runner_and_artifact_at_zero_cost` | wyłącznie w pierwotnym trybie 0 EUR: `true` po potwierdzeniu rozliczeń GitHub |
| `expires_utc` | Termin ważności w UTC, ISO 8601 |
| `recipient_fingerprint` | Pełny odcisk głównego klucza OpenPGP, wielkie litery szesnastkowe |

## Status odbioru

2026-12-19: właściciel potwierdził lokalnie `PILOT_COHORT_VERIFIED` i `GPG_KEY_VERIFIED` oraz jednoosobowe zarządzanie repozytorium. Nie tworzyć dodatkowych kont, tokenów ani haseł. Warunki kosztowe, faktyczna konfiguracja środowiska i reguły tagu oraz zgoda na odczyty pozostają do odbioru; nie wykonano pilota. Nie publikować prywatnych plików wejściowych, klucza prywatnego ani poświadczeń.

Właściciel zaakceptował ewentualne koszty pilota. Jeśli wcześniejszy przebieg jeszcze oczekuje, anulować go przed zmianą zgody i nowym dispatch; potwierdzić zakończenie starego joba i brak tagu rezerwacji. Nie ponawiać pobrania, jeśli tag już istnieje. Zmiana trybu kosztowego nie zwiększa liczby odczytów ani nie zmienia oryginalnego planu, kohorty i ochrony ENG TEST.

## Wynik pilota i oddzielny test strzałów

Przebieg 50545888491 zakończony sukcesem 19.12.2026: 18 odczytów, 18 odpowiedzi, faule i rożne 18/18, strzały ogółem i celne 0/18, pełny komplet 0/18 (odbiór właściciela z UserLAnd). Zachować oryginalny raport i tag. Poprzedni adapter nie zachował surowych wartości odrzuconych pól, więc nie dowodzi ich nieobecności u źródła.

Parser przyjmuje teraz takie same integralne reprezentacje liczb i niesprzeczne duplikaty jak wcześniej używana kontrola historyczna; nadal odrzuca wartości brakujące, niecałkowite, niezgodne duplikaty oraz sprzeczność strzałów celnych z ogółem. Bez zgadywania aliasów.

Opcjonalny, osobno zatwierdzany `phase=diagnostic` wybiera deterministycznie jeden najwcześniejszy według rangi mecz z każdej z trzech sezonowych części oryginalnego pilota. Wykonuje maksymalnie trzy nowe odczyty stats, **bez usuwania pierwszego tagu**; wymaga jego obecności oraz odrębnego tagu `kb3-eng-hist-2023-2026-retro-v1-shots-diagnostic-reserved`, chronionego przed zmianą i usunięciem tak samo jak pierwszy. Zgoda ma osobną trasę `GET_MATCH_STATS_DIAGNOSTIC`, `max_http_attempts=3`, `prior_pilot_run_id=50545888491`, oraz jawny tryb akceptacji ewentualnych kosztów. Pozostałe wartości i przypięcia planu bez zmian. Zachować oba tagi, nie ponawiać po próbie. Raport szyfrowany zawiera liczebność kluczy, status każdego pola oraz ograniczone surowe pary czterech pól (bez wartości kartek), żeby nie potrzebować kolejnego odczytu do diagnozy. Nie jest to zgoda na pobranie pełnych 1140 meczów.

## Odbiór w UserLAnd

Po zatwierdzonym przebiegu pobrać artefakt `eng-pitchapi-pilot-userland` w ciągu jednego dnia także wtedy, gdy job oznaczył wynik jako częściowy. Rozpakować wyłącznie do prywatnego katalogu poza repozytorium. Odszyfrować plik i odczytać z JSON klucze `complete_both_sides_by_field`, `complete_all_four`, `validated_responses` i `attempted_http_requests`. Szczegóły meczów pozostają w tym samym lokalnym raporcie.

```bash
umask 077
gpg --output eng-pitchapi-pilot.json --decrypt eng-pitchapi-pilot.json.gpg
```

## Testy offline

```bash
python3 -m unittest discover -s tests -p test_kb3_eng_pitchapi_pilot.py -v
```
