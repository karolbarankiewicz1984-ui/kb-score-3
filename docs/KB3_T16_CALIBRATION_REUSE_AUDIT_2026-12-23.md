# T16 — kalibracja i ensemble: ponowny odczyt dowodów, 23.12.2026

**T16_CALIBRATION_REGISTRY_REPLAY_PASS / NON_GOAL_REUSE / ENSEMBLE_DEFERRED / NO_PROMOTION.** T16 zakończony jako przegląd i realna reprodukcja odczytowa; trening nowego kalibratora, nowy ensemble i kwalifikacja produkcyjna NIE wykonane. Formalne 15/29, GATE16/17 PENDING. Nie zmieniono progów ani działających pętli. Nie wykonano dodatkowych sport API, pobrania kursów, workflow dispatch, fitu, odczytu ENG TEST ani metryk bieżącego R13.

## 1. Przypięte źródła i metoda
- Main przed audytem: `7aa7769f5a36941712a60ba3565e684322692a5e`. Odczyt osobnej gałęzi `kb3-operational-state` na commit `62a059409d7c474fe006ca2b040b3fca0ab37ffa` (22.12 12:41:38 UTC / 13:41 CET), `ledger/registry.json` blob `4de11b7311435ad3067180de04ff230e5cf37e7e`. Aktywny M0_ELO_POISSON_RESEARCH_720TRAIN_V1, audit 0. Żaden nowy operator switch.
- Istniejący T06 run 51227123509, artifact 17618653086; pobrano tylko zachowany ZIP, bez ponawiania workflow. ZIP SHA256 `f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01`, SQLite `forward_m0_720_eight/kb3_forward_eight.sqlite` SHA256 `7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da` identyczny przed/po. PRAGMA integrity_check=ok i foreign_key_check empty; immutable=1, mode=ro, query_only=ON. Nie importowano danych do repo.
- Ponowne użycie istniejącego kodu `src/kb3_step14_m1_math_calibration.py` blob `1f0bc3416f68fead9f3d9813b9e8abfca926501e` i schematu `src/kb3_operational_registry.py`. Bez funkcji fit/switch/freeze/write. Canonical JSON: sort_keys, compact separators, UTF-8, no NaN.
- Porównano kanoniczny SHA każdego manifestu z jego ID, SHA mapy members z dataset_sha256, każdy member z dokładnym proof_id i settlement_sha256 SQLite. Dla freeze obliczono istniejącą temperature_probabilities i sha({version,market,horizon,parent,generated,probabilities}); sprawdzono zapisany zegar hosta, freeze przed kickoff−90min, poza własnym TRAIN. Dla rozliczeń sha(sorted(fids)) vs matched_sha256, parent proof, settlement, forecast_pin oraz sha([forecast_pin,settlement,outcome]), maturity. Wartości rzeczywiste odczytane z SQLite, identyczne pary raw/cal, pełne score_predictions (także reliability bins) porównane z review do 1e-12. Wykonanie zakończone exit 0. Kontrola odtwarza spójność zapisanych attestation/pinów i ich zegarów; nie stanowi ponownego zewnętrznego uwierzytelnienia każdego historycznego host artifact.

## 2. Trzy już wytrenowane wersje #201 (wszystkie OBSERVED RESEARCH_TRAIN_ONLY, EARLY_90MIN_OR_MORE, 1X2_90MIN)
| UTC fit | TRAIN | T | LL TRAIN raw -> cal | Freeze z dowodem | Settlement | Status na pinned state |
|---|---:|---:|---|---:|---:|---|
| 30.11 19:54 | 47 | .7 | .96927136 -> .94060479 | 157 | 146 | EVALUATED / KEEP_ACTIVE |
| 16.12 01:10 | 207 | .7 | 1.01234604 -> 1.00590180 | 9 | 0 | SHADOW / KEEP_ACTIVE |
| 22.12 12:41 | 276 | .7 | 1.01468031 -> 1.00938044 | 0 | 0 | STAGED / KEEP_ACTIVE |

Manifest IDs (SHA256) i git blob:
- 5679952ddf2233ed0e6522e2d49967a68da85693abb8a7f4df3060bf3eea5ec1 / 9899112f8b6d161f20f8d4d81b3a10096efbc093
- 1b12c7d6201ebcdb32cde3cc0c46ef1a0ba0cf53dc1d3fced3a4a40ac4440be2 / 7ae1f953e1bf1e3cbd4a0b91237a703831b485e9
- 9fe028f2740187b9894961a6da04490cccaf76146c1060bd3402c10b4b2af1f6 / 31d53d84b7d38bb7ffaf010824ce62bd09c2b6f6

**Realny wynik odczytu:** 3/3 manifest i cohort hashes; 47/47, 207/207, 276/276 member pins; 157/157 i 9/9 commitment + zapisany pre-cutoff clock + out-of-own-train. 146/146 settlement+parent+outcome pins. Zbiory TRAIN dokładnie zagnieżdżone (47 ⊂ 207 ⊂ 276), wszystkie wspólne piny jednakowe; 276 unikalnych, nie 530. 14 z 146 starych rozliczeń review jest w TRAIN drugiej wersji, 83 w TRAIN trzeciej — nie stanowią ich niezależnego przyszłego testu. Wszystkie T=.7 (dolna granica istniejącej siatki .7,.85,1,1.15,1.4,1.8,2.2); ten sam parent i ta sama funkcja dają identyczne prawdopodobieństwa. Nie rozszerzać gridu na obejrzanej ocenie, nie mnożyć identycznych prognoz jako niezależnych głosów.

## 3. Rzeczywista ocena pierwszego registry candidate
146 wspólnych meczów, coverage 146/146, cztery ISO-week blocks. Surowe i skalibrowane metryki oraz wszystkie reliability bins odtworzone zgodnie z zachowanym review.
| Miara | M0 raw | T=.7 |
|---|---:|---:|
| Brier sum3 | .6029385544537387 | .5975121674941063 |
| Log Loss | 1.0083867608804753 | 1.0010901555807572 |
| Top1 ECE 10 bins | .04319984089015315 | .028884951205742113 |
| Top1 accuracy | .5068493150684932 | .5068493150684932 |

Delta candidate−raw per league (ujemne = poprawa; małe grupy, opisowe bez nowej selekcji):
| Liga | N | Δ Brier | Δ LL |
|---|---:|---:|---:|
| BEL | 18 | .017975827 | .032414506 |
| ESP | 24 | -.012515470 | -.016178077 |
| FRA | 11 | -.014536034 | -.026908940 |
| GER | 19 | -.015518982 | -.024174841 |
| ITA | 24 | -.004260974 | -.005165128 |
| NED | 17 | -.011644251 | -.020513734 |
| POL | 13 | .000444095 | .000043772 |
| TUR | 20 | -.003312335 | -.001652190 |

CI95 obu strat = null (INSUFFICIENT_INDEPENDENT_WEEKS), bez dowodu istotnej przewagi; BEL/POL pogorszenie obu strat, nie kalibrować per liga na tych samych meczach. Registry policy min_new=30, min_pairs=100, min_coverage=.9, loss_margin=.001, embargo 7d; wymagane CI, ECE i accuracy oraz owner review. Keep M0. T06 siedem tygodni dotyczy formalnego Step17, nie modyfikuje innych protokołów. Cztery tygodnie niewystarczające także przy progu 7.

Porównanie z wcześniejszymi audytami (nie dodawać prób do n=146): [T05](KB3_T05_CALIBRATION_REVIEW_2026-12-23.md) FIT100 T=.7, pierwotny HOLDOUT50, strict post-review 224 / 5 tygodni; Brier .607183→.603747, LL 1.015213→1.011366, ECE10 .053076→.037106, accuracy 113/224; 5/8 lig poprawa obu strat, 3/8 pogorszenie. T05 i T16 używają top1 ECE10; odrębne kohorty, nie agregować. Etykieta ECE5 była omyłką skorygowaną w T16.2. [T06](KB3_T06_STEP17_SEVEN_WEEK_POLICY_2026-12-23.md) 307 exact pairs/7 tygodni, full-five=0, CI strat obejmują zero. Bez GATE PASS.

## 4. Kalibracja count była już wykonywana
Reuse z rejestru R11e (144 FIT/106 CAL/55 VAL, 306 obserwacji holdout; 20 wariantów) i R11f #229/#230 (305 tych samych meczów na każdy rynek, 35 tygodni, sezon POL 25/26 retrospektywny i już oglądany). Poniższe to odczyt wcześniej utrwalonego wyniku R11f, NIE ponowny rescore raw data, nie nowy PIT, nie 1525 niezależnych meczów. Binary Brier sum-2, OVER ECE; nie porównywać bezpośrednio z 1X2 ECE top1.
| Rynek/linia | Nominowany model | LL empirical | LL raw -> cal | Brier raw -> cal | ECE raw -> cal | Decyzja istniejąca |
|---|---|---:|---|---|---|---|
| Faule 24.5 | A-NB | .6915 | .7142→.6961 | .5171→.5024 | .0895→.0537 | poprawa vs raw, nie vs empirical |
| Rożne 9.5 | P | .6977 | .6962→.6986 | .5031→.5054 | .0408→.0533 | NO-GO, nawet 50/50 lepszy punktowo |
| Żółte 4.5 | NB | .6800 | .6743→.6710 | .4813→.4780 | .0445→.0184 | CI vs empirical obejmuje zero |
| Strzały 24.5 | P | .6168 | .6249→.6087 | .4326→.4174 | .1114→.0693 | istniejąca nominacja POL, niezależny forward wymagany |
| Celne 8.5 | A-P | .6923 | .7198→.6948 | .5239→.5016 | .0794→.0244 | poprawa vs raw, nie udowodniona vs empirical |

Nie powtarzać benchmarków R11e/f, nie zmieniać nominacji ani protokołu przyszłego POL i R13. BTTS i inne linie wymagają własnego dowodu; nie przenosić automatycznie temperatury 1X2 ani strzałów na pozostałe rynki.

## 5. Ensemble i plan dalszy
#198 istniejący mechanizm versioned freeze_ensemble, wymóg zatwierdzonego manifestu i różnych źródeł bazowych; fail closed. T14 potwierdził prototyp, w sprawdzonych tracked config entries=[]; prywatne piny nieaudytowane. Nie uznano tego za wynik nauczonego ensemble. Nie znaleziono zatwierdzonych, rozłącznych dowodów do nowego ensemble fit ani osobnej rzeczywistej przewagi Platt/izotoniki w sprawdzonym zakresie (nie dowód globalnej nieobecności). Odkładamy oba nowe fity; ewentualnie jedna z góry uzasadniona metoda na przyszłym, odrębnym protokole z wcześniejszym FIT/CAL/VALID, nową oceną po freeze, porównaniem raw i T oraz coverage/LL/Brier/ECE i odpowiednią liczbą bloków. Ensemble dopiero po kwalifikacji rzeczywiście różnych modeli, porównanie do najlepszego pojedynczego i prostego średniego, bez głosów z identycznych wersji temperatury. Wagi wyłącznie na wcześniejszej próbie.

**Pierwotna kolejka: T17** (właściciel następnie zdecydował kontynuować T16.2; [Platt](KB3_T16_2_PLATT_RESEARCH_2026-12-23.md) NO-GO, T17 pozostaje gotowy po T16): odczytowa inwentaryzacja już posiadanych quote/receipt i adapterów OddsPapi/MultiModel w kontekście T10, tożsamość realnego operatora Superbet, market ID, exact line, selection, period, capture/freeze clock, braki null, bez nowych GET sportowych i płatnych zapytań OddsPapi, bez aktywacji TOP. Okazać brakujące dowody per rynek, nie powtarzać archiwalnych kampanii. P0/R13 continuity obserwować niezależnie, bez restartu lub dodatkowego dispatch. Wykorzystać obecne archiwa, zachować formalne gate i chroniony TEST. 
