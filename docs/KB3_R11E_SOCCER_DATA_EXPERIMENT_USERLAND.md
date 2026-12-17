# R11e · badanie statystyk Ekstraklasy z Soccer Data Pro

## Uruchomienie na OPPO

Po odbiorze draftu R11e uruchom polecenie z katalogu jego checkoutu w UserLAnd. Wymaga Pythona 3.10+ ze standardowym modułem SQLite z funkcją `json_extract`. Domyślny magazyn to istniejący `~/KB3/private/soccer-data/history.sqlite`.

```sh
python3 -m scripts.kb3_r11e_experiment
```

Przy niestandardowej lokalizacji dodaj `--store` ze ścieżką do katalogu zawierającego `history.sqlite`. Polecenie czyta bazę w jednej transakcji read-only. Sprawdza SQLite, powiązania, skróty SHA-256, zestaw stron listy, tożsamości i wyniki regulaminowe przez walidator R11d. Oczekuje 306 meczów w każdym sezonie i odpowiednio 305 oraz 306 checkpointów stats zgodnie z odbiorem R11d. Mecz bez statystyk pozostaje w historii z wynikiem z listy. Klucz i import R11d są zbędne do uruchomienia.

Po sukcesie `R11E_COMPLETE_OFFLINE` wskazuje prywatny plik `~/KB3/private/soccer-data/r11e-report-v1.json`. Plik zawiera agregaty i skróty protokołu oraz dopasowania. Polecenie zostawia zakończony raport na miejscu i przy drugim uruchomieniu zwraca `R11E_REPORT_ALREADY_EXISTS` przed otwarciem bazy. Przerwane uruchomienie bez ukończonego raportu można wznowić tym samym poleceniem. Raport i wejściowy SQLite pozostają na telefonie.

## Protokół v1

- Źródło i zakres obejmują wyłącznie Soccer Data Pro, Ekstraklasę 2023/24 i 2024/25. Wspólny pilot z 2025/26, PitchAPI i chroniony TEST pozostają poza kohortą. Czas publikacji oryginalnych statystyk jest nieudokumentowany. Raport ma status `RETROSPECTIVE_RESEARCH` i `formal_pit=false`.
- Cutoff to 90 minut przed kickoffem celu. Poprzednik wchodzi do historii, gdy od jego kickoffu minęły ponad 3 godziny przed tym cutoffem. To założenie retrospektywne. Okna 5/10/15 są liczone ze wszystkich meczów oraz osobno u siebie i na wyjeździe. W oknie pozostają braki, a średnia pola wymaga wszystkich N obserwacji. Wynik 90 minut zasila Elo dopiero po upływie opóźnienia. xG służy wyłącznie do audytu kompletności.
- Granice rozwoju przypadają na kickoffy o indeksach 144 i 251 w uporządkowanym terminarzu 2023/24, licząc od zera. Wspólny kickoff pozostaje w jednej części. Pierwszy odcinek służy dopasowaniu modeli. Środkowy służy dopasowaniu temperatury. Ostatni służy walidacji. Etykieta dopasowania i kalibracji musi dojrzeć przed pierwszym cutoffem kolejnej części. Temperaturę można oszacować przy co najmniej 100 meczach i 10 wynikach każdej strony progu, a przegląd skalibrowanych prognoz wymaga co najmniej 50 meczów.
- Do holdoutu 2024/25 przechodzą zamrożone parametry modeli, transformacje cech i temperatury. Wcześniejsze wyniki holdoutu aktualizują tylko okna i Elo po upływie opóźnienia. Kod dopasowuje parametry przed odczytem statystyk holdoutu. Wyniki walidacji i holdoutu raportowane są dla wszystkich dopuszczonych wariantów. Dalsza selekcja wymaga kolejnego niezależnego holdoutu.
- Bazowe Poisson i Negative Binomial używają wspólnego estymatora A8/A9 i rozkładów sum meczowych. Wariant skorygowany dopasowuje regularizowaną regresję Poissona na liczbach obu stron, z efektami drużyny i przeciwnika, Elo obu stron, flagą gospodarza i formą. Forma uśrednia dostępne pełne okna 5/10/15. Brak wszystkich okien daje neutralną wartość po standaryzacji z FIT. Rzadkie lub niewidziane drużyny korzystają ze wspólnego efektu. Wagi FIT mają okres połowicznego zaniku 120 dni. Wariant Negative Binomial używa tej samej skorygowanej średniej sumy i dyspersji NB2 z reszt FIT, z granicą Poissona przy braku dodatniej nadmiernej dyspersji.
- Progi badawcze dla sumy meczu to 24,5 faulu, 9,5 rożnego, 4,5 żółtej kartki, 24,5 strzału i 8,5 strzału celnego. Cztery pochodzą z konfiguracji A8/A9, a 4,5 dla żółtych kartek ustalono z góry na potrzeby R11e. Rozliczenie używa wartości Soccer Data zgodnie z walidacją R11d. Zgodność definicji kartek i pozostałych pól z PitchAPI lub z regulaminem operatora wymaga osobnego badania.

## Odczyt raportu

- `coverage` podaje pełny mianownik terminarza, obecność checkpointów, oba niepuste pola, pokrycie pełnych okien, rozkłady sum z kwartylami i liczbę wartości poza zakresem 3 IQR. Zero liczy się jako obserwacja. Jeżeli strzały celne przekraczają strzały ogółem po którejkolwiek stronie, raport zachowuje surową liczbę w agregatach jakości i pomija oba pola strzałowe tego meczu przy budowie cech i ocenie.
- `development` i `holdout` podają pokrycie par, MAE, średnią ujemną log-wiarygodność count, Brier sumowany po klasach, Log Loss i pięć przedziałów kalibracji prawdopodobieństwa OVER. Dla linii połówkowej Brier sumowany jest równy dwukrotności konwencji binarnej. Kalibracja ma oddzielne metryki po przeskalowaniu temperaturą i nigdy nie zmienia rozkładów count.
- `paired_week_bootstrap` podaje orientacyjne 95% przedziały różnic Brier i Log Loss z 600 sparowanych losowań bloków tygodni kickoffu. Wartość ujemna oznacza niższy błąd kandydata. Każde porównanie w danym polu obejmuje identyczne mecze. Odczyt przedziałów jest eksploracyjny przy pięciu polach i jednej lidze.

Testy offline z syntetycznym SQLite R11d, z pełnym terminarzem 612 meczów i jednym brakującym checkpointem:

```sh
python3 -m unittest discover -s tests -p 'test_kb3_r11e_experiment.py'
```
