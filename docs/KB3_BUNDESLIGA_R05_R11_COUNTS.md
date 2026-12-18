# Bundesliga R05/R11 — audyt PitchAPI i preflight modeli count

Punkt odniesienia to `main` w commicie `e32b9577b4b8ef4858e73a4cca65d62bb45450c4`. Retrospektywa La Liga jest zamknięta. R13 La Liga pozostaje na `BLOCKED_NO_COMPLETE_WINDOWS`. Lokalny cache Step17 miał 38 meczów ze statystykami przy 760 wpisach indeksu i nie zapewnił pełnego okna dla żadnego z 9 celów, w żadnym z trzech pól. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) · [Draft R13 #234](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/234)

## Wcześniejsze badania

- **A7/P2** obejmował GER. P2 mierzył dostępność par i wiązał wartości czterech natywnych pól z dowodem `All = FirstHalf + SecondHalf`. A7 dopasował statyczne Poisson/NB na wcześniejszym podziale. Nowe pytanie dotyczy wkładu dokładnych okien last5/10/15 w sparowanym benchmarku count Bundesligi. Statyczne modele stanowią kontrolę dopasowaną na tym samym TRAIN co okna. [#191](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/191) · [#204](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/204) · [#205](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205)
- **V3-R, Core5 i Step17** badały 1X2, w tym wpływ xG, kartek i formy na CatBoost. Ponownie odczytano wyłącznie ich selektory. Dla Core5 użyto oryginalnego SQLite o SHA `0eae525f…` i potwierdzono liczebności 683/256, 196/74 oraz 904 w poszerzonym TRAIN. Dla V3-R użyto SQLite i rechecków z commita `dd28610` i potwierdzono 4550/1864. Dla Step17 odtworzono SHA selektora najnowszego zachowanego przebiegu korzystającego z tego samego snapshotu. [Core5 #161](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/161) · [V3-R #179](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/179) · [Raport Step17](../data/audits/step17_xg5_ablation/STEP17_XG5_ABLATION_50179542101_1.json)
- **R11e/f oraz #232–234** dotyczyły Soccer Data w POL albo PitchAPI w ESP. #233 jest wzorcem protokołu, kodu porównania i kryteriów preflightu. W przejrzanym rejestrze, kodzie i PR-ach nie znaleziono równoważnego sparowanego benchmarku statystyk meczowych dla GER. [#229](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/229) · [#230](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/230) · [#232](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/232) · [#233](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/233)

Przecięcia po ID z meczami mającymi surowe okno last15 po konserwatywnym filtrze terminarza. Te liczby to górne granice przed dopasowaniem dowodu A7 dla celu i poprzedników.

| Wcześniejsza rola | Rozgrzewka | TRAIN | VALIDATION | HOLDOUT |
|---|---:|---:|---:|---:|
| Core5 TRAIN, suma unikatowych ID z porównanych wariantów | 1 | 1 | 0 | 124 |
| Core5 VALIDATION, suma unikatowych ID | 0 | 0 | 0 | 37 |
| V3-R oryginalny TRAIN | 170 | 216 | 50 | 0 |
| V3-R oryginalna VALIDATION | 0 | 0 | 49 | 171 |
| Step17 #50179542101 TRAIN | 77 | 89 | 2 | 0 |
| Step17 #50179542101 VALIDATION | 0 | 0 | 19 | 32 |

Wszystkie 171 meczów planowanego HOLDOUT widziała już walidacja V3-R. Wyniki count będą retrospektywne. Preflight z plikami A7 dodatkowo wykaże wcześniejsze role A7 w indeksie i na wspólnej próbie każdego pola.

## Audyt sezonów 2023/24–2025/26

Źródło to [wersjonowany snapshot SQLite](../data/research/historical_multistat/observations.sqlite.gz.manifest.json), surowy SHA-256 `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`. Każdy sezon ma 18 drużyn. W 2024/25 brakuje jednej z 306 skierowanych par gospodarz–gość; para nie występuje również w zachowanych indeksach Core5 ani V3-R. Nie ustalono terminu ani przyczyny. Do wyznaczania okien używamy zakończonych meczów z indeksu. Jeżeli okno obejmuje historię jednej z dwóch drużyn z niepełnego sezonu, preflight odrzuca je przed dopasowaniem dowodów okresu.

| Faza UTC | Indeks / obserwacje | Pary na każde z 4 pól | Okna 5 / 10 / 15 w indeksie | Okna 5 / 10 / 15 po filtrze terminarza | Pary żółtych | Pary xG ze statusem VERIFIED |
|---|---:|---:|---:|---:|---:|---:|
| Rozgrzewka 2023/24 | 306 / 306 | 306 | 261 / 216 / 170 | 261 / 216 / 170 | 237 | 277 |
| TRAIN 2024/25 | 305 / 305 | 305 | 295 / 285 / 276 | 234 / 225 / 216 | 222 | 278 |
| VALIDATION VIII–XII 2025 | 135 / 135 | 135 | 130 / 125 / 120 | 126 / 116 / 106 | 99 | 113 |
| HOLDOUT I–V 2026 | 171 / 171 | 171 | 171 / 171 / 171 | 171 / 171 / 171 | 124 | 151 |

Indeks zawiera **917 z 918 oczekiwanych meczów**. Każdy z 917 wpisów ma parę `fouls`, `corners`, `total_shots` i `ShotsOnTarget`. Sprawdzono tożsamość par, czas obserwacji, status badawczy, składnię SHA payloadu, typy liczników, sprzeczne duplikaty oraz relację celne ≤ wszystkie. Raport liczy braki jawnie i zachowuje poprawne zera. Niezależne zapytanie SQL potwierdziło liczebność par i okien dla sześciu pól.

- **Żółte kartki** mają 682 kompletne pary. Po filtrze terminarza okna 5/10/15 dają kolejno 17/1/0, 15/1/0, 4/0/0 i 3/0/0. Zachowane rechecki zawierają 176 potwierdzeń oraz 6 konfliktów Team Stats z eventami. **Czerwone kartki** mają 917 par i takie samo pokrycie okien jak cztery pola, ale brakuje dopuszczonego dowodu okresu i jednolitej definicji obu typów kartek. Kartki służą wyłącznie do audytu.
- **xG** ma 819 zweryfikowanych liczbowo par w snapshotcie. W 98 meczach snapshot dokumentuje różnicę między Team Stats i shotmap. Zachowany rejestr rechecków dla tych sezonów ma 98 odpowiadających statusów `XG_DISAGREEMENT_PERSISTS`. W snapshotcie nie ma pierwotnego czasu publikacji dla żadnej z 917 obserwacji. xG służy wyłącznie do audytu.
- **Dowód okresu** dla czterech kandydatów pochodzi z istniejącej prywatnej kohorty A7. Preflight sprawdza powiązanie kohorty z pokwitowaniem A7 oraz porównuje ID meczu, kickoff, obie drużyny, czas obserwacji, SHA payloadu i obie wartości pola. Sprawdza tak samo cel i każdego poprzednika. Cloud uruchomił audyt bez prywatnej pary A7 i otrzymał `BLOCKED_A7_PERIOD_EVIDENCE_MISSING`, z zerem dopuszczonych pól. Pokrycie po dowodzie okresu pozostaje do sprawdzenia w UserLAnd.

## Protokół benchmarku

TRAIN obejmuje wyłącznie Bundesligę 2024/25. Sezon 2023/24 dostarcza rozgrzewki. Podział VALIDATION/HOLDOUT wypada 01.01.2026 o 00:00 UTC. Cutoff to kickoff −2 h. Poprzednik musi osiągnąć dojrzałość kickoff +3 h ściśle przed cutoffem. Okna biorą dokładnie ostatnie N meczów obu drużyn z indeksu, także z poprzedniego sezonu. Brak wartości lub dowodu okresu w jednym z tych meczów dyskwalifikuje dane okno. W kolejnych prognozach historii mogą dostarczyć wcześniejsze, już dojrzałe mecze VALIDATION/HOLDOUT. To rekonstrukcja kolejności zdarzeń z późniejszych odczytów, bez certyfikacji historycznego czasu publikacji.

Dla każdego pola wszystkie warianty korzystają z identycznych meczów na przecięciu last5/10/15. Minimum to 100 TRAIN oraz po 50 meczów i 8 tygodni UTC w VALIDATION i HOLDOUT. Ustalone w #233 progi analityczne sumy obu stron to 24,5 faulu, 9,5 rożnego, 24,5 strzału ogółem i 8,5 celnego.

Po odbiorze preflightu parametry zostaną wyznaczone osobno dla każdego pola, wyłącznie z dopuszczonych meczów **TRAIN Bundesligi**. Poisson i NB używają średniej, dyspersji i średnich dom/wyjazd GER. NB przy braku nadmiernej dyspersji przechodzi w granicę Poissona. Referencja empiryczna stosuje `(liczba OVER w TRAIN + 1)/(N TRAIN + 2)`. Obie rodziny porównują model statyczny oraz last5, last5+10 i last5+10+15. W oknie stopa drużyny uśrednia liczniki „za” drużyny i „przeciw” rywala, a pięć pseudomeczów ściąga ją do średniej ligowej TRAIN. Stopa każdej strony jest korygowana proporcją dom/wyjazd TRAIN, a wariant zagnieżdżony uśrednia stopy włączonych okien. Dyspersja NB jest wspólna dla wariantów pola.

Raport przewiduje Log Loss, Brier sum3, ECE OVER z 5 przedziałami oraz MAE i NLL dla count. Sparowane różnice LL i Brier względem empirycznej referencji, wariantu statycznego i krótszego okna mają eksploracyjne 95% CI z 600 resampli całych tygodni UTC. Raport porównuje też NB z Poissonem na każdym poziomie okna. Protokół bada przyrost względem kontroli i pozostawia wyniki w ścieżce badawczej. Obejmuje zero kursów, ROI, rozliczeń i kalibracji dobieranej na HOLDOUT.

## UserLAnd — preflight do odbioru

Użyj odrębnego checkoutu i istniejącego badawczego Pythona 3.11+ z `cryptography` dla plików A7. Audyt bez A7 działa w standardowym Pythonie. Pobranie gałęzi z GitHuba i dalsze kroki są oddzielone. Po pobraniu kodu preflight działa offline.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch research/bundesliga-r05-r11-counts \
  https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$HOME/kb3-bundesliga-counts"
cd "$HOME/kb3-bundesliga-counts"
git sparse-checkout set scripts src tests data/research/historical_multistat
git rev-parse HEAD
"$HOME/KB3/private/laliga-venv-128/bin/python" \
  -m unittest discover -s tests -p 'test_kb3_bundesliga_count_preflight.py'
```

Istniejący SQLite z La Liga #233 nadaje się po sprawdzeniu tego samego SHA. Jeżeli go brakuje, przygotuj prywatną kopię z archiwum. Potrzeba ok. 203 MB wolnego miejsca.

```bash
umask 077
mkdir -p "$HOME/KB3/private"
db="$(mktemp "$HOME/KB3/private/bundesliga-counts-source.XXXXXX")"
gzip -dc data/research/historical_multistat/observations.sqlite.gz > "$db"
sha256sum "$db"
```

Podstaw lokalizacje **istniejących** plików `PRIVATE_COHORT.json` i `COHORT_REPORT.json` użytych dla #233. Jeśli masz ich kopię pod inną nazwą, wskazuj konkretne pliki. Jeżeli ich brakuje, pomiń oba argumenty A7 i zapisz audyt z oczekiwanym statusem blokady w odrębnym katalogu.

```bash
run="$HOME/KB3/private/bundesliga-r05-r11-v1"
"$HOME/KB3/private/laliga-venv-128/bin/python" \
  -m scripts.kb3_bundesliga_count_preflight preflight --db "$db" --outdir "$run" \
  --a7-cohort "$HOME/KB3/private/PRIVATE_COHORT.json" \
  --a7-receipt "$HOME/KB3/private/COHORT_REPORT.json"
```

Do odbioru wystarczy SHA `preflight.json` wypisany przez polecenie, status, `candidate_fields`, `blocked_fields` oraz `common_n`, `common_weeks` i `a7_roles_in_common` dla każdej fazy pola. `READY_FOR_REVIEW` zgłasza pola do odbioru. Późniejszy tryb benchmarku wymaga przekazania SHA zaakceptowanego manifestu, ponownie sprawdza skróty wejść i zakłada jednokrotny marker `benchmark.started`. Do tego czasu uruchamiaj wyłącznie preflight. Zachowaj prywatne pliki A7 oraz marker lokalnie.
