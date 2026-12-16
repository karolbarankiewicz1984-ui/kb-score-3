# R11d — lokalny kolektor Soccer Data Pro

## UserLAnd

W osobnym katalogu dystrybucji UserLAnd uruchom poniższe polecenie. Wymaga Git i Pythona 3.10+.

```sh
git clone --depth 1 -b codex/r11d-soccer-data https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$HOME/kb3-r11d" && cd "$HOME/kb3-r11d" && python3 -m scripts.kb3_soccer_data_collector plan
```

Kolektor korzysta z biblioteki standardowej Pythona. Domyślne polecenie i `collect` bez `--execute` uruchamiają `plan`. Polecenia offline działają bez odczytu klucza. Plik klucza dla `collect --execute` to istniejący `~/KB3/private/soccer-data.key` z trybem 0600. Archiwum ma domyślną ścieżkę `~/KB3/private/soccer-data/`. Opcja globalna `--store` przyjmuje osobną prywatną ścieżkę poza repozytorium. Katalog archiwum musi należeć do użytkownika i mieć tryb 0700. Użyj systemu plików dystrybucji UserLAnd, który obsługuje uprawnienia, blokady i atomowe transakcje SQLite.

### Import R11b i R11c oraz plan

Przygotuj prywatny plik `~/KB3/private/r11d-import.json` z inwentarzem zapisanych odpowiedzi. Każda pozycja opisuje oryginalny plik w katalogu inwentarza lub jego podkatalogu. W kolejności umieść coverage, listę identyfikującą każdy mecz, a następnie jego szczegóły, stats i składy. Poniższy przykład używa fikcyjnego ID i nazw. Wstaw rzeczywiste lokalne ścieżki.

```json
[
  {"file": "soccer-coverage-local.json", "kind": "coverage"},
  {"file": "soccer-pilot-local/list.json", "kind": "list", "season": "2023/2024", "per_page": 1, "page": 1},
  {"file": "soccer-pilot-local/details.json", "kind": "details", "season": "2023/2024", "match_id": "match_synthetic"},
  {"file": "soccer-pilot-local/stats.json", "kind": "stats", "season": "2023/2024", "match_id": "match_synthetic"},
  {"file": "soccer-pilot-local/lineups.json", "kind": "lineups", "season": "2023/2024", "match_id": "match_synthetic"}
]
```

Pliki wejściowe powinny być dostępne wyłącznie dla właściciela, na przykład w trybie 0600. Zachowaj ich oryginalne bajty. Puste pole czasu obserwacji w pokwitowaniu importu oznacza pośredni dowód odczytu. Czas modyfikacji pliku oraz czas importu UTC mają osobne pola. Sam katalog i wynik pilota opisuje [rejestr R11](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md).

```sh
python3 -m scripts.kb3_soccer_data_collector import-legacy --manifest "$HOME/KB3/private/r11d-import.json"
python3 -m scripts.kb3_soccer_data_collector plan
```

Plan używa lokalnego coverage i zapisanych punktów wznowienia. Dla 306 + 306 zakończonych meczów bez cache wylicza osiem stron i do 612 wywołań stats. Całość z details, shotmap i lineups to do 2456 prób przed retry, czyli co najmniej cztery doby przy pułapie 800. Zaimportowane odpowiedzi dla konkretnego ID zmniejszają koszt. Strona próbki z jednym meczem zachowuje własne pokwitowanie, a przegląd pełnego terminarza korzysta ze stron po 100. Dla 2025/26 kolektor dopuszcza wyłącznie lokalny import pojedynczej strony próbki i powiązanych plików. Live obejmuje tylko zakończone mecze Ekstraklasy 2023/24 i 2024/25, w fazach stats, details, shotmap i lineups. Paginacja kończy się na `meta.total_pages` i zatrzymuje się przy niespójności z coverage.

### Późniejszy odbiór collect

Przed pierwszym wywołaniem właściciel potwierdza własne konto Pro, zasady prywatnego przechowywania i przeznaczenie analizy, zgodność lokalnych odpowiedzi R11b/R11c z parserem oraz realne nagłówki limitów. Konto musi być używane wyłącznie przez ten kolektor podczas zbierania. Informacja o nominalnym planie nie wystarcza do wyznaczenia pozostałego salda. Jeśli wcześniejsze dowody i panel nie zawierają obu aktualnych sald, collect pozostanie zablokowany bez próbnego żądania.

W prywatnym pliku `r11d-approval.json` ustaw `phase` na `stats`, wpisz uzgodnioną liczbę w `max_attempts` od 1 do 50 i po weryfikacji ustaw `terms_reviewed`, `pro_account_verified`, `exclusive_account_use`, `wire_contract_reviewed` na `true`. W `quota_headers` podaj obiekty `day` i `minute`, każdy z polami `limit`, `remaining`, `reset` zawierającymi rzeczywiste, rozłączne nazwy nagłówków. Parser akceptuje liczby całkowite oraz czas resetu w sekundach epoki Unix. Dla pierwszej próby podaj też `initial_quota` z `observed_utc` i obiektami `day` i `minute`, których pola `limit`, `remaining`, `reset` są wartościami liczbowymi z aktualnego dowodu. Reset dzienny musi przypadać o północy UTC. `fixed_minute_reset_reviewed` można włączyć wyłącznie po potwierdzeniu stałych okien 60 s i faktycznych nagłówków z poprzedniej odpowiedzi.

Po zaakceptowaniu odbioru uruchom poniższe polecenie.

```sh
python3 -m scripts.kb3_soccer_data_collector collect --execute --approval "$HOME/KB3/private/r11d-approval.json"
```

Licznik obowiązuje między procesami dla dokładnie tego pliku akceptacji. Po odbiorze pierwszej paczki kolejny plik wymaga `first_pilot_reviewed: true`. Dalsze fazy wymagają również `definitions_reviewed: true` i ukończonej poprzedniej fazy. Limity lokalne wynoszą 800 prób na dobę UTC i 30 w ruchomym oknie 60 s. Kolektor uwzględnia zweryfikowane saldo konta i zatrzymuje pobieranie przy 401, 403, 429, nieznanych nagłówkach lub wyczerpaniu salda. Po wygaśnięciu salda dziennego potrzebny jest aktualny dowód. Limit 50 obejmuje próbę początkową, błędy i wznowienia związane z jednym plikiem akceptacji.

Kolektor zapisuje rezerwację przed wysłaniem żądania. Poprawna odpowiedź, pokwitowanie i punkt wznowienia są zatwierdzane w jednej transakcji. Po przerwaniu uruchom to samo polecenie z tym samym archiwum. Zatwierdzone pozycje zostaną pominięte. Jeśli przerwanie nastąpi po rezerwacji i przed zapisem odpowiedzi, pakiet mógł dotrzeć do dostawcy. Taka próba obciąża licznik i wymaga sprawdzenia salda. Jej jednorazowe ponowienie wymaga świeżego dowodu i `interrupted_or_account_attempt_reviewed: true`. Dla 401/403/429 potrzebne jest także `account_issue_resolved: true`. Dla timeoutu lub przejściowego 5xx można zaakceptować jedno odroczone ponowienie przez `retry_transient: true`. Kolektor respektuje `Retry-After` i minimalny odstęp 60 sekund.

W SQLite są oddzielne, niezmienne tabele ciał odpowiedzi, pokwitowań i rezerwacji. SHA-256 deduplikuje oryginalne bajty. Kwarantannę sygnalizują kody decyzji i liczby w `plan`. Przy kolizji ciał dla tego samego endpointu aktywne pokwitowanie zachowuje pierwszą zatwierdzoną wersję. Uszkodzone JSON-y, treść błędów, odpowiedzi z danymi uwierzytelniającymi oraz odpowiedzi spoza zakresu zachowują wyłącznie wpis diagnostyczny i hash. Archiwum pozostaje na telefonie.

### Porównanie badawcze

Wygeneruj lokalny manifest istniejącym `python3 -m scripts.kb3_secondary_source_pilot --out ...`, na prywatnej bazie badań PitchAPI. Przekaż ten manifest i prywatny, ręcznie zweryfikowany crosswalk do `compare`. Opcjonalne `--pitch-history` uruchamia istniejący audyt jakości i używa statystyk z tej bazy do porównania. Wyjście zawiera wyłącznie zliczenia.

```sh
python3 -m scripts.kb3_soccer_data_collector compare --pilot-manifest "$HOME/KB3/private/pilot.json" --crosswalk "$HOME/KB3/private/crosswalk.json"
```

Crosswalk zawiera `matches` z polami `pitchapi_match_id`, `soccer_match_id`, `verified`, `evidence_uri`, oraz `teams` z polami `season`, `name`, `soccer_team_id`, `original_pitchapi_team_id`, `verified`, `evidence_uri`. Ustaw `license_reviewed` po weryfikacji licencji. Pole `yellow_semantics` przyjmuje `FULLTIME_YELLOW_EVENTS_INCLUDING_SECOND_YELLOW` wyłącznie po udokumentowaniu zgodności definicji, w tym drugiej żółtej i kartek ławki. `field_definition_evidence` mapuje nazwę każdego porównywanego pola na odnośnik do sprawdzonej definicji. Wymagane są wynik 90 minut, liga, sezon, identyfikatory obu klubów oraz różnica czasu rozpoczęcia do 15 minut. Rozdzielnie raportowane są brak wartości i wartość zero.

Porównanie strzałów, fauli, rożnych i czerwonych wymaga potwierdzenia definicji pola i pełnych 90 minut bez dogrywki. Sędzia pozostaje w prywatnym zapisie details, a XI typu `played` jest obserwacją retrospektywną. Modele xG dostawców porównuje się osobno. W Soccer Data shotmap i stats muszą mieć kompletne liczby strzałów obu stron w tych samych 90 minutach. Tolerancja xG wynosi `0.005 × (liczba strzałów + 1)` na stronę, co wynika z zaokrąglenia każdego strzału i sumy do dwóch miejsc. Warunek wymaga potwierdzenia precyzji definicji przed fazą shotmap. Odchylenie lub brak pokrycia trafia do kwarantanny. Dane zachowują klasę `RETROSPECTIVE_RESEARCH`, bez poświadczenia historycznego czasu publikacji oraz bez zapisu do baz PitchAPI.

### Raport offline

**PASS — 22 testy kolektora i 14 istniejących testów pilota oraz watchdoga.** Zestaw kolektora używa syntetycznych odpowiedzi, blokuje połączenia i sprawdza blokadę między dwoma procesami. Zweryfikowano limity UTC i ruchomej minuty, 401/403/429, limit i odstęp retry, wznowienie, deduplikację, paginację, chroniony zakres, błędny JSON, tożsamość, typy pól, null/zero, xG i filtrowanie sekretu.

```sh
python3 -m unittest discover -s tests -p 'test_kb3_soccer_data_collector.py'
python3 -m unittest discover -s tests -p 'test_kb3_secondary_pilot_watchdog.py'
```

Testy wykonano na Linuxie z Pythonem 3.12. Zgodność faktycznych plików R11b/R11c, parametrów GET, formatu nagłówków i działania w UserLAnd pozostaje do sprawdzenia lokalnie na telefonie. Środowisko testowe nie miało dostępu do plików właściciela ani do publicznej dokumentacji dostawcy. Kształty pól wejściowych w `kb3_soccer_data_schema.py` i testach opisują obsługiwany kontrakt offline. Gdy kontrakt odbiega od prywatnych odpowiedzi, walidacja zatrzymuje operację.
