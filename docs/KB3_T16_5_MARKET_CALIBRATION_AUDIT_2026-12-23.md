# T16.5 — kalibracja per rynek, linia i okres, 23.12.2026

**T16_5_GOAL_MARKETS_DIAGNOSTIC_COMPLETE / COUNT_REUSE / NEW_CALIBRATOR_DEFERRED / NO_PROMOTION.** Wykonano audyt rzeczywistych natywnych prognoz binarnych M0-720 90 min oraz diagnostyczny odczyt strat i reliability na wcześniej widzianych meczach; to nie nowy fit kalibratora. Następny T16.6: istniejący mechanizm ensemble, kwalifikacja różnych baz i możliwość z góry ustalonych wag research-only na rozłącznym późniejszym okresie.

## 1. Źródła i rozłączność

- Przed audytem main 6b12ec3e3442f9b8fd5faea523a9b131f007f8fc; aktualne T16.4 TRAIN80/CLASS20/EVAL100/7 tyg. obowiązuje w T16.4; nie kopiować mechanicznie do count/R13. T10, T12, T13, T16, R11e/f i rejestr przejrzane, wyszukiwanie `p_btts_yes calibration`, `p_over calibration`, `binary calibration`. T12 stary wspólny VALID 374 i 18 zdarzeń; nie znaleziono w tym zakresie odbioru dokładnego strict224 z odrębnymi loss i FIT-only frequency dla czterech natywnych prognoz M0-720. Nie jest to dowód globalnej nieobecności.
- Istniejący T06 artifact 17618653086 / snapshot 23.12 02:22:48 UTC. ZIP SHA256 f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01, SQLite SHA256 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da przed i po. mode=ro/immutable=1, query_only, integrity_check ok, foreign_key_check empty. Reuse run_platt.py blob adc1493142fd06076bf18c627fdc1985a2cba390, audit_league_support.py blob 04c1988176985b35d7d46c46ac8e6898e5f7e30e. Semantyka i sposób tworzenia settlement hash z src/kb3_step16_m0_720_eight_forward.py blob fb6815d3c07f1ba285ae915820e2abce89237b85: natywne score_home/away 90 min, finished, po maturity, dokładna tożsamość.
- 503 unique forecasts, 489 proof+settlement metadata, 50 pierwotnego HOLDOUT50 wykluczone **przed** odczytem indywidualnych etykiet. Pozostałe 439: forecast canonical hash, scope/model/parameter/clock, proof, settlement identity/outcome, zrekonstruowany exact settlement hash (439/439), natywna wartość integer 90 min, wymagane pola p_over (dokładne 1.5/2.5/3.5) i p_btts_yes, skończona p in (0,1), monotoniczność over, BTTS ⊆ over1.5. 439/439 dla każdego z czterech rynków, 1756 par market-event lecz 439 meczów. Nie jest to pełne operacyjne coverage wszystkich fixtures. Nie odczytano chronionego ENG TEST.
- FIT100 członkowie i pin a2ed0c3ff4c8d95935588058f003a9b46ca8cf3f0e973edadc340f1e42075d0e, wynik dostępny przed pierwszym capture EVAL; exact T05/T16.2-4 strict224 membership fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e i proof+settlement ca083d2323de001cdc98baea10960eeac7e176c65b228b98e87aaeb5d7834979. All non-HOLD member map 12c3b4ce01430cc582a2d85da757d0c96f0a55c785dcedf29395575a3b296ab0. FIT/EVAL ID i fixture overlap=0; HOLDOUT50 overlap=0. 115 innych non-HOLD: kontrola kompletności, nie scoring. Strict224 to te same uprzednio widziane mecze 1X2 (5 ISO weeks W48–52), nie nowy niezależny TEST. Nowa dokumentacja binarna nie odtwarza czasu historycznych freeze kalibratora. Nie wykonano zewnętrznej reautentykacji dawnych hostów.

## 2. Faktyczna dostępność i diagnostyka bramkowa

| Natywny rynek 90min (total obu drużyn) | 439 +/− | FIT100 +/− | DIAG224 +/− | Średnie p raw DIAG | Częstość DIAG |
|---|---|---|---|---:|---:|
| OVER 1.5 | 356/83 | 83/17 | 183/41 | .817116 | .816964 |
| OVER 2.5 | 265/174 | 64/36 | 135/89 | .601754 | .602679 |
| OVER 3.5 | 164/275 | 42/58 | 84/140 | .378282 | .375000 |
| BTTS YES | 252/187 | 60/40 | 130/94 | .610532 | .580357 |

Nie dorabiać innych linii/bramek/połów/handicap z pól niewystępujących w exact freeze. P(UNDER/NO)=1−P(OVER/YES) dla zdefiniowanych binary (bez push); okres 90 min bez dogrywki. To natywne wyniki, nie dowód rozliczenia operatora.

Reference: stała Laplace frequency alpha=1 obliczona wyłącznie na FIT100, (positive+1)/(100+2); ten sam typ prostej referencji co R11f, bez fitu kalibratora. LL naturalny, Brier sum-2 = 2(p−y)^2, ECE event 10 equal-width bins; nie utożsamiać ECE top1 1X2 z ECE event. Accuracy z progiem p>=.5, reliability i exact loss w maszynowym JSON. Nie stroić po ujawnieniu.

| Rynek | FIT-only p | Brier raw | Brier freq | LL raw | LL freq | ECE raw | ECE freq |
|---|---:|---:|---:|---:|---:|---:|---:|
| OVER 1.5 | .823529 | .298931 | .299153 | .475749 | .476112 | .000152 | .006565 |
| OVER 2.5 | .637255 | .477754 | .481305 | .670695 | .674464 | .043551 | .034576 |
| OVER 3.5 | .421569 | .467027 | .473087 | .659748 | .666062 | .010154 | .046569 |
| BTTS YES | .598039 | .487566 | .487711 | .680680 | .680824 | .030175 | .017682 |

M0 raw punktowo lepszy w obu proper losses dla 4/4, różnice LL −.000364/−.003769/−.006313/−.000144, ECE mixed. Dla BTTS różnica mean p−event=+3.02 pkt proc; dla O2.5 −0.09 pkt proc średnio nie oznacza poprawności wszystkich binów. Bardzo małe ECE O1.5 nie dowodzi idealnej kalibracji, silna przewaga jednej klasy. FIT100 ma tylko 17 ujemnych O1.5; pozostałe najmniejsze klasy 36/42/40. Żadna nowa niezależna ocena po fit/freeze (N=0), brak CI formal, zatem KEEP raw, nie przenosić temperatury .7 z 1X2 ani stroić na DIAG224. 4 rynki silnie związane, nie liczyć 896 par jako 896 niezależnych meczów ani dokonywać selekcji z ich wyników. Odrębna kalibracja binarna dopiero w predeklarowanym protokole z wcześniejszą próbką i świeżą oceną, zachować monotoniczność linii i BTTS subset w ewentualnej jointly calibrated dystrybucji. Nie deklarować jakości per liga na małych n; evidence zawiera liczebności per league, nie nowe metryki per liga.

## 3. Count — istniejące kalibracje R11e/f, nie dublować

Przypięte źródła #229 R11e head a430a6193dda2fdb799f21396ba00e5b73e21d68 blob 1d8ac8838c9db7bcbbb608b852f019526752e958 oraz #230 R11f head 27a0c9e6b3e810619a570b9dd8818eb0a354efeb blob f9db0206a79e7629942d720c5b9957b44f3691b2; te same definicje linii, R11f wcześniejsza 23/24 FIT i 24/25 CAL, po freeze 25/26 retrospektywna EVAL 305 meczów (35 tyg.), pilot wyłączony. R11e już ocenione 306, wcześniejsze role FIT/CAL/VAL, 20 wariantów. Wyniki R11f z odebranego 18.12 rejestru (zrzuty terminala właściciela, nie bezpośrednio prywatny JSON, bez nowego scoringu). Potwierdzono w R11f kod `binary(over) = {"1":over,"X":0.0,"2":1-over}`: etykieta legacy brier_sum3 to matematycznie binary sum-2, nie 1X2. Poprzedni rejestr historyczny pozostaje zachowany.

| Rynek i linia POL 90 min | OVER/UNDER | Wcześniejsza nominacja | LL raw→cal | LL empirical FIT | Brier raw→cal | Status |
|---|---:|---|---|---:|---|---|
| Faule 24.5 | 163/142 | A-NB | .7142→.6961 | .6915 | .5171→.5024 | poprawa vs raw; brak przewagi vs FIT |
| Rożne 9.5 | 149/156 | P | .6962→.6986 | .6977 | .5031→.5054 | NO-GO, gorzej vs raw i FIT |
| Żółte 4.5 | 120/185 | NB | .6743→.6710 | .6800 | .4813→.4780 | CI vs FIT przecina zero |
| Strzały 24.5 | 218/87 | P | .6249→.6087 | .6168 | .4326→.4174 | istniejąca nominacja, CI obie straty poniżej zera vs FIT i raw; future wymagany |
| Celne 8.5 | 146/159 | A-P | .7198→.6948 | .6923 | .5239→.5016 | poprawa vs raw; brak przewagi vs FIT |

CI i ECE zachowane w R11f 18.12; nie powtarzać benchmarku, nie zmieniać nominacji. 305×5 nie jest 1525 niezależnymi meczami. Dane Soccer Data POL oddzielnie od PitchAPI, brak bezpośredniego PIT i operatora, EVAL sezon był już używany w szerszym KB3. R13 original #249 ma 8 config across ESP/GER/FRA/ITA, brak nowych metryk przed planowym review; ostatnie odebrane (T03 23.12 11:53 CET) 26 frozen/12 dojrzałych meczów, 7 settlement rows / 19 missing / 8 odrębnych mature missing, nie bieżący odczyt. R13 min 50 różnych rozliczonych meczów i 8 tygodni per liga/rynek po 16 tyg. +7dni; nie zamieniać na 7 tyg. Step17 ani TRAIN80. Nie czytano indywidualnych R13 rezultatów i nie wykonano metryk. P0 last-known z T03: 748 wierszy rynku/676 settled/72 pending (64 finished stats unavailable, 4 finish unconfirmed, 4 future), nie 676 odrębnych meczów; brak nowego local read. Nie sumować z powyższymi księgami. T10: exact operator approval config blob 151a1f6fbb4b61b906862d6e6141d6a3d356c31c, entries=[], 0 zatwierdzonych packetów. Nie tworzyć automatycznych pinów, rynków połów czy innej linii; prawdziwe kursy/settlement operatora nadal do T17.

## 4. Decyzja i kolejka

Audyt T16.5 zakończony w zakresie dostępnych dowodów: 4 natywne rynki bramkowe nowo przeliczone diagnostycznie, 5 count per linia reuse R11e/f. 1X2 T16.2–4 osobno; brak pokrycia nowej próby do dopasowania odrębnych kalibratorów; zachować niezmienione modele. Nie uznano operatora/handicap/half/side za gotowe. Realny fresh P0/R13 do istniejącej odczytowej diagnostyki w sesji właściciela; brak blokady T16.6, nie powtarzać procesów produkcyjnych.

T16.6: najpierw sprawdzić #198 versioned ensemble freeze i rozłączne modele źródłowe (M0, rzeczywiste Elo/CatBoost według T06/T14), czy istnieją już wyniki equal-weight/fixed-weight na tych samych meczach. Ewentualnie jedna z góry ustalona nieuczona mieszanka rzeczywiście różnych baz, tylko przy jawnej kwalifikacji i odrębnej próbce, porównana do najlepszej pojedynczej i prostego benchmarku. Nie mieszać identycznych temperatur ani dobierać wag na DIAG224; T16.7 learned weights wyłącznie wcześniejsza próbka, T16.8 i T16.9 osobno. T17 dalej po T16. Formalne 15/29, GATE16/17 PENDING.

## 5. Reprodukcja

`research/t16_5/audit_goal_markets.py`, `test_audit_goal_markets.py` i evidence `research/t16_5/evidence/goal-markets.json`. Canonical SHA256 b74ee93fbf41ea5f89d4f5d0597feae395818463fb2f29dfc484a43978bc07af, file SHA256 9f9f0a5ac15bab8b899d84d4319d9cdfef3cbd6ca4ff847e8faa531e565e3a53. Dwukrotny realny odczyt identyczny byte-for-byte, 19/19 nowe synthetic tests, 50/50 dotychczasowe T16; wrong DB pin rejected before output. Wyłącznie aggregates, bez surowych danych w repo.

```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest research.t16_5.test_audit_goal_markets -q
PYTHONDONTWRITEBYTECODE=1 python -m research.t16_5.audit_goal_markets ledger.sqlite --output goal-markets.json
```

Zero sport API, OddsPapi, workflow dispatch, zmian produkcyjnych, budżetów, kodu pętli P0/R13, nowych fitów kalibratora i ochronnych danych ENG TEST/HOLDOUT50 labels. Dedykowany monitoring T16.4 o 08:00 działa według oddzielnego harmonogramu.
