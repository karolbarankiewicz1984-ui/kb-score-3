# Ligue 1 R05/R11 — audyt PitchAPI i preflight modeli count

Punktem odniesienia jest `main` w commicie `20d79328d6c6e6566219fe358edeeb831051d83a`. Retrospektywa Bundesligi jest zamknięta z decyzją NO-GO dla wdrożenia. W Bundeslidze faule NB15 i strzały Poisson15 dały sygnał względem empirycznej referencji, ale wyniki wobec statycznych modeli i krótszych okien nie potwierdziły ogólnej przewagi. Rożne nie wykazały przewagi w żadnej z dwóch lig. W Ligue 1 sprawdzamy wszystkie uprzednio ustalone warianty i używamy osobnego TRAIN. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) · [La Liga #233](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/233) · [Bundesliga #235](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/235)

## Wcześniejsze badania

- P2/A6 sprawdzał kompletność i zgodność okresów `All = FirstHalf + SecondHalf`. A7 już dopasował statyczne Poisson i NB dla czterech natywnych pól we Francji w podziale wieloligowej kohorty 7329 meczów. Używamy istniejącego dowodu okresu z A7. Statyczne modele w tym protokole są kontrolą dla okien i po odbiorze zostaną dopasowane na dokładnie tej samej próbie TRAIN co rolling. A8/A9 dotyczyły kontroli przyszłych prognoz i rozliczenia. [P2 #191](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/191) · [A6 #204](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/204) · [A7 #205](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205)
- Core5, V3-R i Step17 włączały FRA do badań CatBoost 1X2 nad formą, kartkami i xG. Odczytaliśmy selektory z zachowanych snapshotów bez ponawiania fitu. Core5 odtworzył 683/256 meczów w kohorcie podstawowej, 196/74 z kompletem xG i 904 w poszerzonym TRAIN z oryginalnego SQLite o SHA `0eae525f…`. V3-R odtworzył oryginalne 4550/1864 ze snapshotu `dd28610`. Najnowszy zachowany Step17 odtworzył zgodny SHA selektora i 154/57 meczów FRA w TRAIN/VALIDATION. [Core5 #161](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/161) · [V3-R #179](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/179) · [Step17 #50179542101](../data/audits/step17_xg5_ablation/STEP17_XG5_ABLATION_50179542101_1.json)
- R11e/f badał Soccer Data w Polsce, #232 badał 1X2 w Hiszpanii, a #233 i #235 badały okna count w Hiszpanii i Niemczech. W przejrzanym rejestrze, kodzie i PR-ach nie znaleziono równoważnego sparowanego porównania count last5/10/15 dla Ligue 1. [Rejestr KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) · [#229](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/229) · [#230](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/230) · [#232](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/232)

Przecięcia po ID ze spotkaniami mającymi surowe okno last15 po wyłączeniach. To górne granice przed dopasowaniem A7 do celu i poprzedników.

| Wcześniejsza rola | Rozgrzewka | TRAIN | VALIDATION | HOLDOUT |
|---|---:|---:|---:|---:|
| Core5 TRAIN, suma unikatowych ID z porównanych wariantów | 1 | 1 | 0 | 92 |
| Core5 VALIDATION, suma unikatowych ID | 0 | 0 | 0 | 37 |
| V3-R oryginalny TRAIN | 171 | 247 | 64 | 0 |
| V3-R oryginalna VALIDATION | 0 | 0 | 49 | 161 |
| Step17 #50179542101 TRAIN | 36 | 57 | 1 | 0 |
| Step17 #50179542101 VALIDATION | 0 | 0 | 15 | 41 |

Wszystkie 161 potencjalnych meczów HOLDOUT wystąpiło już w walidacji V3-R. Dopuszczone przez A7 podzbiory też będą w całości retrospektywne.

## Kompletność sezonów, statystyk i okien

Snapshot zawiera 18 klubów oraz wszystkie 306 unikatowych skierowanych par gospodarz–gość w każdym z trzech sezonów, łącznie 918 obserwacji. Powiązaliśmy drużyny między snapshotem PitchAPI i archiwalnym terminarzem openfootball po zgodnej dacie i wyniku jednoznacznych meczów. Następnie uzgodniliśmy wszystkie 306 par w każdym sezonie. Tabela dotyczy rundy zasadniczej, bez baraży. [Manifest SQLite](../data/research/historical_multistat/observations.sqlite.gz.manifest.json) · [2023/24](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2023-24/fr.1.json) · [2024/25](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2024-25/fr.1.json) · [2025/26](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2025-26/fr.1.json)

Dwa wpisy z licznikami dotyczą meczów bez rozegranych pełnych 90 minut. Montpellier–Saint-Étienne z 16.03.2025 ma wynik przyznany administracyjnie w archiwalnym terminarzu. Nantes–Toulouse z 17.05.2026 ma status `AWD` w audycie Step10 i `canceled` w terminarzu openfootball. Oba mecze odpadają jako cele i unieważniają okno, jeśli znajdują się wśród jego dokładnych poprzedników. Zachowujemy ich miejsce w historii. [Kwarantanna Step10](STEP_10_ACCEPTANCE.md#2-liga--sezon--skąd-wzięły-się-nadmiarowe-mecze) · [Zapis audytu faz](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/40280931156/job/121433828480)

| Faza UTC | Indeks / obserwacje | Pary na każde z 4 pól przed → po wyłączeniach | Okna 5/10/15 przed wyłączeniami | Okna 5/10/15 po wyłączeniach |
|---|---:|---:|---:|---:|
| Rozgrzewka 2023/24 | 306 / 306 | 306 → 306 | 261 / 214 / 171 | 261 / 214 / 171 |
| TRAIN 2024/25 | 306 / 306 | 306 → 305 | 291 / 278 / 264 | 280 / 261 / 247 |
| VALIDATION VIII–XII 2025 | 144 / 144 | 144 → 144 | 139 / 134 / 129 | 139 / 134 / 129 |
| HOLDOUT I–V 2026 | 162 / 162 | 162 → 161 | 162 / 162 / 162 | 161 / 161 / 161 |

Każda z 918 obserwacji ma poprawne pary `fouls`, `corners`, `total_shots` i `ShotsOnTarget`. Sprawdziliśmy zgodność ID, zespołów, kickoffu i czasu obserwacji, format skrótu payloadu, typy liczników, sprzeczne duplikaty oraz relację celne ≤ wszystkie. Braki i zera mają odrębne statusy. Liczebności okien potwierdziło niezależne zapytanie SQL. Po wyłączeniach górna granica wspólnej próby to **247 TRAIN, 129 VALIDATION, 161 HOLDOUT na pole**, jeszcze przed dopasowaniem dowodu okresu A7. Bez niego liczba dopuszczonych spotkań w preflighcie wynosi zero.

- Żółte kartki mają 711 par przed wyłączeniami i 710 po. Okna 5/10/15 po wyłączeniach to kolejno 12/0/0, 25/3/0, 11/1/0 i 5/0/0. Zachowane rechecki mają 148 zgodności z eventami, 13 konfliktów i jeden inny status. Czerwone mają 918 par przed wyłączeniami i takie samo pokrycie okien jak cztery pola. Oba typy kartek pozostają poza benchmarkiem z powodu nierozstrzygniętego zakresu okresu i definicji.
- xG służy wyłącznie do audytu. Snapshot zawiera 803 poprawne pary ze statusem `VERIFIED`, 114 rozbieżności Team Stats–shotmap i jeden niepełny zapis. Brak zachowanego zegara pierwszej publikacji.

## Protokół po odbiorze preflightu

TRAIN obejmuje wyłącznie Ligue 1 2024/25. Sezon 2023/24 daje rozgrzewkę. VALIDATION kończy się przed 1.01.2026 o 00:00 UTC, kiedy zaczyna się retrospektywny HOLDOUT. Cutoff to kickoff −2 h, a kickoff poprzednika +3 h musi przypadać ściśle przed cutoffem. Dla każdej strony bierzemy dokładnie ostatnie N meczów ligowych z indeksu, także z poprzedniego sezonu. Brak licznika, zgodnego dowodu okresu lub dopuszczonego poprzednika unieważnia okno. Późniejsze prognozy mogą korzystać z wcześniej dojrzałych meczów VALIDATION i HOLDOUT zgodnie z tą regułą. To rekonstrukcja chronologiczna z późniejszych odczytów, bez certyfikacji historycznego PIT.

Dowód A7 musi zgadzać się dla celu i każdego poprzednika po ID, kickoffie, obu drużynach, czasie obserwacji, SHA payloadu i obu wartościach pola. Na wspólnym przecięciu last5/10/15 wszystkie warianty danego pola oceniają identyczne mecze. Minimum to 100 TRAIN oraz po 50 meczów i 8 tygodni UTC w VALIDATION i HOLDOUT. Raport pokazuje liczebności, granice czasowe i wcześniejsze role A7 w indeksie oraz w faktycznie dopuszczonej próbie.

Progi sum obu drużyn są ustalone z góry zgodnie z #233 i #235. Faule i strzały ogółem mają linię 24,5, rożne 9,5, a strzały celne 8,5. Dla każdego pola skrypt wyznaczy z dopuszczonego TRAIN FRA średnią sumy, średnie dom/wyjazd, dyspersję NB i empiryczną częstość OVER `(k + 1)/(N + 2)`. NB przechodzi w granicę Poissona przy braku nadmiernej dyspersji. W każdej rodzinie porównujemy wariant statyczny oraz last5, last5+10 i last5+10+15. W oknie stopa z własnej średniej „za” i średniej „przeciw” rywala jest ściągana pięcioma pseudomeczami do właściwej średniej ligowej TRAIN, z korektą proporcją dom/wyjazd. Warianty zagnieżdżone uśredniają stopy uwzględnionych okien. Rodzina NB zachowuje jedną dyspersję TRAIN na pole.

Raport zwraca Log Loss, Brier sum3, ECE OVER w pięciu przedziałach oraz MAE i NLL dla rozkładów count. Nominuje najlepszy spośród sześciu wariantów rolling według Log Loss na VALIDATION, z rozstrzyganiem dokładnych remisów nazwą wariantu. HOLDOUT służy do odczytu metryk i eksploracyjnych 95% przedziałów dla sparowanych różnic Log Loss i Brier względem empirycznej referencji, statycznego wariantu tej samej rodziny i poprzedniego okna, gdy istnieje. Raport obejmuje też kontrast NB–Poisson przy tym samym oknie. Bootstrap losuje całe tygodnie UTC, 600 powtórzeń. Nie przewidziano kalibracji, kursów, ROI ani rozliczeń.

## UserLAnd — lokalny preflight do odbioru

Użyj oddzielnego checkoutu i istniejącego badawczego Pythona 3.11+ z `cryptography`. Poniższe polecenia pobierają wersjonowany kod i snapshot z GitHuba, a kolejne kroki działają offline. Porównaj HEAD z rewizją draftu przeznaczoną do odbioru.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch research/ligue1-r05-r11-counts \
  https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$HOME/kb3-ligue1-counts"
cd "$HOME/kb3-ligue1-counts"
git sparse-checkout set scripts src tests data/research/historical_multistat
git rev-parse HEAD
py="$HOME/KB3/private/laliga-venv-128/bin/python"
"$py" -m unittest discover -s tests -p 'test_kb3_ligue1_count_preflight.py'
```

Wskaż istniejące SQLite z #233 lub #235, jeżeli ma surowy SHA-256 `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`. Jeżeli pliku brakuje, pobierz z lokalnego gzip do nowego prywatnego pliku. Rozpakowany snapshot zajmuje ok. 203 MB. Preflight sprawdzi SHA SQLite i bazy rechecków automatycznie.

```bash
umask 077
db="$HOME/KB3/private/laliga-counts-source-v1.sqlite"
if [ ! -f "$db" ]; then
  db="$(mktemp "$HOME/KB3/private/ligue1-counts-source.XXXXXX")"
  gzip -dc data/research/historical_multistat/observations.sqlite.gz > "$db"
fi
sha256sum "$db"
```

Wskaż tę samą istniejącą parę A7 co przy #235. Użyj rzeczywistych lokalizacji plików `PRIVATE_COHORT.json` i `COHORT_REPORT.json`. Jeśli nie masz obu, pomiń oba argumenty A7, użyj innego katalogu wyjściowego i odczytaj diagnostykę z oczekiwanym statusem blokady.

```bash
run="$HOME/KB3/private/ligue1-r05-r11-v1"
"$py" -m scripts.kb3_ligue1_count_preflight preflight --db "$db" --outdir "$run" \
  --a7-cohort "$HOME/KB3/private/PRIVATE_COHORT.json" \
  --a7-receipt "$HOME/KB3/private/COHORT_REPORT.json"
```

Do odbioru podaj HEAD, status, SHA manifestu wypisany przez polecenie, `candidate_fields`, `blocked_fields` oraz `common_n`, `common_weeks` i `a7_roles_in_common` dla każdej fazy pola. W Cloud wynik to `BLOCKED_A7_PERIOD_EVIDENCE_MISSING`, ponieważ prywatnej pary A7 tam nie było. `READY_FOR_REVIEW` wskazuje pola spełniające minima i wymaga odbioru przed faktycznym dopasowaniem. Późniejszy tryb benchmarku ponownie weryfikuje manifest i skróty wejść oraz zakłada jednokrotny marker `benchmark.started`. Do odbioru uruchom wyłącznie `preflight`. Raporty i pliki A7 pozostają lokalne.
