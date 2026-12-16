# R11d — lokalny kolektor Soccer Data Pro

## UserLAnd

W osobnym katalogu dystrybucji UserLAnd uruchom poniższe polecenie. Wymaga Git i Pythona 3.10+.

```sh
git clone --depth 1 -b codex/r11d-soccer-data https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$HOME/kb3-r11d" && cd "$HOME/kb3-r11d" && python3 -m scripts.kb3_soccer_data_collector plan --from-private
```

Kolektor korzysta z biblioteki standardowej Pythona. Domyślne polecenie i `collect` bez `--execute` uruchamiają `plan`. Polecenia offline działają bez odczytu klucza. Plik klucza dla `collect --execute` to istniejący `~/KB3/private/soccer-data.key` z trybem 0600. Archiwum ma domyślną ścieżkę `~/KB3/private/soccer-data/`. Opcja globalna `--store` przyjmuje osobną prywatną ścieżkę poza repozytorium. Katalog archiwum musi należeć do użytkownika i mieć tryb 0700. Użyj systemu plików dystrybucji UserLAnd, który obsługuje uprawnienia, blokady i atomowe transakcje SQLite.

### Import R11b i R11c oraz plan

Istniejącą kopię z PR zaktualizujesz przez `git -C "$HOME/kb3-r11d" pull --ff-only`. `plan --from-private` rozpoznaje pliki i przechodzi ten sam import w pamięci, bez zapisu archiwum. Bez tej opcji `plan` odczytuje dotychczasowe punkty wznowienia z dysku. `import-legacy` zapisuje rozpoznane pliki w prywatnym archiwum.

```sh
python3 -m scripts.kb3_soccer_data_collector plan --from-private
python3 -m scripts.kb3_soccer_data_collector import-legacy
```

Obie operacje wykrywają pliki w `~/KB3/private` bez przepisywania identyfikatorów.

- `soccer-coverage-*.json`
- `soccer-pilot-*/{23-24,24-25,25-26}-{list,detail,stats,lineups}.json`

Inny prywatny katalog wejścia można podać przez `--from-private ŚCIEŻKA`. Import rozpoznaje mecz z listy i sprawdza jego ID, obie drużyny, sezon, UTC i wynik w czasie regulaminowym względem szczegółów. Poprawna para listy i szczegółów pozwala powiązać stats bez powtórzonego ID z zapisanym żądaniem R11c. Każde ID obecne w odpowiedzi podlega weryfikacji. W polu raportu `pilot_import.quarantine` są braki, niezgodności i pliki odrzucone. Przy kompletnej paczce sprawdź `coverage_files_found=1`, `pilot_files_found=12`, `accepted_files=13` i pustą kwarantannę. Ponowny import tych samych plików ma `new_receipts=0`. Opcja `import-legacy --manifest PLIK` nadal przyjmuje ręczny spis plików w niestandardowym układzie.

Katalog wejścia i pliki powinny być dostępne wyłącznie dla właściciela, odpowiednio w trybie 0700 i 0600. Zachowaj oryginalne bajty. Pokwitowanie listy R11c zapisuje parametry użyte w pilocie, czyli `season_id`, `status=finished` i `per_page=1`. Osobny klucz punktu wznowienia służy do deduplikacji. Puste pole czasu obserwacji oznacza dowód pośredni. Czas modyfikacji pliku oraz czas importu UTC mają osobne pola. [Rejestr R11](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md)

Plan używa lokalnego coverage i zapisanych punktów wznowienia. Dla 306 + 306 zakończonych meczów bez cache wylicza osiem stron i do 612 wywołań stats. Teoretyczny zakres z details, shotmap i lineups to do 2456 prób przed retry, czyli co najmniej cztery doby przy pułapie 800. Zaimportowane odpowiedzi dla konkretnego ID zmniejszają koszt. Strona próbki z jednym meczem zachowuje własne pokwitowanie, a przegląd pełnego terminarza korzysta ze stron po 100. Dla 2025/26 kolektor dopuszcza wyłącznie lokalny import pojedynczej strony próbki i powiązanych plików. Dostępne fazy to stats, details i lineups zakończonych meczów Ekstraklasy 2023/24 i 2024/25. Shotmap pozostaje zablokowany. Paginacja kończy się na `meta.total_pages` i zatrzymuje się przy niespójności z coverage.

### Późniejszy odbiór collect

Najpierw wykonaj offline `plan --from-private` i `import-legacy` na telefonie oraz sprawdź liczebności i kwarantannę. Przed pierwszym wywołaniem właściciel potwierdza zasady prywatnego przechowywania, przeznaczenie analizy i rzeczywisty plan konta. Konto musi być używane wyłącznie przez ten kolektor podczas zbierania.

Kolektor stosuje udokumentowane `X-RateLimit-Limit/Remaining/Reset` dla minuty oraz `X-Daily-Quota-Limit/Remaining/Reset` dla doby UTC. Nagłówki z faktycznego konta pozostają do sprawdzenia. Parser wymaga liczb całkowitych, a reset odczytuje jako czas w sekundach epoki Unix. Nieznany format lub saldo zatrzyma kolektor. W `initial_quota` potrzebne są `observed_utc` i obiekty `day`, `minute` z liczbowymi polami `limit`, `remaining`, `reset` z aktualnego dowodu. Reset dzienny musi przypadać o północy UTC. `fixed_minute_reset_reviewed` można włączyć po potwierdzeniu stałych okien 60 s i nagłówków z poprzedniej odpowiedzi.

#### Osobny test nagłówków do późniejszej akceptacji

Po offline na telefonie, przy niezależnie potwierdzonym dodatnim saldzie obu okien, właściciel może osobno zaakceptować **jedną próbę** następnej brakującej strony w fazie stats. Ustaw `max_attempts` na 1. Ta próba trafia do normalnej księgi i zapisuje punkt wznowienia, jeśli odpowiedź przejdzie walidację. Sprawdź prywatnie sześć liczb limitu, salda i resetu w pokwitowaniu, bez kopiowania klucza ani treści. Brak salda początkowego blokuje również ten test. Odbiór pierwszej próby i każda dalsza paczka wymagają oddzielnej akceptacji.

W prywatnym pliku `r11d-approval.json` ustaw fazę `stats`, uzgodniony `max_attempts` i zweryfikowane pola `terms_reviewed`, `pro_account_verified`, `exclusive_account_use`, `wire_contract_reviewed` oraz `userland_offline_reviewed`. Po odbiorze na telefonie zatwierdzone pola mają wartość `true`.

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

Porównanie strzałów, fauli, rożnych i czerwonych wymaga potwierdzenia definicji pola i pełnych 90 minut bez dogrywki. Stats korzysta z `data.overview.<stat>.all` przypisanego do zweryfikowanego meczu ligowego. Sędzia pozostaje w prywatnym zapisie details, a XI typu `played` jest obserwacją retrospektywną.

Parser shotmap weryfikuje identyfikator meczu, drużyny, listę strzałów i `meta.is_final`. Prywatne pokwitowanie zachowuje precyzję źródła w oryginalnych bajtach. Sama minuta i finalność odpowiedzi nie potwierdzają zakresu regulaminowego czasu i sposobu rozliczania samobójów ani serii rzutów karnych. Do czasu potwierdzenia tych definicji kolektor blokuje fazę shotmap, a lokalnie zaimportowany shotmap kieruje do kwarantanny. Modele xG dostawców pozostają odrębnymi obserwacjami. Dane mają klasę `RETROSPECTIVE_RESEARCH`, bez poświadczenia historycznego czasu publikacji oraz bez zapisu do baz PitchAPI.

### Raport offline

**PASS — 29 testów kolektora i 14 istniejących testów pilota oraz watchdoga.** Zestaw kolektora używa syntetycznych odpowiedzi, blokuje połączenia i sprawdza blokadę między dwoma procesami. Zweryfikowano limity UTC i ruchomej minuty, 401/403/429, limit i odstęp retry, wznowienie, deduplikację, paginację, chroniony zakres, błędny JSON, tożsamość, typy pól, null/zero, xG i filtrowanie sekretu.

```sh
python3 -m unittest discover -s tests -p 'test_kb3_soccer_data_collector.py'
python3 -m unittest discover -s tests -p 'test_kb3_secondary_pilot_watchdog.py'
```

Testy wykonano na Linuxie z Pythonem 3.12. Dane testowe są syntetyczne i mają strukturę odpowiedzi opisaną w sekcji odbioru PR #228. Test kompletnej paczki importuje 13 plików, przy powtórzeniu zapisuje 0 pokwitowań i potwierdza prawdziwe parametry listy R11c. Odbiór prywatnych plików w UserLAnd oraz odczyt salda z faktycznego konta pozostają do wykonania na telefonie. Podczas poprawek wykonano zero wywołań Soccer Data API.
