# T11 — wspólny kontrakt cech: delta train/forward, 23.12.2026

**T11_TECHNICAL_AUDIT_COMPLETE_REAL_FULL_PARITY_PENDING.** Zamknięto inwentaryzację, dopisano odrębną kontrolę rozbieżności exact-last-N i wykonano testy oraz odczyt próbki rzeczywistych zapisanych prognoz. Nie jest to dowód pełnej równości rzeczywistych TRAIN/FORWARD, ścisłego historycznego PIT, przewagi lub nowej kwalifikacji modelu. Punkt odniesienia main `96cdc5dc9c8778709c9003b7c5bd783c408f6206`, T04 zakończony odczytowo, T10 audyt zakończony / operator blocked. Formalny 15/29, GATE16/GATE17 PENDING. Bez dodatkowych sport API, workflow dispatch, fit, zmian P0/R13, budżetu i dostępu do chronionego ENG TEST.

## 1. Nie dublować: rzeczywisty stan kontraktów

| Rodzina | Istniejący kod/manifest i semantyka | Decyzja T11 |
|---|---|---|
| M1-R 85 / Step17 no-xG | [Zamrożony raport TRAIN720/VALID374](../data/audits/STEP14_M1R_BASE_CATBOOST_720_374_REAL_METRICS_2026-10-29.json), [gate semantyki](../scripts/kb3_catboost_feature_semantics_gate.py), [forward](../src/kb3_step17_forward_challengers.py) | 48h w historycznym treningu vs 3h forward. Kształt 85 kolumn to nie dowód zgodności. Gate nadal false; nie przepinać wag. |
| Oryginalny V3 87 shared as-of | [V2 builder](../src/kb3_p1_shared_asof_features_v2.py), [V3 contract](../contracts/kb3_catboost_asof_v3.json), [V3 verified vector](../src/kb3_catboost_research_v3.py) | Obowiązuje wspólny cutoff i minimalna dojrzałość 3h, osobne źródła z dowodami. 85 wspólnych nazw w tej samej kolejności, V3 dodaje dwa maski missing:days_since_last_kickoff. Nie jest to zamiennik oryginalnego modelu. |
| V3-R 14 / 18 | [Odrębny protokół](KB3_V3R_CHRONO_RESEARCH_2026-11-16.md), [retro builder](../scripts/kb3_p1_retro_catboost_1007_376.py), [forward](../scripts/kb3_v3r_forward_shadow.py), [manifest 14](../assets/research/kb3_v3r_forward/manifest.json) | Historyczny cutoff proxy kickoff−2h, przed nim wynik poprzednika +3h; forward dodatkowo przycina do rzeczywistego czasu capture. Ten sam builder last5, forward dopuszcza NaN opcjonalnych statystyk i wymaga pełnej historii goli, a brak historii to M0 fallback. V3-R nie jest V3 87. Stary raport 4550/1864 i aktualny odrębny przypięty manifest forward 4555/1864 zachować osobno, nie powtarzać fitu. |
| A7 count native / R13 | [A7](../scripts/kb3_p2_native_retro_train.py), [native forward](../src/kb3_p2_native_forward.py) | Dopasowane statyczne rozkłady liga×pole; nie mylić z rolling dynamicznym. T04 7329 EXACT_REUSE; 75 DB_ONLY pozostaje bez A6 dowodu okresu. T10 nie zezwala na operator settlement. |
| Historyczny rolling 5/10/15 | [history quality](../src/kb3_historical_feature_quality.py), [opis](STEP16_17_HISTORY_ROLLING_QUALITY_2026-11-03.md) | Realne last-N ze zbioru indeksowanych fixture, brakujące statystyki nie są zastępowane starszymi, średnia NULL bez N/N. RETRO, nie historyczny PIT. Istniejące eksperymenty #232–237 nie są nowym TEST. |

V3 87 manifest jest już przypięty: SHA256 kanonicznego JSON `0c4347e58af678f44a1ca7ad042633b8825be885f3225dbed669a8896ba33eca`. Weryfikacja `contract()` sprawdza aktualny SHA256 trzech implementacji i manifestu, nie zmieniono żadnej. 87 cech = 14 boolean_0_1, 2 days, 15 elo_points, 24 goals_per_match, 20 matches, 12 points_per_match. Kolejność leksykograficzna z manifestu, bez xG; brak liczbowy null/NaN, flaga 0/1. Elo formuła chronologiczna i sezonowa retencja; średnia opponent_elo z wartości przed danym poprzednim meczem. Days_since_last_kickoff to (cutoff−ostatni kwalifikowany kickoff)/86400, NIE dokładny odpoczynek od końca meczu. Venue to home dla gospodarza celu, away dla gościa. Nie utożsamiać parametrów ani clock z retrospekcją 48h.

## 2. Luka i rozwiązanie bez zmiany modelu

Shared V2 najpierw filtruje niekwalifikujące się wyniki (np. brak dojrzałości lub późny receipt), następnie wybiera last N **eligible** i może otrzymać pełne N, mimo że ostatni rzeczywisty mecz w odrębnym indeksie nie ma wyniku. Nie jest to automatycznie bug w starym kontrakcie: manifest jawnie definiuje eligible. Jest to jednak luka przy wnioskowaniu o strict exact-last-N. Analogicznie latest eligible kickoff może różnić się od rzeczywistego ostatniego kickoff, a Elo zależy także od odległych spotkań innych drużyn. Nie zmieniać legacy 85, V2, V3, V3-R lub wag; nie wymuszać ponownego fitu.

Dodano `src/kb3_t11_feature_parity_audit.py` — nieużywaną przez live workflow funkcję audit_pair, wyłącznie badawczą. Dwa niezależnie przekazane znormalizowane wejścia shared V2 przebudowują TRAIN i FORWARD osobnymi wywołaniami; compare_same_asof sprawdza pełne canonical bytes, vector sprawdza rzeczywistą kolejność i 87 wartości. Referencyjny indeks identyfikatorów przedcutoffowych finished/mature (liga, fixture ID, team IDs, season, kickoff, status; bez etykiet/wartości cech) służy wyłącznie do porównania, nie do generowania żadnych cech. Wymaga odrębnego, znormalizowanego indeksu jednej z 8 lig. Musi obejmować wszystkie potrzebne poprzedniki i pozostawiać również mecze z niedostępnym wynikiem/statystyką; status UNKNOWN lub POSTPONED w przekazanym wycinku wymaga wyjaśnienia, nie cichego usunięcia. Tożsamość z indeksem, zmiana kickoff, duplikaty, tie tej samej drużyny, target i przekroczenie cutoff są odrzucane. Zgodnie z oryginalnym V2 minimalny lead 90 min oraz dojrzałość +3h; to nie zmienia ostrzejszych protokołów #232/R13.

Raport dla 12 okien (2 strony × all/venue × 5/10/15): actual reference_n, eligible_n, missing_from_reference_window, substituted_older_n, exact_complete. Osobno latest kickoff zgodny z referencją, dostępność całego przekazanego prefixu dla Elo. Pusta referencja nie dowodzi kompletności. Funkcja zawsze zwraca reference_index_completeness_independently_verified=false, independent_source_bytes_verified=false, production_approved=false, training_allowed=false. Sam hash referencji nie dowodzi jej kompletności; rzeczywisty dowód pełnego terminarza, korekt kickoff i powiązania źródła z historycznym cutoff potrzebny przed następnym fit. Brak adaptera do prywatnej bazy i brak realnego V3 87 paired strict replay w tym zadaniu. Nie zastępuje niezależnego archived source review. Nie ujednolica różnych modeli na siłę.

## 3. Regresje uruchomione lokalnie

Osobny katalog tymczasowy, pobrane pliki z przypiętego main i sprawdzone Git blob SHA przed wykonaniem. `PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -q`: **36 PASS** (17 istniejących shared-asof, 3 istniejące semantics gate, 16 nowych T11). Bez pobierania danych/provider calls, bez uruchamiania fitu/CatBoost binary lub CI.

| Syntetyczny scenariusz | Rzeczywisty rezultat lokalnego testu |
|---|---|
| 32 rekordy referencyjne, komplet historii obu stron | 87 identycznych cech, 12/12 exact_complete, audit SHA256 `6a3e355871798fac0f0675298faf7ff8773176f19d72e1647050bb973eb38010` |
| Brak ostatniego meczu A15, nadal po 15 eligible | Wektory równe, 6/12 exact_complete; home_all_15: actual=15, eligible=15, missing=1, substituted_older=1, exact=false; Elo pełny prefix=false. |
| Brak najstarszego meczu poza last15 | 12/12 okien, ale Elo prefix=false. |
| Późny receipt, zmiana kickoff, duplikat, same-team simultaneous, odmienna etykieta poprzednika, odmienny cutoff, zakres ENG, xG w V3, pusty indeks, różne venue | Fail-closed lub jawna niekompletność, zgodnie z oczekiwaniem. |

Syntetyczne fixture i deklarowane hashe w testach nie są prawdziwymi receiptami, nie używać ich do dalszego benchmarku jako dane sportowe.

## 4. Rzeczywisty odczyt V3-R — próbka, nie pełna baza

Sprawdzono rzeczywisty manifest forward (blob a8c2fe06b7f22269f8ca6dbf4cb452f6097a38a7; kanoniczny własny SHA zgodny) i najnowszy zapisany w tym main [raport 51201128404](../data/v3r_shadow/reports/2026-12-22/run-51201128404.json) (blob 0c4e5d69a161cc8eb350b75e3de9e709ed6d3555, własny report_sha256 zgodny). Raport 22.12 23:48:33 UTC: 353 already_shadowed, 150 not_sufficiently_future, 0 nowych kandydatów/forecastów, 0 provider calls w tamtym runie. Manifest train=4555, validation_not_fitted=1864, pinned binary SHA `0faa6159d9d94f8e4931506103ede2d77ada0542f618eb2309ff4da95f78c946`; nie pobierano binarnego modelu ani nie uruchamiano predykcji, sprawdzono jego powiązanie z zapisami.

Wybrano deterministycznie pierwszy plik według sortowania ścieżek (JS localeCompare) z każdej z 8 niechronionych lig, bez selekcji wyniku/metryki/coverage. Każdy plik zweryfikowany Git blob SHA, hash forecast_sha256, feature_vector_sha256, manifest/model SHA, kolejność i zbiór nazw 14 cech, numeryczność lub null, lista braków i flaga coverage, zgodność liga/ID ze ścieżką, deklarowany lead >=90 min, target_result_used=false. **8/8 poprawnych**, wszystkie 8 deklarują complete_lastfive_history=true, a niezależny dowód publikacji pending. Każdy ma wszystkie 6 wartości goli/punktów i brak 8 opcjonalnych wartości: total_shots/fouls/corners/yellow_cards po obu stronach.

| Liga | Plik | Blob SHA | Wartości | Braki |
|---|---|---|---:|---:|
| BEL | [zapis](../data/v3r_shadow/forecasts/BEL/m_08IEyQ.json) | `953a35d622ff8b5bc8b52822aaa37fbb82148b3a` | 6 | 8 |
| ESP | [zapis](../data/v3r_shadow/forecasts/ESP/m_00dgg0.json) | `556eba0e04cbab43295e1dc371a5b4dbfebedbb9` | 6 | 8 |
| FRA | [zapis](../data/v3r_shadow/forecasts/FRA/m_0b7SX2.json) | `3227e269edfd7ae3e9d6106e35175f6d408a9725` | 6 | 8 |
| GER | [zapis](../data/v3r_shadow/forecasts/GER/m_0aFyPg.json) | `12b8776252968e0781973703a54d2523977c65c6` | 6 | 8 |
| ITA | [zapis](../data/v3r_shadow/forecasts/ITA/m_01qIw5.json) | `8f6b7377d99e73433d25ab57584472ba2f2581e2` | 6 | 8 |
| NED | [zapis](../data/v3r_shadow/forecasts/NED/m_01li3J.json) | `057265cb4ea6478b16634ac93a8d7564f27d213a` | 6 | 8 |
| POL | [zapis](../data/v3r_shadow/forecasts/POL/m_02P6ue.json) | `df715777db82bff27a7b4800446129235706c516` | 6 | 8 |
| TUR | [zapis](../data/v3r_shadow/forecasts/TUR/m_053xJU.json) | `6a58433aa3f7499b208338cdf4478611e84fa366` | 6 | 8 |

Nie ekstrapolować 8/8 na 353 shadowed; próba nie jest reprezentatywnym losowym estymatorem. Nie weryfikowano oryginalnych bajtów archiwum hosta, wartości surowych, kompletu poprzedników ani czasu pierwszej publikacji. Prawidłowy hash nie dowodzi prawdziwości statystyki. Stanowi to rzeczywistą kontrolę spójności manifestu i wskazanie ryzyka drastycznie obniżonej kompletności, nie pełny train/forward parity 87 ani nowe rozliczenie. Kolejna odrębna przyszła próba powinna zestawić coverage per rynek i liga oraz rozdzielić wyniki 14/14 i niepełne, zanim porówna się modele/kalibrację. Bez ponawiania workflow. Nie usuwać niepełnych obserwacji wstecz ani nie promować.

## 5. Następne kroki i status

**T11 technicznie wykonany, real full parity pozostaje PENDING.** T12 może rozpocząć wyłącznie inwentaryzację kodu i już wykonanych badań bramkowych (Dixon–Coles/dynamic Elo, M0 i bazowe Elo), z wyraźnym warunkiem osobnego protokołu, nowych danych do porównania i braku przecieku przed fit. T13 (hierarchiczne count) i T14 (ML), T15 (nowe rest/lineup/referee) nie otrzymują zgody na trening z niniejszego audytu. Najpierw realne pary w istniejących danych, w tym odrębny dowód kompletności indeksu i źródłowych zegarów; T15 rozróżnia czas od kickoff od rzeczywistego odpoczynku. Nie powtarzać #232–237, A7, V3-R ani jego walkforward. P0/R13 nie były w tym kroku diagnozowane; pozostawione nietknięte. Próg 7 tygodni dla Step17 i formalny 15/29 pozostają bez zmian. 
