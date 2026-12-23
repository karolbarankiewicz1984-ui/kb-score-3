# T16.2 — konkretny eksperyment Platt 1X2, 23.12.2026
**T16_2_PLATT_REAL_FIT_AND_DIAGNOSTIC_COMPLETE / NO_GO_THIS_VARIANT / KEEP_INCUMBENT.** Właściciel polecił rozpocząć Platt. Nowe pytanie: czy jeden ustalony z góry wariant sigmoid/Platt poprawia 1X2 względem M0 i zachowanego T=.7 na ściśle tej samej próbie. W przejrzanym main search Platt, fit_platt, sigmoid_calibration, IsotonicRegression i historii commitów „Platt” nie odnaleziono wcześniejszego fitu; Step14 M1R doc wyraźnie mówił o diagnostyce, bez Platt/Isotonic na VALIDATION. Nie oznacza globalnego dowodu braku w każdym archiwalnym eksperymencie.

## Metoda i zakres ustalone przed nowym wynikiem
- Izolowane `research/t16/kb3_platt.py`, 1X2 pooled 8 lig model M0_ELO_POISSON_RESEARCH_720TRAIN_V1 (EARLY, 90 min). Platt OVR: dla każdej klasy u=logit(p_c), s_c=sigmoid(a_c*u+b_c), końcowe p'_c=s_c/sum(s). Trzy binarne sigmoid z klasycznym wygładzeniem targetów (pos+1)/(pos+2), 1/(neg+2); dodano z góry stałe ridge=.001 wokół (1,0) do średniego binary NLL, clipping epsilon=1e-12; Newton + backtracking, max grad <1e-10, wymóg a>0, min 10 pozytywów i negatywów na klasę, min 100 wierszy. Jest to **regularyzowany wieloklasowy wariant OVR Platta**, nie jedyny możliwy Platt. Renormalizacja zapewnia simplex, nie gwarantuje kalibracji klas. Bez siatki hiperparametrów, fitów ligowych czy selekcji na ocenie.
- Reuse istniejących dokładnie FIT100 i T=.7, historyczne dopasowanie źródłowe 08.11.2026 01:28:23.555622 UTC. Oryginalny HOLDOUT50 wyłączono z treningu i scoringu Platta; odczytano jedynie istniejący manifest do weryfikacji pinów i wykluczenia członków. TEST ENG nietknięty. Brak nowych prognoz/freeze; to rekonstruowane dopasowanie wykonane 23.12, NIE fit zamrożony w listopadzie. Pole daty w manifeście oznacza datę tego eksperymentu, nie zewnętrzny dowód freeze.
- Diagnostyka z góry określona: T05 strict 224, tylko prognozy i kickoff po 23.11 02:47:33.184434 UTC, poza FIT100 i HOLDOUT50; all exact stored proofs and results through 23.12 02:22:48.199790 UTC. Zero fit/eval overlap i holdout50/eval overlap. Te mecze były oglądane w T05/T06 i częściowo późniejszych rejestrach; bez użycia ich w tym fit, ale **nie jest to nowa niezależna próba potwierdzająca**. Ochrona: osobne komendy FIT i EVAL, canonical candidate hash zapisany po fit przed odczytem etykiet EVAL; pin wyeksportowany jako Git blob przed uruchomieniem EVAL. Nie retunować po wyniku.
- Snapshot T06 artifact 17618653086, ZIP SHA256 f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01; SQLite SHA256 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da przed/po identyczny. Odczyt immutable, query_only, integrity=ok, foreign_keys=empty. Pinned T05 FIT body SHA cb9f836130bd08241f9aa41c06438278d72320df0e6be55ea8eb570c77fee6c2; HOLDOUT body SHA 1848541813f14d0c8bf1064d61c37f3d01ae9af6c7cf0b6402e39a4c11544e55. FIT IDs SHA 366871fda1856ad29ae8465a0752d167781c905237493f6de3f7c9bbfd3445a7; exact proof+settlement map SHA a2ed0c3ff4c8d95935588058f003a9b46ca8cf3f0e973edadc340f1e42075d0e. EVAL IDs SHA fa1710dbc7136295630b55c40385274608893ed7f3dd08b2bfca39a95f1f360e; proof+settlement SHA ca083d2323de001cdc98baea10960eeac7e176c65b228b98e87aaeb5d7834979. Forecast identity canonical hash, param pins, host/kickoff/capture/settle clock, score/outcome i scope zgodne. Stored attestations replay, nie nowe zewnętrzne poświadczenie hosta.

## Wynik realny
FIT100 (1=53, X=16, 2=31), konwergencja 4 iteracje na klasę. Parametry:
| Klasa | a | b |
|---|---:|---:|
| 1 | 1.8735816390 | .6780031494 |
| X | 1.9582171208 | .6786702951 |
| 2 | 2.3350080966 | .6974689518 |

| Próba | N | Wersja | Brier sum3 | LL | ECE top1 10 bins | Trafność |
|---|---:|---|---:|---:|---:|---:|
| FIT in sample | 100 | M0 | .5735652511 | .9657017645 | .1574992187 | .57 |
| FIT in sample | 100 | T=.7 | .5536847148 | .9369887166 | .0669562159 | .57 |
| FIT in sample | 100 | Platt | .5441908332 | .9228565794 | .0605279029 | .59 |
| Reused diagnostic | 224 | M0 | .6071831240 | 1.0152130827 | .0530759881 | 113/224 |
| Reused diagnostic | 224 | T=.7 | .6037468965 | 1.0113656058 | .0371056897 | 113/224 |
| Reused diagnostic | 224 | Platt | .6171966219 | 1.0316730276 | .0916013393 | 112/224 |

T05 baseline parity PASS; ECE to top1 10 bins (korekta omyłkowej etykiety ECE5 w raporcie T16). Platt pogorszył względem T Brier o .0134497255 i LL o .0203074218, ECE +.0544956496 (5.45 p.p.). Względem raw także gorszy Brier, LL, ECE, accuracy. Classwise ECE10 (1,X,2): raw .04596048/.00402968/.04891929, T .04040805/.04044515/.03715747, Platt .10715179/.07437446/.05049036. Osobna miara nie jest równoznaczna z top1 ECE. Coverage 224/224 tylko w locked replay; nie cała przyszła populacja. 5 tygodni ISO, formal CI95 null; brak kwalifikacji do niezależnego testu i promocji. Retrospektywne pogorszenie w praktyce uzasadnia odłożenie tego wariantu, nie dowodzi ogólnej szkodliwości metody.

| Liga | N | Δ Brier Platt−T | Δ LL Platt−T |
|---|---:|---:|---:|
| BEL | 21 | .02478942 | .03782778 |
| ESP | 37 | .00545341 | .00519128 |
| FRA | 20 | .02252143 | .03844168 |
| GER | 29 | .00785357 | .00738583 |
| ITA | 34 | .02344901 | .03976454 |
| NED | 27 | .01656741 | .02071819 |
| POL | 23 | .00488708 | .01087350 |
| TUR | 33 | .00773374 | .01266374 |

T lepsze obie straty w 8/8 lig. Platt pogorszył Brier w 5/5 bloków i LL w 4/5 (W48 minimalnie lepiej LL, Brier gorzej). Małe grupy i niewystarczające bloki, brak inferencji/statystycznej istotności. Nie dobierać teraz ridge, nowych metod normalizacji lub osobnych lig po obejrzanym EVAL224.

## Trwałe dowody i reprodukcja
- [Kod Platt](../research/t16/kb3_platt.py), [runner FIT/EVAL](../research/t16/run_platt.py), [14 testów](../research/t16/test_kb3_platt.py) — izolowane, bez integracji produkcyjnej. Kod SHA256 8a0f8b8db6f5ee42e083722422aa7951656d1efba77e904563633512366a92f0; runner 0ca27589a2987d09087ef6df6d221e6293d5c0921b05d16c25db95703f07426a. Współdzielony dotychczasowy scorer blob 1f0bc3416f68fead9f3d9813b9e8abfca926501e.
- [Manifest kandydata](../research/t16/evidence/candidate.json) canonical SHA256 `973ce79b639cef7fc5a2a382234d285efb58cfe410659ba4311a23e54c71a687`, blob dd1226a53055ca7e82b909c8c137fe2da4a54835, wygenerowany przed EVAL. [Raport JSON](../research/t16/evidence/diagnostic-report.json) canonical SHA256 `5f52c2850d04052ef5487d43ebcc0e4ac74af4fbf2f451719442d6637725f270`, blob a77cdb7ccd8a7761bb0aa68ca9efe6eaa1980681. Raport zawiera wyłącznie agregaty, piny i reliability, nie surowe prognozy/etykiety. Lokalnie 14/14 unittest OK, wrong candidate pin rejected bez outputu. FIT i EVAL obu exit code 0.
- Reprodukcja lokalna w katalogu repo po przygotowaniu **dokładnie** przypiętej kopii SQLite (nie aktywna baza):
```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest research.t16.test_kb3_platt -v
PYTHONDONTWRITEBYTECODE=1 python -m research.t16.run_platt fit /path/to/ledger.sqlite --output candidate.local.json
PYTHONDONTWRITEBYTECODE=1 python -m research.t16.run_platt evaluate /path/to/ledger.sqlite --candidate candidate.local.json --candidate-sha 973ce79b639cef7fc5a2a382234d285efb58cfe410659ba4311a23e54c71a687 --output diagnostic.local.json
```
Outputy exclusive (nie nadpisują oryginału), zero dodatkowych GET, sport API, workflow dispatch, source writes. Replay innych runtime może dać minimalne różnice float, exact pin obowiązuje dla wyniku utrwalonego. Nie uruchamiać ponownie tylko w poszukiwaniu lepszego rezultatu.

**Decyzja:** T16.2 zakończony jako NO-GO konkretnego OVR Platt; nie dopasowywać kolejnych wariantów po tym wyniku. Nie promować ani nie modyfikować raw M0, istniejącego T=.7, P0/R13, budżetów, ENG TEST, formalnych 15/29 lub gate16/17. T16 pozostaje rozszerzonym torem: T16.3 (izotoniczna) jako osobne z góry określone badanie, najpierw sprawdzić liczebność/sens, silną regularyzację lub odmowę przy niewystarczającej próbie, zero strojenia pod EVAL224 i żadna nowa metoda na jego podstawie automatycznie nie awansuje; osobna przyszła potwierdzająca kohorta konieczna. T17 nie rozpoczęty.
