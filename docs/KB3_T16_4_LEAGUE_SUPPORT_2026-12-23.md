# T16.4 — wsparcie prób do kalibracji per liga, 23.12.2026

**T16_4_LEAGUE_SUPPORT_AUDIT_COMPLETE_INSUFFICIENT_SEPARATE_SAMPLES / NEW_FIT_DEFERRED / NO_PROMOTION.** Właściciel zlecił T16.4; wykonano rzeczywisty audyt odczytowy z potwierdzonymi prognozami i rozliczeniami, nie fit ośmiu kalibratorów. Zakończono inwentaryzację, ale bramka do nowego eksperymentu pozostaje otwarta. Aktywny M0 bez zmian, T=.7 pozostaje pooled benchmarkiem badawczym. Nie wybierać Platt/ISO/temperature indywidualnie per liga po obejrzeniu EVAL224.

## 1. Źródła i integralność

- Main przed audytem `d2c9ab939754dbeff750ead36e0cd307213fdc1e`. Rejestr i [T16.3](KB3_T16_3_ISOTONIC_RESEARCH_2026-12-23.md) wskazują T16.4 jako audyt wsparcia przed potencjalnym nowym protokołem. T05, T16, T16.2, T16.3 i T14 pozostają odrębnymi dowodami. Odczyt rejestrów i search „league_temperature”, „league calibrator”, „partial pooling”, „per_league calibration”; w przejrzanym main `src/kb3_step16_m0_720_calibration.py` (d7c653f3d8f04e606dd67ea07c605e963a764d4f) stosuje fit globalny i raport per liga. Nie potwierdzono odrębnego realnego fitu per liga dla tej samej wersji M0 i typu dowodu; nie jest to dowód globalnej nieobecności.
- Istniejący T06 artifact 17618653086, ZIP SHA256 `f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01`, member `forward_m0_720_eight/kb3_forward_eight.sqlite`. SQLite SHA256 przed/po `7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da`; snapshot 23.12 02:22:48.199790 UTC. mode=ro, immutable=1, query_only, integrity_check ok, foreign_key_check empty.
- Odczyt gałęzi `kb3-operational-state`: aktualny w chwili audytu head nadal `62a059409d7c474fe006ca2b040b3fca0ab37ffa`. Registry blob `4de11b7311435ad3067180de04ff230e5cf37e7e`; manifesty 47/207/276 i odpowiadające git bloby opisane w [T16](KB3_T16_CALIBRATION_REUSE_AUDIT_2026-12-23.md). SHA każdego manifestu i mapy memberów ponownie zweryfikowane, próby zagnieżdżone, member proof+settlement oraz zegary dostępności do **oryginalnego train_cutoff** zgodne. 7-dniowe embargo #201 pozostaje bez zmian.
- Reuse `research/t16/run_platt.py` blob `adc1493142fd06076bf18c627fdc1985a2cba390` i `src/kb3_step14_m1_math_calibration.py` blob `1f0bc3416f68fead9f3d9813b9e8abfca926501e`. Kod T16.4 nie wywołuje fit/predict/score. Odczyt 503 unikalnych (league,native IDs) M0 EARLY, tylko osiem lig BEL/ESP/FRA/GER/ITA/NED/POL/TUR; 489 skojarzonych proof+settlement. Oryginalny HOLDOUT50 wykluczony **przed** odczytem indywidualnych etykiet; tylko metadane przynależności i liczebności. Dla 439 pozostałych sprawdzono hash prognozy, scope, model, parametry, 90-min lead, maturity+3h, audit/observation clock i zgodność wyniku z golem, unikalność ID. Nie reautentykowano zewnętrznie wszystkich historycznych eventów hosta ani nie odczytano ENG TEST.
- Przypięte FIT100 i EVAL224 member pins zgodne z T16.2/3: odpowiednio `a2ed0c3ff4c8d95935588058f003a9b46ca8cf3f0e973edadc340f1e42075d0e` i `ca083d2323de001cdc98baea10960eeac7e176c65b228b98e87aaeb5d7834979`. 439 member map pin `12c3b4ce01430cc582a2d85da757d0c96f0a55c785dcedf29395575a3b296ab0`. EVAL224 ID pin `fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e`.
- Audyt T14: starsze #144 ma 3167 odrębnych historycznych celów i 942 VALID, ale inny kontekst M0_FIXED720_REPLAY/ABC, uprzednio oceniony, retrospektywny. Nie dodawać do powyższych prospektywnych zamrożeń M0, nie używać jako nowy niezależny TEST. A7 to dane historyczne o meczach, nie komplet oryginalnie zamrożonych prognoz tej wersji M0. R11e/f kalibracja count POL to inna linia/rynek/estymator; patrz T16. Brak dowodu, że inne nieodczytane archiwa zawierają kwalifikowaną próbę; audyt nie stanowi globalnego spisu wszystkich prywatnych danych.

## 2. Liczebność i klasy

Przed odczytem szczegółowych liczebności ustalono roboczy, konserwatywny screening eksperymentu: min 100 unikalnych TRAIN per liga, min 20 przykładów każdej klasy 1/X/2, oddzielna późniejsza ocena min 100 par per liga i 7 bloków tygodni ISO, rzeczywiste pre-match freeze po zamrożeniu kandydata. To propozycja badawcza, nie formalne nowe progi KB3, nie obliczenie mocy, nie dowód przewagi. Formalna siedmiotygodniowa polityka Step17 i istniejące wymagania CI/coverage/promocji bez zmian. Nie dodawać próbek tylko po to, aby osiągnąć progi.

| Liga | Forecasts | Settled proof | HOLD50 meta | FIT N | FIT 1/X/2 | DIAG N | ISO tyg DIAG | #201 N47 | N207 | N276 | DIAG ∩ N276 | FIT100 ∪ N276 | Max non-HOLD N |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BEL | 64 | 55 | 7 | 12 | 6/1/5 | 21 | 3 | 7 | 18 | 27 | 12 | 39 | 48 |
| ESP | 73 | 73 | 7 | 13 | 6/2/5 | 37 | 5 | 7 | 32 | 42 | 26 | 55 | 66 |
| FRA | 54 | 52 | 7 | 10 | 8/0/2 | 20 | 3 | 6 | 26 | 35 | 20 | 45 | 45 |
| GER | 63 | 63 | 8 | 14 | 6/4/4 | 29 | 4 | 4 | 23 | 32 | 20 | 46 | 55 |
| ITA | 70 | 70 | 7 | 13 | 8/1/4 | 34 | 4 | 7 | 30 | 38 | 22 | 51 | 63 |
| NED | 63 | 61 | 8 | 11 | 6/3/2 | 27 | 4 | 7 | 25 | 33 | 18 | 44 | 53 |
| POL | 56 | 55 | 6 | 13 | 7/3/3 | 23 | 4 | 5 | 25 | 33 | 20 | 46 | 49 |
| TUR | 60 | 60 | 0 | 14 | 6/2/6 | 33 | 5 | 4 | 28 | 36 | 23 | 50 | 60 |
| **TOTAL** | **503** | **489** | **50** | **100** | **53/16/31** | **224** | **5 łącznie** | **47** | **207** | **276** | **161** | **376** | **439** |

Wszystkie kolumny z tego samego snapshotu; nie sumować kohort. Max non-HOLD to górne ograniczenie liczebności archiwum, NIE gotowy TRAIN. 439 = FIT100 + strict224 + pozostałe 115. Prognozy FIT100 z 30.10–07.11; EVAL224 od 28.11 do 21.12, pięć ISO tygodni. FIT100 ma 0–4 remisów per liga; FRA nie ma ani jednego. Nawet przy hipotetycznej konsumpcji całych 439, nie ma ligi z N≥100, a zniknęłaby rozłączna próba oceny.

## 3. Chronologia i ponowne użycie próby

| Już istniejący fit #201 | Train cutoff UTC | Fit UTC | N | Z nowych względem poprzedniego | Wspólne ze strict224 |
|---|---|---|---:|---:|---:|
| 47 | 23.11 00:00 | 30.11 19:54 | 47 | 47 | 0 |
| 207 | 09.12 00:00 | 16.12 01:10 | 207 | 160 | 92 |
| 276 | 15.12 00:00 | 22.12 12:41 | 276 | 69 | 161 |

FIT100 i HOLDOUT50 rozłączne z każdym #201 TRAIN. 47 ⊂ 207 ⊂ 276: 276 unique, nie 530. FIT100 ∪ N276 = 376, 39–55 per liga, w tym 161 z 224 (~71,9%) już obejrzanego DIAG. Pozostałe 63 DIAG nie stają się nowym TEST: już oceniono je T05/T16.2/3, a chronologia względem najnowszego fitu nie kwalifikuje żadnej z nich. Liczba rozliczonych prognoz w badanym archiwum z capture i kickoff po 22.12 12:41:38 UTC, poza wcześniejszym TRAIN: **0**. Dla nowego kandydata T16.4 po przyszłym freeze: **0**, nie wykonano takiego freeze ani fitu. Nie wyciągać z tego twierdzeń o stanie UserLAnd poza snapshotem.

## 4. Decyzja i co dalej

**0/8 lig kwalifikuje się do osobnego eksperymentu w ustalonym screeningu.** Brak osobnego fitu, nie z powodu błędu technicznego lub budżetu; brak odpowiedniej liczebności niezależnej próby. Keep raw M0 jako incumbent, T=.7 jako globalny research-only benchmark. Nie zastosowano fallbacku w produkcji i nie wybrano indywidualnych kalibratorów z obejrzanych metryk.

Rozsądniejsza przyszła opcja: *partial pooling* — wspólna baza i silnie regularyzowane odchylenia temperatury ligowej (np. log T_l = log T_global + delta_l z karą za delta_l²); ligi ze zbyt małym wsparciem używają wspólnej temperatury w proponowanym eksperymencie. Taki wariant wymaga odrębnego predeklarowanego TRAIN, ustalenia kary/minimum support tylko na wcześniejszych danych, wspólnego zamrożenia i prawdziwie nowej oceny po cutoffie z coverage, sparowanymi Brier/LL, ECE/accuracy i CI blokowym. Nie stroić na strict224 ani przeliczać ponownie tego holdoutu; nie zmieniać polityki #201. Nie uruchomiono eksperymentu partial pooling — jest propozycją, nie wynikiem treningu. Dodatkowe historyczne statystyki samodzielnie nie stworzą nowych, rzeczywiście przedmeczowych prognoz. Obecne pętle mogą gromadzić nowe dane naturalnie.

**T16.5 następny:** kalibracja per rynek i dokładna linia/okres. Najpierw odczyt nominacji R11e/f (POL faul/rożne/żółte/strzały/celne) oraz istniejących manifestów count R13, P0/Step17 i innych binarnych wyników (O/U, BTTS tylko jeśli źródła spełniają kontrakt). Ustalić liczebność unikalnych meczów, rzeczywiste freeze→settlement, kompletność i rozłączność TRAIN/EVAL, oddzielić sum-2 Brier od 1X2 sum-3, zero lub null poprawnie obsłużyć. Nie powtarzać istniejących fitów lub używać już obejrzanych sezonów jako świeży TEST. Temperatura 1X2 nie jest kalibratorem wszystkich rynków. Potem T16.6 ensemble z ustalonymi wagami, T16.7 wagi uczone tylko przy kwalifikowanych źródłach, T16.8 porównanie i T16.9 shadow w odrębnym protokole; T17 po T16.

## 5. Reprodukcja i testy

Nowy kod `research/t16/audit_league_support.py`, `research/t16/test_audit_league_support.py`; raport wyłącznie agregatów `research/t16/evidence/league-support.json` canonical SHA256 `f7829a4532de9ed1ec8ca22d34fffbc9d3ed4b8e577d56307d199235a024a923`, plik SHA256 `7ac00bc753bf9f304eb1bf1517d072262f85024786300a9f5c9786f6cb439212`. Dwa przebiegi identyczne byte-for-byte; dodatkowo powtórzono na byte-identycznym kodzie zależności z main. 14/14 nowe unit tests, 48/48 pełne T16 (Platt, ISO, League support); zmienione źródło SQLite lub manifest odrzucone bez outputu. Żadnych nowych score, fit, wierszy danych w repo czy odczytu etykiet ochronnych HOLDOUT50.

Uruchomić w izolowanym katalogu z wcześniej przypiętym DB i 3 manifestami `<version>.json` z ledger w pinned operational commit; output musi nie istnieć. Nie korzystać z aktualnego produkcyjnego DB.

```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s research/t16 -p 'test_*.py' -q
PYTHONDONTWRITEBYTECODE=1 python -m research.t16.audit_league_support ledger.sqlite operational --output league-support.json
```

Zero wywołań sport API (w tym OddsPapi), zero workflow dispatch/Step17/Watchdog/Recovery, bez zwiększenia limitów. Ani R13, ani P0, modele/konfiguracja aktywna i protected ENG TEST niezmienione. Formalne 15/29, GATE16/17 PENDING; T16.4 audyt wykonany, fit/promotion nie. 
