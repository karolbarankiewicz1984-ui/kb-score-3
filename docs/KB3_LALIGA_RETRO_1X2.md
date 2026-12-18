# La Liga · retrospektywny benchmark 1X2 bez xG

18.12.2026 zweryfikowano podział i liczebności offline. Obliczenia rzeczywistych prognoz i metryk oczekują na odbiór draftu. [Rejestr KB3 w commicie f6322109](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/f6322109d2c0433e123509c09bcfbd8b08bb0e2e/docs/KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#la-liga--odbiór-podsumowania-lokalnego-audytu-codexa-i-decyzja-o-następnym-benchmarku-18122026)

## Protokół

Hipoteza dotyczy wpływu dodatkowych pełnych okien na prawdopodobieństwa wyniku po 90 minutach, mierzonego przede wszystkim przez Log Loss. Trzy CatBoost `1.2.8` używają ustawień Core5 (180 iteracji, głębokość 3, learning rate 0,035, L2 8, stały seed 20261104, 2 wątki) oraz identycznych meczów w każdym podzbiorze. Każde okno dokłada po 7 średnich dla obu drużyn (gole zdobyte, stracone, punkty, strzały, faule, rożne i żółte kartki). Macierze mają 14, 28 i 42 kolumny. Kalibracja i early stopping wyłączone. Wszystkie trzy modele i empiryczna referencja 1/X/2 z wygładzeniem Laplace'a używają wyłącznie wspólnych 197 meczów TRAIN. VALIDATION i HOLDOUT są oceniane z tymi samymi ustawieniami.

Referencja Elo używa istniejącego przeliczenia Step17 (`KB3_STEP17_ELO_ONLY_TRAIN720_DRAW_V1`, stały prior 168 remisów na 720 meczów Premier League z sezonów 2023/24 i 2024/25) i istniejącej aktualizacji Elo. Oceny drużyn odtwarzane są chronologicznie z wyników ESP od rozgrzewki, z retencją 0,85 po każdym upływającym sezonie. Jest to retrospektywny replay algorytmu, także dla spotkań bez kompletu statystyk. Obie referencje są oceniane na wspólnej próbie. [Elo-only Step17](STEP17_PARALLEL_ELO_CATBOOST_NOXG_FORWARD_2026-10-29.md)

Historia pochodzi z indeksu zakończonych meczów i oryginalnych obserwacji PitchAPI oraz potwierdzonych korekt kartek z wersjonowanej bazy recheck. Dla każdej drużyny i celu obowiązuje cutoff **kickoff − 2 h**. Wyniki poprzedników stają się dostępne przy **kickoff poprzednika + 3 h ≤ cutoff**. Używamy faktycznie ostatnich N z indeksu, także z poprzedniego sezonu. Brak choć jednego pola dla któregokolwiek poprzednika unieważnia to okno, a prawdziwe zero pozostaje zerem. Statystyki własnego meczu nie są cechą ani warunkiem kwalifikacji celu. Tabela obejmuje wyłącznie ESP 2023/24–2025/26. Jeden mecz rozgrzewki nie występuje w indeksie względem nominalnych 380. Dostępność źródła jest rekonstruowana chronologicznie, a zakres certyfikacji historycznego PIT pozostaje zerowy.

Raport pokazuje Log Loss, wieloklasowy Brier sum3, trafność top-1, ECE top-1 z 10 równymi przedziałami i tabelę niezawodności. Pokrycie to udział w zindeksowanych meczach danej fazy. Bootstrap losuje całe tygodnie kickoff UTC (ISO, 600 powtórzeń, stały seed), używając tych samych gier dla obu elementów każdej pary. Raportuje 95% przedziały percentylowe różnicy kandydat minus referencja dla czterech metryk, między długościami i względem obu baseline'ów. Wnioski mają charakter eksploracyjny, bez korekty wielokrotnych porównań. Przy próbie poniżej 80/25/25 albo mniej niż dwóch tygodniach w którejkolwiek fazie oceny skrypt zwraca `NO_GO` przed fit. Progi kontynuują minimum 80/25 ze Step17, z tym samym minimum 25 dla HOLDOUT.

## Zweryfikowana liczebność

Policzono na źródłowym SQLite o SHA-256 `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d` i recheck SHA-256 `95e108cabe777aed4d5d4b113b24cf6431685349456317323fa626301651dfe7`. Powtórne obliczenie przez niezależne rangowanie poprzedników w SQL dało identyczne liczebności. SHA-256 selektora wspólnych meczów `990a16f6a69efe78bc85f823cff67e3568d8462730e873daf956630f47180d7c`.

| Faza w UTC | Indeks / stats celu | Pełna historia obu drużyn 5 / 10 / 15 | Kompletne warianty 5 / 5+10 / 5+10+15 | Wspólna próba | Tygodnie wspólne |
|---|---:|---:|---:|---:|---:|
| Rozgrzewka 2023/24 | 379 / 378 | — | — | — | — |
| TRAIN 2024/25 | 380 / 380 | 367 / 352 / 337 | 308 / 246 / 197 | 197 (51,84%) | 35 |
| VALIDATION, VIII–XII 2025 | 171 / 171 | 158 / 144 / 129 | 132 / 102 / 79 | 79 (46,20%) | 16 |
| HOLDOUT, I–V 2026 | 209 / 209 | 209 / 209 / 209 | 189 / 173 / 157 | 157 (75,12%) | 20 |

Kompletność osobnych okien 5/10/15 jest taka sama jak kompletność odpowiadających im wariantów. Dłuższy kompletny łańcuch zawiera wszystkie wymagane krótsze. Granica VALIDATION/HOLDOUT to 01.01.2026 00:00 UTC. Pierwsze i ostatnie kickoffy wspólnej próby to odpowiednio 15.08.2024 19:30 i 25.05.2025 19:00, 15.08.2025 17:00 i 21.12.2025 20:00 oraz 02.01.2026 20:00 i 23.05.2026 19:00. `preflight.json` zawiera również kompletność każdego pola i odciski SHA każdego podzbioru.

W tym snapshocie cache ESP potwierdza 1 138 obserwacji i 1 029 zweryfikowanych par xG w trzech zakończonych sezonach. Pary cache xG dla 5/10/15 to 163/82/43 w 2023/24, 133/52/20 w 2024/25 i 111/12/1 w 2025/26. Daje to 407/146/64, bo 2026/27 wnosi w tym cache po 0 pełnych par do każdego okna. Liczniki dotyczą metodologii historycznego cache xG. Benchmark buduje własne okna bez xG i stosuje wcześniejszy cutoff.

## Wcześniejsze użycie tych meczów

Odtworzono wyłącznie selektory. Core5 obejmował wieloligową ablację xG i kartek w oknie 5. Na jego zachowanym SQLite z [commita 777f151](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/777f151a864705cd401ea19814c8c9088fed0e6d) zweryfikowano podziały 683/256 i 196/74 oraz dodatkowy TRAIN 904. Step17 porównywał warianty z/bez xG na kohortach kompletnych xG5. Odtworzono identyczne SHA selektorów we wszystkich 36 raportach Step17, na 17 wersjach SQLite. V3-R porównywał cechy last5 z/bez xG w badaniu wieloligowym. Odtworzono selektory 4550/1864 i 4555/1864 oraz dwa wewnętrzne foldy na bazie TRAIN. Nowy protokół testuje wyłącznie wpływ dłuższych okien ESP na identycznej, kompletnej i z góry ustalonej próbie. [Core5](KB3_CORE5_XG_YELLOW_MATCHED_RESEARCH_2026-11-05.md) · [Raporty Step17](../data/audits/step17_xg5_ablation) · [V3-R](KB3_V3R_CHRONO_RESEARCH_2026-11-16.md)

| Nowa faza i próba | Core5 fit / ocena | Step17 fit / ocena | V3-R fit / zewn. ocena / ocena walk-forward | Unikalne ze stwierdzonym użyciem |
|---|---:|---:|---:|---:|
| TRAIN, 380 z indeksu | 0 / 0 | 133 / 0 | 367 / 0 / 243 | 367 |
| TRAIN, 197 wspólnych | 0 / 0 | 63 / 0 | 197 / 0 / 153 | 197 |
| VALIDATION, 171 z indeksu | 0 / 0 | 51 / 53 | 77 / 71 / 77 | 153 |
| VALIDATION, 79 wspólnych | 0 / 0 | 20 / 22 | 43 / 32 / 43 | 76 |
| HOLDOUT, 209 z indeksu | 120 / 63 | 30 / 57 | 0 / 209 / 0 | 209 |
| HOLDOUT, 157 wspólnych | 98 / 45 | 23 / 42 | 0 / 157 / 0 | 157 |

Role mogą się nakładać między wcześniejszymi uruchomieniami. W rozgrzewce 327 z 379 meczów miało potwierdzone użycie (163 Step17 i 327 V3-R w TRAIN). Wspólna retrospektywna próba HOLDOUT ma **zero meczów niezależnych od zweryfikowanych wcześniejszych eksperymentów**. Trzy wspólne rekordy VALIDATION bez znalezionej ekspozycji nie stanowią dowodu niezależności od innych prac KB3.

## UserLAnd

Polecenia z katalogu osobnego checkoutu draftu z pełnym checkoutem archiwum. Potrzebny jest Python 3.11+ oraz biblioteka `cryptography` z istniejącego środowiska KB3. Właściwe uruchomienie wymaga również CatBoost `1.2.8` w lokalnym venv. Środowiska Android/ARM64 nie używano do testów.

```sh
KB3_PY="$HOME/KB3/venv/bin/python"
KB3_LALIGA_RUN="$HOME/KB3/private/laliga-retro-1x2-v1"
mkdir -p "$HOME/KB3/private"
"$KB3_PY" -m scripts.kb3_laliga_retro_1x2 preflight --outdir "$KB3_LALIGA_RUN"
```

Po odbiorze liczb z `preflight.json` i kodu uruchom benchmark w tym samym checkoutcie i z tym samym katalogiem uruchomienia.

```sh
"$KB3_PY" -m scripts.kb3_laliga_retro_1x2 benchmark --outdir "$KB3_LALIGA_RUN"
```

Tryb `preflight` zapisuje manifest bez fit i bez wyników oceny. Tryb `benchmark` sprawdza jego zgodność z bieżącym kodem, parametrami, źródłem i macierzami, po czym jednorazowo rezerwuje uruchomienie przez `benchmark.started`. Marker pozostaje także po błędzie fit lub oceny. Raport `benchmark.json` jest zapisywany po ukończeniu obu faz. Zachować marker wraz z manifestem i raportem. Źródła są otwierane tylko do odczytu, a dekompresja wymaga ok. 203 MB wolnego miejsca w katalogu prywatnym. Oba tryby są lokalne i nie wymagają kluczy ani sieci.

Testy offline uruchamia `python -m unittest discover -s tests -p test_kb3_laliga_retro_1x2.py -v`. CI sprawdza wersję syntetyczną ze stubem klasyfikatora. Lokalny test integracyjny w venv sprawdza także przypięty CatBoost na syntetycznych danych.
