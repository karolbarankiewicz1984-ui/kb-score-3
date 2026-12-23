# T16.3 — rzeczywisty fit kalibracji izotonicznej, 23.12.2026
**T16_3_REGULARIZED_ISOTONIC_FIT_AND_DIAGNOSTIC_COMPLETE / MIXED_METRICS / NO_GO_PROMOTION_THIS_VARIANT.** Właściciel zlecił T16.3. Nowe pytanie: czy jeden ustalony przed nowym scoringiem, silnie ograniczony wariant monotonicznej kalibracji nieliniowej poprawia 1X2 względem M0, T=.7 i Platt? W sprawdzonym main search „isotonic”, „IsotonicRegression”, „pool_adjacent_violators” znaleziono zalecenia docs/MODEL.md i historyczny Step14 M1R (bez fitu izotonicznego na VALIDATION), brak potwierdzonego wcześniejszego fitu w tym zakresie. Nie dowód globalnej nieobecności.

## 1. Protokół zamknięty przed nową oceną
- Ten sam scope M0_ELO_POISSON_RESEARCH_720TRAIN_V1, osiem lig EARLY 1X2 90 min, dokładnie FIT100 z T16.2. Liczebność 53/16/31 (1/X/2), 100 różnych raw scores na klasę; X rozrzut .191343–.239566. To mało dla nieskrępowanego klasycznego PAV karmionego pojedynczymi etykietami. Zdecydowano o **jednym regularyzowanym wariancie grupowanym OVR**: min 100 meczów i min 10 pozytywów/negatywów na klasę, 3–5 uporządkowanych grup co najmniej 20 wierszy, nie dzielić związanych score, granice wyłącznie po sortowaniu prawdopodobieństw. Cel grupy = (częstość empiryczna + średnia surowa P)/2 (stały shrink 1:1, połowa masy pseudoobserwacji); ważony PAV z wagami liczebności, interpolacja liniowa między centrami, stałe wartości poza centrami, po czym normalizacja trzech map do sumy 1. Funkcje klas monotoniczne przed normalizacją; końcowe prawdopodobieństwa nie mają automatycznej gwarancji doskonałej kalibracji. Parametry i reguły nie były przeszukiwane. To NIE czysty nieskrępowany isotonic, NIE dowód dla wszystkich wariantów. Dla tej próby po 5 grup/20 meczów na każdą klasę, 3–4 unikalne poziomy.
- FIT wykonany 23.12 na starej próbce, nie wcześniejszy prospektywny freeze. Osobne CLI fit i evaluate; manifest z canonical SHA utrwalony jako Git blob przed odczytem etykiet EVAL. Nie dopasowywać po obejrzanych wynikach. EVAL strict224 z T05/T16.2 (5 ISO weeks), dokładna rozłączność FIT100/HOLDOUT50. Pierwszy HOLDOUT50 wyłączony z treningu i scoringu; tylko zweryfikowany manifest do wykluczenia ID. Chroniony ENG TEST nietknięty. Reuse EVAL224 do diagnostyki, **NIE nowa, niezależna próba potwierdzająca**. Prognozy późniejsze niż historyczny FIT, ale nowa metoda była fitted 23.12; brak nowego forward freeze. Bez sumowania kohort T05/T16/T16.2.
- Użyto tej samej lokalnej kopii archiwum T06 artifact 17618653086, ZIP SHA f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01; SQLite SHA 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da przed/po identyczny. Odczyt immutable, query_only, integrity=ok, foreign keys empty. Reuse `run_platt.py` (SHA256 0ca27589a2987d09087ef6df6d221e6293d5c0921b05d16c25db95703f07426a) do pełnych source hashes/identity/PIT cutoff/stored proof/settlement/clock checks, bez wywoływania fit Platt. FIT candidate historyczny pin cb9f836130bd08241f9aa41c06438278d72320df0e6be55ea8eb570c77fee6c2; HOLDOUT pin 1848541813f14d0c8bf1064d61c37f3d01ae9af6c7cf0b6402e39a4c11544e55. FIT100 map members a2ed0c3ff4c8d95935588058f003a9b46ca8cf3f0e973edadc340f1e42075d0e, EVAL224 IDs fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e i map proof+settlement ca083d2323de001cdc98baea10960eeac7e176c65b228b98e87aaeb5d7834979 — identyczne z T16.2. Stored attestation, nie nowe zewnętrzne poświadczenie hosta.
- Wspólny scoring 4 wariantów, EVAL wszystkie dokładnie te same 224 mecze, coverage=100% w replay, nie gwarancja przyszłego coverage. T16.2 baseline parity PASS dla raw/T/Platt: n, LL, Brier, top1 ECE10, accuracy pooled, per league i per ISO week zgodne do 1e-11. Nie powtarzano treningu T ani Platt. Bez automatycznej selekcji i CI95 z pięciu wcześniej oglądanych bloków.

## 2. Wynik realny
| Próba | N | Wersja | Brier sum3 | LL | ECE top1 10 bins | Trafność |
|---|---:|---|---:|---:|---:|---:|
| FIT in sample | 100 | M0 | .5735652511 | .9657017645 | .1574992187 | .57 |
| FIT in sample | 100 | T=.7 | .5536847148 | .9369887166 | .0669562159 | .57 |
| FIT in sample | 100 | izotoniczna | .5532666176 | .9351557820 | .0982477382 | .61 |
| Reused diagnostic | 224 | M0 | .6071831240 | 1.0152130827 | .0530759881 | 113/224 |
| Reused diagnostic | 224 | T=.7 | .6037468965 | 1.0113656058 | .0371056897 | 113/224 |
| Reused diagnostic | 224 | Platt (reuse) | .6171966219 | 1.0316730276 | .0916013393 | 112/224 |
| Reused diagnostic | 224 | izotoniczna | .6097179085 | 1.0191667890 | .0213266867 | 113/224 |

Izotoniczna vs T: ΔBrier +.0059710120 (względnie ok. +0.99%), ΔLL +.0078011832 (ok. +0.77%), ΔECE −.0157790031 (−1.58 p.p., względnie ok. 42.5% redukcji ECE); trafność bez zmiany. Względem raw M0 gorsza LL/Brier, lepsza ECE. Względem Platta lepsze wszystkie cztery statystyki. T nadal najlepszy w dwóch proper scoring rules; ECE zależy od binningu i n, nie zastępuje LL/Brier. Nie wybierać wariantu jedynie na podstawie ECE. Classwise ECE10 (1,X,2): raw .04596048/.00402968/.04891929; T .04040805/.04044515/.03715747; Platt .10715179/.07437446/.05049036; ISO .05383667/.03648949/.02367452. Nie wszystkie klasy poprawiają kalibrację. Stałe wartości poza centrami: 1 25 przed i 25 po, X 23 przed i 25 po, 2 27 przed i 25 po (zdarzenia mogą się pokrywać, nie 150 unikatowych meczów). To ograniczenie elastyczności/ekstrapolacji.

| Liga | N | Δ Brier ISO−T | Δ LL ISO−T |
|---|---:|---:|---:|
| BEL | 21 | -.00913121 | -.02181601 |
| ESP | 37 | .02099766 | .03190578 |
| FRA | 20 | -.01118729 | -.01978196 |
| GER | 29 | .00788220 | .00861313 |
| ITA | 34 | -.00412168 | -.00631402 |
| NED | 27 | .01291034 | .01498016 |
| POL | 23 | .00898765 | .01929678 |
| TUR | 33 | .01007129 | .01628278 |

3/8 liga poprawa obu strat vs T (BEL/FRA/ITA), 5/8 pogorszenie. Względem raw obie poprawia tylko FRA/GER. N per liga 20–37 nie uzasadnia osobnych fitów ani post-hoc wyboru per liga. ISO vs T poprawa obu strat tylko W52 (2 mecze); W49 minimalnie lepiej LL, lecz Brier gorzej. 5 tygodni, CI95 null. Wnioskowanie wyłącznie opisowe, a nie potwierdzająca przewaga.

## 3. Dowody i reprodukcja
- [Kod nowego wariantu](../research/t16/kb3_isotonic.py), [runner FIT/EVAL](../research/t16/run_isotonic.py), [20 testów](../research/t16/test_kb3_isotonic.py). Lokalnie 20/20 nowych i 34/34 łącznie z Platt, wrong candidate pin rejected bez outputu. FIT i EVAL exit 0. PAV (ważony/monotoniczność/wiązy), p simplex, deterministyczność, zmiany kontraktu/drift, brak mutacji, odmowa małego N/braku klas/rozrzutu, clipping sprawdzone. Kod SHA256 bd418f6038d01c4d9a2a906acd54ba64f1f7b3ca01d5f9015a65096ab9f31757, runner 8932390c90e6debd246c31dadc92e9347fee8d0ac5a4a9b1fdb4ed01f8f1fc92.
- [Manifest ISO](../research/t16/evidence/isotonic-candidate.json) canonical SHA256 `a99afc70ae2839705cf885773cad3e0bdf18470bb5b5a7886ed0ac7040eef4b6`, blob c58a4c17ee470e4fc79882d8678f263e7b8d5866 utworzony przed EVAL; [raport](../research/t16/evidence/isotonic-diagnostic.json) canonical SHA256 `2400abf53872d997a2d7ca3c4ca3a05639bc4c48ca99753f3124e3747fe18233`, blob 0358959916e56d391c2563e40d69f594bd09b7b3. Parametry i checksum, bin counts, aggregate reliability, per league/ISO week; nie surowe prognozy i etykiety. Źródłowy [Platt manifest](../research/t16/evidence/candidate.json) SHA 973ce79b639cef7fc5a2a382234d285efb58cfe410659ba4311a23e54c71a687 oraz wcześniejszy [raport](../research/t16/evidence/diagnostic-report.json) SHA 5f52c2850d04052ef5487d43ebcc0e4ac74af4fbf2f451719442d6637725f270 odczytano z pinami. 
- Odtworzenie tylko na identycznej archiwalnej kopii SQLite (nie aktywny state), kod musi odpowiadać pinowi:
```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest research.t16.test_kb3_isotonic research.t16.test_kb3_platt -q
PYTHONDONTWRITEBYTECODE=1 python -m research.t16.run_isotonic fit /path/to/ledger.sqlite --output iso.local.json
PYTHONDONTWRITEBYTECODE=1 python -m research.t16.run_isotonic evaluate /path/to/ledger.sqlite --candidate iso.local.json --candidate-sha a99afc70ae2839705cf885773cad3e0bdf18470bb5b5a7886ed0ac7040eef4b6 --platt-candidate research/t16/evidence/candidate.json --platt-report research/t16/evidence/diagnostic-report.json --output iso-diagnostic.local.json
```
Outputy exclusive. Runtime może różnić się minimalnymi float, utrwalony pin jest źródłem prawdy; nie rerun w celu wyboru lepszego wyniku.

**Decyzja:** T16.3 rzeczywiście wykonany, mieszany wynik, NO-GO promocji tego konkretnego wariantu; izolowane dowody zachowane do ewentualnego dalszego badania, NIE uruchamiać nowego SHADOW na podstawie ECE. KEEP raw M0, T=.7 jako badawczy punkt odniesienia. Nie stroić ponownie binów/shrink ani wybrać indywidualnie lig na EVAL224. Następny T16.4: audyt rzeczywistej liczebności per liga i chronologicznie rozłącznych prób z istniejących źródeł; fit tylko po predefiniowanym kryterium/liczebności, fallback pooled, bez selekcji na już oglądanym EVAL; preferować częściowe współdzielenie jeżeli uzasadnione. T17 w kolejce. Formalne 15/29, Gate16/17 i P0/R13 bez zmian. Zero nowych sport API, OddsPapi, workflow dispatch, refitu Platt/T, produkcji i odczytu ENG TEST.
