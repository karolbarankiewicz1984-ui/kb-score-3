# T12 — audyt rynków bramkowych i izolowany challenger Dixon–Coles (23.12.2026)

**T12_INVENTORY_COMPLETE_MATH_PASS_PROTOCOL_PROPOSED_FORWARD_NOT_STARTED.**
Baza audytu: main `13b33bae65255bd208e953312af19dc2a190712e`.
Tylko praca offline; 0 zapytań do sport API, 0 dispatch, 0 treningu, 0 nowych prognoz rzeczywistych, bez dostępu do ENG TEST, bez zmian P0/R13, budżetów, parametrów lub produkcyjnych ścieżek. Formalne 15/29, GATE16/17 pozostają PENDING. Decyzja 7 tygodni dla Step17 nie zmienia odrębnych protokołów. T11 real full parity pozostaje PENDING.

## 1. Audyt duplikacji

- `src/kb3_step13_baseline.py` (blob `4ba79ffff52cbf102096782a1abdc4653d86203c`): M0 Elo + niezależny Poisson, spójne 90-min 1X2, O/U, BTTS, scorelines. Elo już aktualizowany po dopuszczonym wyniku.
- `src/kb3_step15_goal_markets.py` (blob `a59dc2f65ee28fe68e28041062af764c0f997263`): wspólny rozkład, 1X2, O/U 1.5/2.5/3.5, BTTS, exact 0..3, team 1+/2+/3+, top 5. Zachować jako kontrolę.
- `src/kb3_step13_train_elo_sensitivity.py` (blob `ba241fed9fe0e7cd68704eadbb3b9043101db5c3`): wcześniejsze badanie elastyczności Elo względem oczekiwanych goli na TRAIN. Nie powtarzać go pod inną nazwą; aktualizacje ratingów i reset/retencja sezonowa istnieją. Nowe dynamiczne K/decay nie są tym samym, lecz odłożone na rzecz jednego eksperymentu.
- Przeszukanie drzewa przypiętego main i indeksu kodu/planów pod Dixon–Coles, Dixon, bivariate Poisson, dynamic Elo: nie znaleziono wykonanej implementacji ani wyników DC low-score overlay; są w roadmapie. Nie jest to dowód obejmujący każdą historyczną/usuniętą gałąź; indeks wyszukiwania jest tylko pomocniczy.
- `models/research/M0_720_TRAIN_STABLE_CANDIDATE_20261029.json` (blob `a712558d2568f62af97eb17b50f12e62b3375bdf`): 720 TRAIN, 374 VALID; Brier 1X2 (sum3) 0.6202985148675613, LL 1.0351077036805323; base H=1.6447363878515198, A=1.4381853609496382, Elo K=20, scale=400, HFA=65, elasticity=.6. Charakter B_RECONSTRUCTED, bez certyfikacji historycznego native PIT; bez dowodu transferu na osiem lig. Nie rekonstruować na podstawie późniejszych wyników i nie otwierać oryginalnego ENG TEST.
- `data/audits/STEP15_ML_VS_M0_374_FULL_REPORT_20261029.json` (blob `2562716fa38f8f3493340c6e28f05876d493ba2e`): 374 wspólne cele bez pominięć, 22/22 binarnych rynków bez poprawy CatBoost nad M0; 18 unikalnych zdarzeń w primary macro.

| Metryka | M0 | ML | Delta ML−M0, CI95 blokowe |
|---|---:|---:|---|
| Brier binary macro | 0.1874646224 | 0.1931637674 | +0.005699145; [0.000570630, 0.010968373] |
| Log Loss binary macro | 0.5566674235 | 0.5727573162 | +0.016089893; [0.003289491, 0.029465728] |

36 bloków ISO, 1000 replik; `STEP15_INDEPENDENT_SECOND_SCORE_AUDIT_20261029.json` (blob `7c6b167849b6bd50ab80b3553e9ec24c4b0b2a8a`) potwierdza 22 pary, 748 kontroli model/fixture i 132 score checks. Raport źródłowy sam nie zaliczał formalnego gate; późniejszy odbiór GATE15 dokumentuje rejestr. Nie porównywać tych binary macro z Brier 1X2 sum3. Nie używać 374 VALID, T06 307 ani #232 jako nowego niezależnego testu.

## 2. Nowa, ograniczona hipoteza (nie fitted DC)

Dixon & Coles, JRSS C (1997), eq. 4.2, [DOI](https://doi.org/10.1111/1467-9876.00065). Przy oryginalnych, identycznych lambdach M0 `h,a` zmieniamy tylko cztery komórki wspólnego Poissona mnożnikiem:
- 0:0: 1−haρ; 0:1: 1+hρ; 1:0: 1+aρ; 1:1: 1−ρ; reszta 1.
- Dopuszczalny rho: max(−1/h,−1/a) ≤ rho ≤ min(1,1/(ha)). Przy niedozwolonym wejściu reject; żadnego clippingu. Marginalne rozkłady obu drużyn, całkowita masa oraz O/U 2.5 i 3.5 zachowane do dokładności obliczeń. Korzysta z tej samej tolerancji ogona co M0.
- Challenger A1: `rho=-0.05` wybrane a priori jako mała korekta, bez dopasowania, nie jest to oszacowanie efektu z KB3. Rho=0 jest kontrolą/parity, nie dodatkowym challengerem. Rho poza tymi wartościami wyłącznie testy matematyczne, nie grid wyboru parametrów. Bazowe lambdy i ich źródło bez zmian. Nie jest pełnym fitted modelem ataku/obrony Dixon–Coles.
- `src/kb3_t12_dixon_coles_research.py` ma oddzielne jawne flagi badawcze, brak I/O, fitu i integracji. Nie udaje dowodu PIT.
- `tests/test_kb3_t12_dixon_coles_research.py`: 14 testów; plus przypięte 13 Step13 i 12 Step15, łącznie 39/39 PASS lokalnie w izolowanym katalogu po zgodności blob SHA plików referencyjnych. Sprawdzono parity rho=0, 75 prób geometrycznej siatki wejść/rho, cztery komórki, marginesy, analityczne delty, zerowe komórki na granicach, nieujemność, monotoniczność, odrzucanie złej domeny/ogona, spójność rynków, deterministykę i brak zmiany M0. Nie jest to pełne CI repo.

Przykład syntetyczny h=1.6, a=1.2 — nie rzeczywisty mecz:

| Rynek | M0 | A1 |
|---|---:|---:|
| 1 | .466562981 | .460725215 |
| X | .247114669 | .258790201 |
| 2 | .286322351 | .280484585 |
| Over 1.5 | .768921762 | .774759528 |
| Over 2.5 | .530546317 | .530546317 |
| Over 3.5 | .308062567 | .308062567 |
| BTTS yes | .557719333 | .563557099 |

Nie jest to poprawa accuracy; nie ma targetów. Nie wykonano rzeczywistej próby lambda/settlement ani benchmarku T12.

## 3. Predeklaracja do akceptacji PRZED rozpoczęciem zbierania

Proponowana niezależna kohorta T12_DC_FIXED_RHO_FORWARD_V1, osiem dotychczasowych scope BEL/ESP/FRA/GER/ITA/NED/POL/TUR; bez ENG. Nie jest jeszcze aktywna.
1. Osobny protokół, przypięty kod oraz identyfikator oryginalnej wersji M0_720_EIGHT, jawne uprawnienia, dowód real train-forward/PIT i dostępność zamrożonych lambd oraz okresu 90 minut. Weryfikacja uprawnień, niezależnego host clock dla obu prognoz i spójnych wejść. Zapis przed cutoff kickoff−90 min, append-only, unikalny scope/match id/horizon, identyczna para. Zero retrodatującego freeze. Brak lambd, dowodu czasu lub dopuszczonego wspólnego wyniku = jawny brak, nie imputować. Rozliczenie nie wcześniej niż kickoff+3h z weryfikowanym rzeczywistym 90-min wynikiem; process odrębny od P0/R13.
2. Początek: pierwsza pełna ISO week UTC po odrębnej akceptacji i rzeczywistym starcie. Z góry proponowane 7 pełnych ISO weeks (nowy, odrębny projekt protokołu, nie automatyczna zmiana Step17/R13) i minimum 100 wspólnych unikalnych meczów. Jeżeli po 7 tygodniach brak 100, przedłużanie wyłącznie na podstawie liczebności do końca pierwszego kolejnego pełnego tygodnia z n≥100, maksymalnie 14 pełnych tygodni; bez wyboru na podstawie jakości. Stop i 7 dni na opóźnione rozliczenia, jeśli nadal brak minimum/7 bloków z parami: INSUFFICIENT_EVIDENCE. Nie liczyć jednego meczu kilka razy. Podać denominatory wszystkich kwalifikowanych, frozen, missing i rozliczonych per scope oraz ISO week; brak danych/wybiórcza kompletność ma blokować wniosek o uogólnieniu.
3. Primary: multiclass 1X2 log loss i Brier sum3, identyczne cele, delta A1−M0 per match; log loss naturalny, obserwowane prawdopodobieństwo 0 raportować jako błąd/infinite (nie ukrywać). Paired block bootstrap po tygodniach ISO (wspólne resamplowanie całych bloków i obu metryk, 10 000 replik, seed 20261223, percentylowe CI95; statystyka ważona po meczach, nie po ligach/blokach). Brier w zakresie 0..2. Raport także per liga i kalibracja remisów, scoreline NLL tylko gdy rzeczywisty wynik w obsługiwanej siatce, O1.5 i BTTS jako secondary paired Brier/LL z CI. Niezmienność marginali i O2.5/3.5 techniczna kontrola. Brak kursów/ROI.
4. Kandydat do dalszej niezależnej weryfikacji tylko jeśli oba primary CI95 upper <0, brak wyraźnej degradacji secondary (dolny koniec CI95 delta >0 dla LL lub Brier O1.5/BTTS blokuje), kompletność/parity i niezależne potwierdzenie. Wynik neutralny/niepewny = brak przewagi, nie promocja i nie dostrajanie rho po obejrzeniu wyników. Osiem lig nie oznacza potwierdzonego zysku per liga. Nie używać T06, historycznych VALID, starych freeze z już znanym wynikiem ani ENG TEST. Nie zmieniać polityki formalnej Gate16/17, żadnej automatycznej promocji.
5. Przed aktywacją potrzebny realny dowód wejść/freeze, osobny rejestr i scorer po zatwierdzeniu protokołu; kod powyżej nie tworzy freeze ani nie rozlicza. Nie uruchamiać dispatch/nowych API i nie włączać T12 do istniejących pętli. Jeśli brak dowodu, WAITING; kontynuować tylko niezależne audyty gotowości (T13 hierarchiczny count: inwentaryzacja istniejących A7 i shrinkage, bez fitu i bez uruchamiania drugiego challengera).

Formalne 15/29 bez zmian. Odbiór techniczny T12 nie jest zaliczeniem etapu skuteczności.
