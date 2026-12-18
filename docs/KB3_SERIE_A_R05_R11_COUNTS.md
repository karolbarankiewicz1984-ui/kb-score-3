# Serie A R05/R11 — audyt PitchAPI i preflight modeli count

Punkt odniesienia to `main` w commicie `092589e82c8bedf75f1ad148b2eca8224e124fad`. Porównanie korzysta z tego samego modułu `src/kb3_rolling_count_comparison.py` co Ligue 1. Plik pochodzi bez zmian z headu PR #236 `8a633b8c83ab842ae8dd9da0888214d545ccd59c`, blob `26b0515b9dfb4ad2c477a117a73bd3601d7e0fed`. Retrospektywa Ligue 1 jest zakończona z decyzją wdrożeniową NO-GO. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) · [La Liga #233](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/233) · [Bundesliga #235](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/235) · [Ligue 1 #236](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/236)

## Terminarz i 45 brakujących obserwacji

W każdym sezonie indeks ma 20 drużyn i wszystkie 380 uporządkowanych par gospodarz–gość. Identyfikatory klubów powiązano z openfootball po jednoznacznych meczach z tą samą datą i wynikiem. Potem uzgodniono 1140 par oraz wszystkie lokalne daty. Sprawdzono zgodność wszystkich 1130 wyników dostępnych w obu źródłach. Openfootball nie ma wyników ostatniej kolejki 2024/25, a pięć godzin kickoff różni się o 5–25 minut. Do obliczeń używamy przypiętych godzin UTC z indeksu PitchAPI. [Manifest SQLite](../data/research/historical_multistat/observations.sqlite.gz.manifest.json) · [Step10](STEP_10_ACCEPTANCE.md#2-liga--sezon--skąd-wzięły-się-nadmiarowe-mecze) · [2023/24](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2023-24/it.1.json) · [2024/25](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2024-25/it.1.json) · [2025/26](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2025-26/it.1.json)

Połączenie tabel po `(scope, match_id)` potwierdza **1095/1140** obserwacji. Wszystkie 45 rekordów bez statystyk należy do okresu 19.08–24.09.2023 UTC. Brakuje wszystkich 40 z kolejek 1–4 i pięciu z kolejki 5. Prywatny `preflight.json` zawiera ID i godziny tych spotkań. Układ jest zgodny ze stosowaną w backfillu preferencją gęstych i nowszych bloków. Dostępne agregaty batchy nie pozwalają rozstrzygnąć, czy wystąpiła wcześniejsza nieudana próba pobrania konkretnego ID. [Raport 16.12](../data/pit_sidecar/historical_multistat/2026-12-16/run-49816880588-1-summary/ROLLING_AFTER_RECHECK.json) · [Selektor backfillu](../scripts/kb3_historical_pitchapi_backfill.py)

Dwa mecze rozegrano w dwóch terminach. Udinese–Roma przerwano 14.04.2024 i wznowiono 25.04.2024 (`m_1cLuiO`). Fiorentina–Inter przerwano 01.12.2024 i wznowiono 06.02.2025 (`m_49L5MI`). Oba zachowują pozycję z datą wznowienia w indeksie. Ich liczniki są wyłączone jako cele i poprzednicy do czasu potwierdzenia, że statystyki obejmują obie części. Przełożone w całości Atalanta–Fiorentina (02.06.2024) i Bologna–Milan (27.02.2025) pozostają pod faktyczną datą rozegrania.

## Pokrycie pól i okien

Poniższe liczby dotyczą każdego z czterech natywnych pól `fouls`, `corners`, `total_shots` i `ShotsOnTarget`. Sprawdzono ID, strony, kickoff, zegar obserwacji, SHA payloadu, typy liczników, sprzeczne duplikaty oraz relację celne ≤ ogółem. Niezależne SQL potwierdziło liczby okien z pozycji obu drużyn w pełnym indeksie.

| Faza UTC | Indeks / obserwacje | Pary na pole surowe → po kwarantannie | last5/10/15 surowe | last5/10/15 po kwarantannie, przed A7 | Okna z brakującym poprzednikiem |
|---|---:|---:|---:|---:|---:|
| Rozgrzewka 2023/24 | 380 / 335 | 335 → 334 | 283/232/183 | 272/221/172 | 47/48/47 |
| TRAIN 2024/25 | 380 / 380 | 380 → 379 | 365/351/338 | 355/324/293 | 0/0/0 |
| VALIDATION VIII–XII 2025 | 166 / 166 | 166 → 166 | 156/146/137 | 156/146/137 | 0/0/0 |
| HOLDOUT I–V 2026 | 214 / 214 | 214 → 214 | 214/214/214 | 214/214/214 | 0/0/0 |

Ostatnia kolumna liczy cele z dostępną parą, poza kwarantanną, z co najmniej N pozycjami w historii każdej drużyny i przynajmniej jednym brakującym rekordem w tych pozycjach. Mianownik zmienia się z długością okna. Brakujące 45 obserwacji wyklucza również ich własne cele rozgrzewkowe. Górna granica wspólnej próby to **293 TRAIN / 137 VALIDATION / 214 HOLDOUT** na pole przed A7.

Żółte kartki mają 857 par surowych i 856 po kwarantannie. Okna 5/10/15 po kwarantannie według faz to **48/5/0**, **16/0/0**, **11/2/1** i **6/0/0**. Rechecki wykazały 163 zgodności z eventami i 19 konfliktów. Czerwone mają takie samo pokrycie jak cztery pola count. Oba rodzaje kartek są zablokowane z powodu nierozstrzygniętego zakresu okresu i definicji. xG służy wyłącznie do audytu. Snapshot ma 983 wpisy `VERIFIED`, 112 rozbieżności Team Stats–shotmap i zero zachowanych zegarów pierwszej publikacji.

## Wcześniejsze wykorzystanie spotkań

- **P2/A6/A7** badały kompletność i zgodność okresów `All = FirstHalf + SecondHalf`. A7 obejmuje statyczne Poisson i NB dla czterech pól w ITA w wieloligowej kohorcie 7329 spotkań. Ten sam dowód okresu służy do dopuszczenia licznika. Statyczne modele w Serie A są kontrolami dla rolling i po odbiorze zostaną dopasowane na tej samej wspólnej próbie TRAIN. A8/A9 dotyczyły przyszłych prognoz i rozliczenia. [P2 #191](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/191) · [A6 #204](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/204) · [A7 #205](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205)
- **Core5, V3-R i Step17** używały ITA w badaniach 1X2 nad formą, kartkami i xG. Dla Core5 odtworzono selektory 683/256 bazowo, 196/74 przy kompletnym xG i 904 w poszerzonym TRAIN z oryginalnego SQLite o SHA `0eae525f…`. V3-R odtworzył podział 4550/1864 ze snapshotu `dd28610`. Step17 odtworzył zgodny SHA selektora z najnowszego zachowanego raportu i 265/86 meczów ITA. Przecięcia obliczono wyłącznie odczytem selektorów i ID. [Core5 #161](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/161) · [V3-R #179](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/179) · [Step17 #50179542101](../data/audits/step17_xg5_ablation/STEP17_XG5_ABLATION_50179542101_1.json)
- R11e/f badał Soccer Data w Polsce, #232 badał 1X2 w Hiszpanii, a #233, #235 i #236 badały count w Hiszpanii, Niemczech i Francji. Przegląd rejestru, repozytorium i poprzednich PR-ów nie wykazał równoważnego sparowanego benchmarku count last5/10/15 dla Serie A. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md)

| Wcześniejsza rola | Rozgrzewka | TRAIN | VALIDATION | HOLDOUT |
|---|---:|---:|---:|---:|
| Core5 TRAIN, suma unikatowych ID z wariantów | 1 | 0 | 0 | 93 |
| Core5 VALIDATION, suma unikatowych ID z wariantów | 0 | 0 | 0 | 49 |
| V3-R oryginalny TRAIN | 172 | 293 | 56 | 0 |
| V3-R oryginalna VALIDATION | 0 | 0 | 65 | 214 |
| Step17 #50179542101 TRAIN | 65 | 103 | 3 | 0 |
| Step17 #50179542101 VALIDATION | 0 | 0 | 24 | 58 |

Przecięcia dotyczą kandydatów z surowym last15 po kwarantannie, przed A7. Wszystkie 214 potencjalnych meczów HOLDOUT wystąpiło już w walidacji V3-R. Dowolny podzbiór dopuszczony przez A7 również jest retrospektywny. Dokładne role A7 podaje preflight po wczytaniu prywatnej pary.

## Protokół do odbioru

- Tylko Serie A 2024/25 zasila TRAIN. 2023/24 służy do rozgrzewki. VALIDATION kończy się przed 01.01.2026 00:00 UTC, kiedy zaczyna się HOLDOUT.
- Cutoff to kickoff celu −2 h. Dla obu drużyn bierzemy dokładne ostatnie N pozycji w indeksie, także z poprzedniego sezonu. Kickoff każdego poprzednika +3 h musi przypadać ściśle przed cutoffem. Brak rekordu, wartości, dowodu A7 lub dojrzałości unieważnia okno. Późniejsze spotkania mogą używać wcześniej dojrzałych meczów VALIDATION i HOLDOUT. Jest to rekonstrukcja chronologiczna z późniejszych odczytów, bez poświadczenia historycznego PIT.
- Dowód A7 dla celu i każdego poprzednika musi zgadzać się po ID, kickoffie, obu drużynach, czasie obserwacji, SHA payloadu i obu wartościach pola. Porównywane modele dostają te same ID z przecięcia last5/10/15 w obrębie pola. Minimum to 100 TRAIN oraz po 50 meczów i 8 tygodni UTC w VALIDATION i HOLDOUT.
- Linie sumy obu drużyn to 24,5 dla fauli i strzałów ogółem, 9,5 dla rożnych i 8,5 dla strzałów celnych. Dziewięć wariantów obejmuje referencję empiryczną `(k + 1)/(N + 2)` oraz statyczne i trzy zagnieżdżone warianty rolling każdej rodziny. Średnie suma/dom/wyjazd, dyspersja NB oraz częstość referencyjna pochodzą z dopuszczonego TRAIN Serie A. Rolling używa pięciu pseudomeczów jak w #236.
- Raport zwraca Log Loss, Brier sum3, ECE OVER w pięciu przedziałach oraz MAE i NLL dla rozkładów count. Nominuje najlepszy spośród sześciu rolling na VALIDATION według Log Loss, a dokładne remisy rozstrzyga nazwą. Raportuje sparowane eksploracyjne 95% przedziały różnic Log Loss i Brier względem empirycznej referencji, statycznej rodziny, poprzedniego okna i, dla NB, Poissona na tym samym oknie. Bootstrap losuje 600 całych tygodni UTC. Protokół pomija kalibrację, kursy, ROI i rozliczenia.

## UserLAnd — uruchomienie lokalnego preflightu

Użyj oddzielnego checkoutu i istniejącego Pythona 3.11+ z `cryptography`. Poniższe polecenia pobierają wersjonowany kod i snapshot z GitHuba. Porównaj wydrukowany HEAD z rewizją draftu przeznaczoną do odbioru. Kolejne kroki działają offline.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch research/serie-a-r05-r11-counts \
  https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$HOME/kb3-serie-a-counts"
cd "$HOME/kb3-serie-a-counts"
git sparse-checkout set scripts src tests data/research/historical_multistat
git rev-parse HEAD
git status --porcelain
py="$HOME/KB3/private/laliga-venv-128/bin/python"
"$py" -m unittest discover -s tests -p 'test_kb3_serie_a_count_preflight.py'
```

Wskaż istniejące SQLite z #236, jeżeli ma surowy SHA-256 `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`. Jeśli go nie masz, rozpakuj śledzony gzip do nowego prywatnego pliku. Rozpakowany snapshot zajmuje ok. 203 MB. Preflight sprawdza SHA SQLite i bazy rechecków.

```bash
umask 077
db="$HOME/KB3/private/laliga-counts-source-v1.sqlite"
if [ ! -f "$db" ]; then
  db="$(mktemp "$HOME/KB3/private/serie-a-counts-source.XXXXXX")"
  gzip -dc data/research/historical_multistat/observations.sqlite.gz > "$db"
fi
sha256sum "$db"
```

Użyj tej samej istniejącej pary A7 co przy #236, podstawiając rzeczywiste ścieżki do obu dokumentów. Bez obu plików pomiń oba argumenty A7 i użyj odrębnego katalogu diagnostycznego. Oczekiwany status bez dowodu to `BLOCKED_A7_PERIOD_EVIDENCE_MISSING`.

```bash
run="$HOME/KB3/private/serie-a-r05-r11-v1"
"$py" -m scripts.kb3_serie_a_count_preflight preflight --db "$db" --outdir "$run" \
  --a7-cohort "$HOME/KB3/private/PRIVATE_COHORT.json" \
  --a7-receipt "$HOME/KB3/private/COHORT_REPORT.json"
```

Do odbioru przekaż HEAD, status, SHA manifestu wypisany przez polecenie, `candidate_fields`, `blocked_fields` oraz `common_n`, `common_weeks` i `a7_roles_in_common` dla każdej fazy pola. W Cloud preflight ma status `BLOCKED_A7_PERIOD_EVIDENCE_MISSING`. `READY_FOR_REVIEW` oznacza gotowość do odbioru i nadal wymaga zatwierdzenia wskazanego SHA. Po odbiorze tryb `benchmark` sprawdza zatwierdzony SHA manifestu i zgodność ponownie wyliczonych wejść, po czym zapisuje jednokrotny marker `benchmark.started`. Na tym etapie uruchom wyłącznie `preflight`. Dowody A7, manifest i ewentualny późniejszy raport pozostają w prywatnym katalogu.
