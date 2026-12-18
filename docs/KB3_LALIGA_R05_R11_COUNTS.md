# La Liga R05/R11 — badanie natywnych statystyk PitchAPI

Punkt odniesienia to `main` w commicie `399b39e6a4cd8848245ea6d8d3286f9bc3821dbc` i [rejestr KB3 z 16.12.2026](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md). Na tych danych wykonano audyt pokrycia. Preflight z prywatną kohortą A7 i odbiór na OPPO/UserLAnd oczekują.

## Wcześniejsze badania

- [A7 / PR #205](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205) objął cztery natywne pola PitchAPI w ośmiu ligach, w tym ESP. Rzeczywisty raport A7 odebrano 05.12.2026. A7 porównywał statyczne rozkłady Poissona i NB w innym podziale chronologicznym. [A8/A9 / PR #207](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/207) wykorzystuje tę rodzinę modeli w ścieżce forward. Powtórzenie tamtych przebiegów nie jest częścią tego badania. Statyczne modele stanowią kontrolę dla okien i zostaną dopasowane na dokładnie tej samej próbie TRAIN co pozostałe warianty.
- [P2 / PR #191](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/191) sprawdzał obecność pól, a [PR #204](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/204) wiązał wartości czterech pól z dowodami okresu `All = FirstHalf + SecondHalf`. Audyt poniżej dotyczy chronologicznego pokrycia La Liga i rzeczywistych zindeksowanych poprzedników.
- [R11e / PR #229](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/229) i [R11f / PR #230](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/230) dotyczyły Ekstraklasy i Soccer Data. Nowy protokół wykorzystuje wcześniejsze progi, bez parametrów dopasowanych na POL.
- [PR #232](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/232) zakończył badanie 1X2. Elo pozostaje referencją 1X2. Rejestr odnotowuje, że wszystkie 157 meczów wspólnej oceny 1X2 wykorzystano wcześniej w walidacji V3-R, część także w Core5 i Step17. Nowe badanie korzysta z tych samych sezonów i jawnie oznacza HOLDOUT jako retrospektywny. Dokładne przecięcie z prywatną próbą #232 nie jest weryfikowane ponownie. Preflight z istniejącą kohortą A7 raportuje przecięcia po ID z rolami A7 per faza i na wspólnej próbie każdego pola.
- W sprawdzonym kodzie, rejestrze i PR nie znaleziono wcześniejszego sparowanego porównania count **PitchAPI ESP**, z empiryczną referencją TRAIN oraz last5/10/15. Badanie nadal wymaga przyszłej odrębnej próby prospektywnej R13.

## Audyt zamkniętych sezonów ESP

Wejście to [wersjonowany snapshot SQLite](../data/research/historical_multistat/observations.sqlite.gz.manifest.json), surowy SHA-256 `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`. Każde okno w tabeli wymaga kompletu obu stron w meczu i we wszystkich wybranych poprzednikach. Liczby opisują dostępność w indeksie przed sprawdzeniem dowodu okresu z A7. Wiersze 26/27 i innych lig są poza zakresem zapytań wybierających dane.

| Faza UTC | Indeks / obserwacje | Pary na każde z 4 pól | Okna 5 / 10 / 15 na każde z 4 pól | Pary żółtych | Okna żółtych 5 / 10 / 15 |
|---|---:|---:|---:|---:|---:|
| Rozgrzewka 2023/24 | 379 / 378 | 378 | 327 / 277 / 227 | 311 | 54 / 7 / 1 |
| TRAIN 2024/25 | 380 / 380 | 380 | 367 / 352 / 337 | 299 | 23 / 4 / 1 |
| VALIDATION VIII–XII 2025 | 171 / 171 | 171 | 158 / 144 / 129 | 134 | 7 / 0 / 0 |
| HOLDOUT I–V 2026 | 209 / 209 | 209 | 209 / 209 / 209 | 177 | 32 / 7 / 1 |

Cztery pola to `fouls`, `corners`, `total_shots` i `ShotsOnTarget`. Łącznie 1139 z 1140 oczekiwanych meczów w indeksie, a dane obu stron tych czterech pól są obecne we wszystkich 1138 obserwacjach. Jedna para gospodarz–gość w 2023/24 nie występuje w indeksie, a jeszcze w jednym zindeksowanym meczu rozgrzewki nie ma statystyk. W części kwalifikującej preflight odrzuca okno, jeśli brakuje w nim danych albo zawiera historię którejś z drużyn brakującego meczu z tamtego sezonu. Zgodne duplikaty klucza liczą się raz, konflikt i strzały celne większe od wszystkich blokują odpowiednie pole. Jawne zero jest liczbą, a puste i nieważne wartości pozostają brakiem.

Żółte kartki mają 921 kompletnych par. W istniejącym rejestrze rechecków dla tych trzech sezonów jest 168 potwierdzeń zdarzeń i 12 konfliktów z Team Stats (w fazach 4 / 3 / 1 / 4). To odrębne obserwacje diagnostyczne. Preflight ich nie wstawia w miejsce źródłowych wartości. Wymagany jest dowód okresu oraz jednolitego sposobu liczenia drugiej żółtej, wykluczeń i kartek poza boiskiem. `yellow_cards` jest w tym protokole zablokowane.

Dla czterech pozostałych pól skrypt łączy obserwację z istniejącą prywatną kohortą A7 po ID meczu, kickoffie, obu ID drużyn, czasie obserwacji, SHA payloadu i obu wartościach pola. Tylko pary ze zgodnym dowodem okresu wchodzą do modelu jako natywne count PitchAPI. Sprawdzenie dotyczy meczu ocenianego i każdego poprzednika. Zgodność z regulaminem operatora i pierwotny czas publikacji pozostają niepotwierdzone. W Cloud nie było lokalnych plików `PRIVATE_COHORT.json` i `COHORT_REPORT.json`; wykonany preflight zwrócił `BLOCKED_A7_PERIOD_EVIDENCE_MISSING` i zero zakwalifikowanych pól. Ostatecznej liczebności po dopasowaniu dowodów nie ustalono.

## Zamrożony protokół

TRAIN to cały sezon 2024/25. Granica VALIDATION/HOLDOUT to 01.01.2026 00:00 UTC. Wyznaczamy cutoff na kickoff −2 h, a poprzednik może wejść do historii po kickoff +3 h, ściśle przed cutoff. Dane historyczne zostały zrekonstruowane po meczach. To ograniczenie kolejności zdarzeń nie odtwarza zegara publikacji. Indeks chronologiczny obejmuje także mecze bez wartości i pozwala użyć wcześniejszych, już dojrzałych meczów z VALIDATION lub HOLDOUT jako historii w następnych prognozach. Wynik meczu ocenianego trafia wyłącznie do funkcji straty. Mecze o tym samym czasie rozpoczęcia pozostają w tej samej fazie.

Hipoteza dla każdego pola jest taka sama. Informacja z okien powinna obniżać Log Loss i Brier względem rodziny statycznej na tej samej próbie. Okna 10/15 wnoszą informację, jeśli poprawią te metryki względem krótszego wariantu. W obu porównaniach raport pokazuje sparowaną niepewność. Empiryczna referencja to `(liczba OVER w TRAIN + 1)/(N TRAIN + 2)`. Oceniane są łączne natywne count obu drużyn powyżej ustalonych wcześniej progów: faule 24,5; rożne 9,5; żółte 4,5 (zablokowane); strzały 24,5; celne 8,5. Progi są referencjami analitycznymi bez kursów.

Poisson i NB korzystają ze wspólnego estymatora A7 i dopasowują średnią oraz dyspersję wyłącznie na TRAIN. W NB przy braku nadmiernej dyspersji jest granica Poissona. Osobno dla obu rodzin porównujemy wariant statyczny, last5, last5+10 i last5+10+15. W każdym oknie stopa drużyny opiera się na średniej jej count „za” i count rywala „przeciw”. Stopy są ściągane do średniej ligowej z TRAIN za pomocą pięciu pseudomeczów, korygowane o proporcje dom/wyjazd z TRAIN i sumowane. W dłuższych wariantach średnia obejmuje wszystkie zagnieżdżone okna. Dyspersja NB jest wspólna dla wariantów danego pola. Warianty i referencja korzystają z identycznych meczów w każdej fazie, na przecięciu kompletnych okien. Pola mogą mieć różne przecięcia. Progi gotowości to co najmniej 100 TRAIN oraz po 50 meczów i 8 tygodni UTC w VALIDATION i HOLDOUT.

Raport opisuje LL, Brier sum3, ECE OVER i pięcioprzedziałową tabelę wiarygodności. Dla rozkładów count dodaje NLL i MAE. Różnice LL/Brier liczymy parami na tych samych meczach, z 600 resamplami całych tygodni UTC. Ujemna różnica oznacza mniejszą stratę. Przedziały są eksploracyjne, bez korekty za wielokrotne porównania. V1 nie dopasowuje kalibratora, nie dobiera wariantu na późniejszych fazach i nie uruchamia automatycznej promocji. Nie ma prognoz produkcyjnych, rozliczeń ani ROI.

## UserLAnd — preflight do odbioru

Wymagany Python 3.11+. Sam audyt cache korzysta ze standardowej biblioteki. Do weryfikacji istniejących plików A7 można użyć potwierdzonego już badawczego interpretera `~/KB3/private/laliga-venv-128/bin/python` z `cryptography`. CatBoost nie jest importowany.

Pobierz odrębną gałąź do nowego checkoutu. Jeżeli jest już pobrana, użyj tego checkoutu i potwierdź jego SHA.

```bash
git clone --depth 1 --filter=blob:none --sparse --branch research/laliga-r05-r11-counts \
  https://github.com/karolbarankiewicz1984-ui/kb-score-3.git "$HOME/kb3-laliga-counts"
cd "$HOME/kb3-laliga-counts"
git sparse-checkout set scripts src tests data/research/historical_multistat
git rev-parse HEAD
python3 -m scripts.kb3_laliga_count_preflight preflight --help
```

Użyj istniejącego, prywatnego SQLite, jeśli ma SHA podany w audycie. W przeciwnym razie rozpakuj wersjonowane źródło do nowego pliku w katalogu prywatnym. Potrzeba ok. 203 MB wolnego miejsca.

```bash
umask 077
mkdir -p "$HOME/KB3/private"
db="$(mktemp "$HOME/KB3/private/laliga-counts-source.XXXXXX")"
gzip -dc data/research/historical_multistat/observations.sqlite.gz > "$db"
sha256sum "$db"
```

Ustaw ścieżki do zachowanych plików A7. Powinny pozostać lokalne. Jeżeli są niedostępne, pomiń oba argumenty A7 i użyj `python3`, żeby wykonać sam audyt pokrycia. Wynik tego wariantu ma status blokady. Trzymaj oddzielny katalog dla audytu i dla preflightu z dowodami, aby oba raporty zachować.

```bash
run="$HOME/KB3/private/laliga-r05-r11-v1"
"$HOME/KB3/private/laliga-venv-128/bin/python" \
  -m scripts.kb3_laliga_count_preflight preflight --db "$db" --outdir "$run" \
  --a7-cohort "$HOME/KB3/private/PRIVATE_COHORT.json" \
  --a7-receipt "$HOME/KB3/private/COHORT_REPORT.json"
```

Do odbioru wystarczy SHA `preflight.json` wypisany przez polecenie, status, `candidate_fields`, `blocked_fields` oraz liczebności i tygodnie wspólne per pole. `READY_FOR_REVIEW` oznacza gotowość do **odbioru** pól wymienionych w manifeście. Na tym etapie nie uruchamiaj `benchmark`. Po odbiorze oddzielny tryb wymaga dokładnego SHA zatwierdzonego manifestu i tych samych wejść. Ponownie weryfikuje manifest, a `benchmark.started` pozwala na jedną próbę w tym katalogu. Zachowaj marker po zakończeniu lub błędzie. Nie otwieraj tej samej próby w nowym katalogu w celu ponownej oceny.
