# R11f · benchmark Soccer Data Pro dla Ekstraklasy 2025/26

## UserLAnd

Uruchom w osobnym checkoutcie draftu R11f w UserLAnd, z katalogu repozytorium. Wymagany jest Python 3.10+ ze standardowym SQLite i funkcją `json_extract`. Domyślny magazyn to `~/KB3/private/soccer-data/history.sqlite`. Opcjonalne `--store` przyjmuje istniejący prywatny katalog poza repozytorium.

Najpierw zamroź warianty i odczytaj plan lokalnego cache:

```sh
"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_experiment freeze
"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_experiment plan
```

`freeze` zapisuje prywatny `r11f-freeze-v1.json` po dopasowaniu modeli i temperatur. `plan` odczytuje pokwitowanie pilota, strony terminarza i obecność checkpointów stats. Nie otwiera surowych odpowiedzi stats 2025/26. Oba polecenia działają bez klucza.

Po osobno zatwierdzonym uzupełnieniu danych, gdy plan zwróci `READY_FOR_OFFLINE_BENCHMARK`, wykonaj:

```sh
"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_experiment benchmark
```

`benchmark` sprawdza zamrożony protokół, parametry i skrót chronologicznych danych rozwojowych przed odczytem stats 2025/26. Po sukcesie raport agregatów znajdziesz w `~/KB3/private/soccer-data/r11f-report-v1.json`. Raport i zamrożenie są zapisywane atomowo, po jednym egzemplarzu. Przy brakach, zmianie danych rozwojowych lub niezgodności pokwitowań przebieg zatrzymuje się przed zapisaniem raportu. Baza jest otwierana w transakcji read-only. Dotychczasowy `r11e-report-v1.json` pozostaje źródłem historycznych wyników właściciela.

## Warianty i ocena

- Ekstraklasa Soccer Data Pro 2023/24 służy wyłącznie do dopasowania, 2024/25 wyłącznie do dopasowania temperatur, a 2025/26 do oceny. Etykiety FIT i CAL muszą dojrzeć przed 1 lipca UTC odpowiednio 2024 i 2025. Parametry zostają zamrożone przed odczytem próby R11f. Wcześniejsze mecze 2025/26 aktualizują tylko Elo i okna po hipotetycznej dojrzałości. R11e wyznacza cutoff 90 min przed meczem i opóźnienie poprzedników o ponad 3 h od kickoffu.
- Wspólny pilot z 23.05.2026 jest identyfikowany z pokwitowania R11d i wykluczany z oceny. Jego miejsce w terminarzu oraz wynik ligowy pozostają w chronologii Elo po dojrzeniu, a statystyki pilota są traktowane jako brak. Brak lub konflikt pokwitowania blokuje benchmark. Reguła R11e zachowuje kolejność okien, odróżnia brak od zera i wyłącza niespójną parę pól strzałowych.
- Referencje to 50/50 i empiryczna częstość OVER z FIT, wygładzona jako `(liczba OVER + 1)/(liczba meczów FIT + 2)`. Poisson, Negative Binomial i oba warianty z cechami korzystają z mechanizmów R11e. Raport zachowuje wszystkie cztery wersje surowe i dostępne wersje po kalibracji. Temperatura pochodzi wyłącznie z 2024/25, z siatki R11e przy co najmniej 100 obserwacjach i co najmniej 10 etykietach po każdej stronie progu. Brak dopasowania lub mniej niż 50 ocenianych meczów ma jawny status.
- Główne porównanie dla każdego rynku to log loss nominowanego skalibrowanego wariantu względem empirycznej częstości. Nominacje według opublikowanych agregatów R11e to adjusted NB dla fauli, Poisson dla rożnych i strzałów, NB dla żółtych kartek, adjusted Poisson dla strzałów celnych (remis w R11e). Porównania używają tych samych meczów w obrębie pola. Raport zawiera Brier sumowany po klasach, MAE i count NLL, liczebności i pokrycie, pięć przedziałów kalibracji OVER i UNDER, ECE oraz średnią różnicę między prognozowanym prawdopodobieństwem OVER i częstością OVER z 95% CI.
- Sparowane 95% CI dla różnic log loss i Brier obejmują porównania z referencjami i wariant po kalibracji minus wariant surowy. Bootstrap wykorzystuje 600 losowań tygodni ISO kickoffu, ze wspólnymi blokami dla obu porównywanych wariantów. Poniżej ośmiu tygodni raport zawiera wartości punktowe i status braku CI. Wniosek o kalibracji w średniej wynika z położenia zera względem przedziału. Przedziały są eksploracyjne, warunkowe względem zamrożonych dopasowań, bez korekty wielokrotnych porównań.
- 2025/26 był używany w innych pracach KB3. R11f dotyczy retrospektywnego porównania zamrożonych wariantów Soccer Data w jednej lidze. Raport oznacza `formal_pit=false` i uwzględnia ograniczenie historycznego czasu dostępności danych. Zakres badania obejmuje prawdopodobieństwa i statystyki meczowe, bez kursów i ROI.

## R11e · wyniki z rejestru KB3

Rzeczywiste agregaty odczytane przez właściciela z zachowanego raportu R11e dla sezonu 2024/25. Każde pole miało 144/106/55 meczów FIT/CAL/VAL w 2023/24 oraz 306 w holdoucie 2024/25. Komórki podają Brier / log loss przed → po kalibracji.

| Pole | OVER / UNDER | Poisson | NB | Poisson + cechy | NB + cechy |
|---|---:|---|---|---|---|
| Faule | 145/161 | .5738/.7711 → .5206/.7140 | .5423/.7366 → .5122/.7054 | .5690/.7990 → .5034/.6975 | .5658/.7926 → .5024/.6962 |
| Rożne | 168/138 | .4975/.6907 → .4967/.6899 | .4989/.6921 → .4985/.6916 | .5322/.7352 → .5032/.6968 | .5322/.7352 → .5032/.6968 |
| Żółte kartki | 118/188 | .4951/.6883 → .4932/.6864 | .4902/.6833 → .4867/.6798 | .5196/.7149 → .5092/.7029 | .5156/.7103 → .5111/.7051 |
| Strzały | 227/79 | .4233/.6156 → .4142/.6060 | .4291/.6216 → .4202/.6123 | .4884/.6839 → .4775/.6698 | .4884/.6839 → .4775/.6698 |
| Strzały celne | 153/153 | .5088/.7020 → .5018/.6950 | .5088/.7020 → .5018/.6950 | .5285/.7261 → .5003/.6935 | .5285/.7261 → .5003/.6935 |

Kalibracja obniżyła oba błędy we wszystkich 20 kombinacjach. Najlepszy skalibrowany log loss dla fauli (.6962) i strzałów celnych (.6935) pozostawał powyżej `ln(2)` dla 50/50. Przedziały R11e dotyczą wersji surowych. Wyniki służą do ustalenia nominacji przed oceną R11f. [Rejestr KB3, wpisy R11e i R11f](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/ed208479766bef29f03d2bcb32090ecbe39f63f3/docs/KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#L150-L188)

## Kontrolowane uzupełnienie 2025/26 w UserLAnd

Użyj gałęzi draftu z kolektorem i istniejącego katalogu `~/KB3/private/soccer-data`. Zachowaj lokalny `r11f-freeze-v1.json`. Kolektor sprawdza jego zgodność z protokołem, dopasowaniem i historią 2023/24–2024/25 oraz weryfikuje zapisany terminarz i statystyki obejrzanego pilota. Plan jest tylko do odczytu i działa bez klucza.

```sh
"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_acquire plan
```

Dla stanu opisanego w rejestrze plan zbierania obejmuje 4 brakujące strony (100 meczów na stronę), 305 zapytań o statystyki drużyn i 18 kontroli limitów, czyli 327 prób przed ponowieniami. Wczesny szacunek 325 zakładał pakowanie stron i statystyk razem. Odbiór pierwszej strony i ponowne przeliczenie po pełnym terminarzu wydzielają dwie paczki stron. Zweryfikowany pilot i obecne checkpointy pozostają w archiwum. Za komplet odpowiada status `R11F_ACQUISITION_COMPLETE`.

Poniższe dwa polecenia wykonują rzeczywiste GET. Uruchom je tylko po osobnej decyzji właściciela, z potwierdzonymi warunkami dostępu, kontraktem odpowiedzi, odbiorem offline i wyłącznym użyciem konta. Pierwszą próbę zaplanuj po resecie doby UTC względem ostatnich prób w archiwum. Kolektor sam odczyta bieżące saldo przez probe i sprawdzi powiązanie istniejącego klucza z kontem R11d.

```sh
"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_acquire first-page \
  --approve-calls 2 --confirm-account-reviewed
```

Pierwszy etap obejmuje jedną kontrolę limitów i najwyżej pierwszą stronę. Po `R11F_FIRST_PAGE_REVIEW_REQUIRED` sprawdź status, liczbę zweryfikowanych stron w `plan` i saldo zwrócone w prywatnym podsumowaniu paczki. Po odbiorze pierwszej strony zatwierdź łączny pułap 350 prób dla R11f, obejmujący także pierwszy etap. `--approve-stats 305` ogranicza zgodę do meczów kwalifikowanych.

```sh
"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_acquire resume \
  --approve-calls 350 --approve-stats 305 --confirm-account-reviewed --review-first-page
```

Kolektor automatycznie przelicza braki po komplecie stron, po czym pobiera wyłącznie statystyki kwalifikowanych meczów bez checkpointu. Powtórzenie `resume` po czystej przerwie korzysta z istniejących pokwitowań i tego samego budżetu. Zapis i blokada pozostają wspólne z R11d. Poprzednia zgoda i licznik kampanii 650 prób dotyczą R11d.

Każda paczka obejmuje najwyżej 20 pobrań danych i osobną kontrolę limitów. Kolejna paczka zaczyna się co najmniej 61 sekund po ostatniej próbie lub obserwacji limitu. Księga wspólnego konta obejmuje rezerwacje prób danych i probe z obu kampanii, również błędy. Obowiązuje jednocześnie 800 prób na dobę UTC i 30 na ruchomą minutę lokalnie oraz nagłówki limitów konta 1000/dobę i 60/min. Niepotwierdzone saldo, 401/403/429, 404, konflikt danych lub próba bez pokwitowania wymagają przeglądu. Kolektor nie ponawia ich automatycznie i nie tworzy zastępczych statystyk.

## Weryfikacja offline

```sh
python3 -m unittest discover -s tests -p 'test_kb3_r11*.py'
python3 -m unittest discover -s tests -p 'test_kb3_soccer_data_*.py'
```
