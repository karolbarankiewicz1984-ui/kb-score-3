# Premier League R05/R11 — preflight po odbiorze pełnego pakietu

## Rejestr odbioru (20.12.2026 CET)

- #242, run 50548923768: sześć partii zakończonych sukcesem; właściciel lokalnie odszyfrował i połączył pakiet 19.12 o 23:57 CET. 1140 unikatowych obserwacji, 1137 nowych prób, 3 ponownie użyte kompletne odczyty diagnostyczne. Każde z czterech pól 1140/1140 par oraz 1140/1140 meczów kompletnych we wszystkich czterech polach. SHA pliku z pokwitowania właściciela: `764bab815b03289f8ddc738e9bf1066a1493f87e9c83c521102072e3a1a0b8e4`. Nie odczytano prywatnego JSON w Cloud.
- Zamknięto pobranie; nie resetować rezerwacji i nie powtarzać stage/GET. Dane native All, research-only, training_allowed=false. Kartki niepobrane. Chroniony ENG TEST nieodczytany. Brak PIT/90-minutowej certyfikacji, zero produkcyjnych zmian.
- Z #235 i #236 zachowujemy: 2023/24 rozgrzewka, 2024/25 TRAIN, VIII–XII 2025 VALIDATION, od 1.01.2026 do końca 2025/26 **retrospektywny** HOLDOUT we wcześniej badanej kohorcie. To nie jest nowy niezależny TEST. Cutoff kickoff–2h, poprzednik kickoff+3h ściśle przed cutoff; dokładne ostatnie 5/10/15 spotkań także przez granicę sezonu, bez przeskakiwania brakujących obserwacji. Wspólne last15, minimum 100 TRAIN oraz 50 i 8 tygodni UTC dla VALIDATION i HOLDOUT. Te same linie: faule 24,5; rożne 9,5; strzały 24,5; celne 8,5. Następny benchmark wykorzysta już istniejące `compare` z #236, nie nowy model.
- A6/A7 dla innych lig wymagały dowodu z oryginalnego payloadu: All = FirstHalf + SecondHalf dla obu drużyn, z wiązaniem ID, czasu, SHA i odczytu. Nowy pakiet nie zachował wartości połówek, a wcześniejszy dowód A7 z innych lig nie jest przenoszalny. Oficjalna dokumentacja [PitchAPI matches](https://pitchapi.dev/docs/matches) opisuje statystyki połówek i pełnego spotkania, lecz nie dowodzi równości dla tych zapisanych meczów ani definicji bukmacherskiej.
- Alternatywna diagnostyka bez nowych odczytów PitchAPI: publiczny katalog [Football-Data England](https://football-data.co.uk/englandm.php) udostępnia trzy historyczne pliki E0 i [objaśnienie kolumn](https://football-data.co.uk/notes.txt). Tylko lokalne pobranie trzech plików 2324/2425/2526; bez sezonu 2627, kluczy, kont, kursów, publikowania plików. Deklarowane źródła agregatora są różne; wspólnego upstream z PitchAPI nie można wykluczyć. To zewnętrzna kontrola zgodności, nie A7 ani potwierdzenie prawidłowej definicji rozliczenia. Nie zastępujemy żadnego licznika PitchAPI licznikiem z CSV.
- Kod offline sprawdza dwa przypięte SHA, 1140 ID i pary, zakres sezonów, kompletny sezonowy round-robin, czasy i pochodzenie. Crosswalk uczy się wyłącznie z 38 dat i roli gospodarza/gościa, wymagając jednoznacznego bijektywnego dopasowania minimum 37/38 (bez wartości statystyk i wyniku). Każdy mecz ma następnie ścisłą kontrolę pary, daty i czasu lokalnego Europe/London. Rozbieżność wyłącza mecz i każde jego dokładne okno z odpowiedniej próby porównawczej. Źródło publiczne nie uczestniczy w obliczaniu wartości cech. Niezależnie raportujemy górną granicę native, próbę ze zgodnym terminarzem i próbę ze zgodnymi wartościami (ta ostatnia może być obciążona selekcją po wyniku). Nie utożsamiać jej z pełnym PIT, A7, oceną prospektywną ani decyzją modelową.
- Status preflightu `NATIVE_RESEARCH_REVIEW_REQUIRED`, formalne pola dopuszczone zawsze puste. Po rzeczywistym raporcie wybieramy odrębny protokół eksploracyjny native All, jeśli właściciel go odbierze; ścisły porównywalny dowód 90 min pozostaje warunkiem formalnego treningu i rozliczenia. Nie ponawiać 1140 odczytów bez odrębnego uzasadnienia, scope i zgody.

## UserLAnd

Przypięty kod + oryginalna kohorta + przyjęty JSON z #242. Pobierz wyłącznie:
- https://football-data.co.uk/mmz4281/2324/E0.csv
- https://football-data.co.uk/mmz4281/2425/E0.csv
- https://football-data.co.uk/mmz4281/2526/E0.csv

Zapisz w prywatnym katalogu jako `2324.csv`, `2425.csv`, `2526.csv`. Nie pobieraj plików z bieżącego sezonu. Wywołanie `python3 -I scripts/kb3_eng_count_preflight.py --cohort PATH --counts PATH --reference DIRECTORY --output NEW_JSON` działa offline, wymaga wyłącznie Python 3.11+ i stref czasowych systemu, wypisuje tylko agregaty i SHA raportu. Publiczne pliki nie zostały pobrane przez Cloud, ich faktyczną zgodność wykaże lokalny raport. Dziewięć testów syntetycznych PASS (całe 1140, uszkodzony SHA, konflikt wartości/czasu, ochrona sezonu, duplikaty, cutoff, odmowa zmiany training_allowed i brak wiersza). Żadnego nowego fitu, modelu produkcyjnego, nowych API ani zmian chronionego TEST.

## Odbiór rzeczywistego preflightu (20.12.2026 00:09 CET)

Właściciel przekazał `PREFLIGHT_READY_FOR_REVIEW` i SHA `5e4736b73c1a92c68598e5032886be40edb547f759dc2f347706f0743c7ce9f4`. 1140 native, 1136 dokładnie zgodnych terminarzy. Dla obu stron: faule 1109, rożne 1083, wszystkie strzały 1105, celne 1120, wszystkie cztery pola 1026. Nadal brak potwierdzenia A7 tego samego payloadu; wspólny upstream nie wykluczony. Zero nowych odczytów provider, treningu i dostępu TEST. Akceptacja dotyczy agregatów z UserLAnd, nie odczytu prywatnych plików w Cloud.

| Próba last15 (TRAIN / VALIDATION / retrospektywny HOLDOUT) | Faule | Rożne | Strzały | Celne |
|---|---:|---:|---:|---:|
| Native upper bound | 338/156/194 | 338/156/194 | 338/156/194 | 338/156/194 |
| Dokładny publiczny terminarz | 316/156/156 | 316/156/156 | 316/156/156 | 316/156/156 |
| Zgodność również wartości | 184/146/104 | 62/22/103 | 138/77/49 | 224/123/70 |

**Nowy etap — osobny eksploracyjny benchmark native All.** Nie zmienia `training_allowed=false`; formalna kwalifikacja rynku/90 min, PIT, chroniony TEST i produkcja pozostają zablokowane. Właściciel może uruchomić wyłącznie badawczy wariant przez jawne `--accept NATIVE_ALL_RETROSPECTIVE_ONLY`. Podstawowa próba filtruje WYŁĄCZNIE zgodność daty/czasu i tożsamości: wspólne 316/156/156 na każdym polu, bez wyboru w oparciu o wynik lub zgodność statystyk. Dane celu i cech wyłącznie PitchAPI native All. Dodatkowo faule i celne — analiza wrażliwości w podzbiorze ze zgodnością wartości; nie używać tej próby poobserwacyjnej jako niezależnego wyniku ani do promocji. Rożne i strzały ogółem nie spełniają minimum tej próby. Nominacja wariantu odbywa się na VALIDATION, a HOLDOUT nie zmienia parametrów ani nominacji. Ten HOLDOUT nie jest nowym niezależnym TEST.

Kod `src/kb3_rolling_count_comparison.py` jest identyczną kopią wspólnego modułu z #236 (head `8a633b8c83ab842ae8dd9da0888214d545ccd59c`). Runner przypina receipt preflightu, powtarza tylko obliczenie offline z istniejących plików (żadnego ponownego pobrania), weryfikuje identyczność liczebności i tygodni, dopasowuje parametry lokalnie na TRAIN każdej próby. Wynik to nominalne prawdopodobieństwa native-count (nie rzeczywiste kursy/rozliczenia rynku), LL, Brier sum3, ECE, MAE, NLL i sparowane CI 95% resamplujące tygodnie. `benchmark.started` i nieistniejący katalog wyjściowy; wynik przechowywany lokalnie, brak freeze i aktywacji. 14/14 testów (9 preflight i 5 benchmark, w tym rzeczywisty wspólny compare na syntetycznej próbie).

## Finalny odbiór benchmarku ENG (20.12.2026 00:16 CET)

UserLAnd wykonał `RESEARCH_BENCHMARK_COMPLETE_NO_GO_PRODUCTION`. SHA-256 lokalnego `benchmark.json`: `6b19aa7013845a70040ffa71ba199fa7160b8689405222d31a7c84e267d5e187`. Odczyt zagregowanych wyników właściciela ze zrzutu, bez dostępu Cloud do prywatnego JSON.

| Pole | N TRAIN/VALID/HOLD | Nominacja z VALIDATION | LL HOLDOUT | Brier sum3 | Delta LL do empirycznej [CI95] | Delta LL do statycznej [CI95] |
|---|---:|---|---:|---:|---|---|
| Faule | 316/156/156 | Poisson last15 | 0.614120 | 0.424070 | -0.003677 [-0.032118,0.027188] | -0.004641 [-0.031776,0.023777] |
| Rożne | 316/156/156 | Poisson last10 | 0.683961 | 0.490813 | -0.000948 [-0.021973,0.020426] | -0.001016 [-0.021806,0.020848] |
| Strzały ogółem | 316/156/156 | NB last15 | 0.678514 | 0.485533 | -0.015118 [-0.044693,0.015612] | -0.009284 [-0.028761,0.011673] |
| Strzały celne | 316/156/156 | NB last15 | 0.702603 | 0.509329 | -0.014673 [-0.030823,0.006257] | -0.013342 [-0.028601,0.006808] |

Wrażliwość (zgodność wartości, selekcja po obserwacji, nie niezależny dowód):
- Faule 184/146/104, Poisson15, LL 0.518600, Brier 0.338519, delta empiryczna -0.034947 CI [-0.064952,0.008813], delta statyczna -0.026581 CI [-0.054561,0.012584].
- Celne 224/123/70, NB15, LL 0.712695, Brier 0.519288, delta empiryczna +0.008255 CI [-0.021323,0.039491], delta statyczna +0.009673 CI [-0.018353,0.039094].

Wszystkie CI obejmują zero. Sygnał podstawowy największy dla ogólnej liczby strzałów i celnych (NB15), lecz odwrócenie kierunku celnych w próbie wrażliwości osłabia wniosek. Żadna nominacja nie uzyskała potwierdzonej przewagi nad referencją lub statycznym modelem. Poisson15 faule oraz NB15 strzały ogółem mogą pozostać hipotezami badawczymi dla przyszłego protokołu, bez aktywacji; celne i rożne nienominowane do priorytetowej ścieżki. Nie wyciągać wniosku o trafności kuponów, ROI ani rozliczeniu 90 min.

**ENG retrospektywa zamknięta; produkcja NO-GO.** Brak niezależnego A7 dowodu tego payloadu, training_allowed=false, brak PIT i niezależnego prospektywnego TEST. Zero nowych API i zmian produkcji, protected TEST nietknięty. Nie ponawiać pobrania ani nie stroić po HOLDOUT. Kolejny krok: wspólny offline plan R13 dla wcześniej nominowanych lig z zachowaniem blokad #234; ENG wyłącznie warunkowy kandydat badawczy po ustaleniu definicji okresu. To nie jest zgoda na odczyt kolejnych danych ani wdrożenie.
