# T16.7 — optymalizacja wag ensemble, 23.12.2026

**T16_7_TRAIN_ONLY_FIT_COMPLETE / CANDIDATE_NOT_APPROVED / NO_PROMOTION.** Faktyczny, jeden regularyzowany fit wag trzech wcześniej zamrożonych silników 1X2 na 85 wcześniejszych, dokładnie wspólnych meczach. Wagi M0/Elo/CatBoost no-xG = 13/60,20/60,27/60 (21.6667%,33.3333%,45%). Nie jest to fit bazowych modeli, nie jest historycznym freeze, nie jest nowym TEST. T16.8 może wykonać osobny diagnostic rescore na już widzianym strict160 z pinem niezmienionego kandydata. Ostateczne T16.9 wymaga rzeczywistych nowych freeze i settlement.

## 1. Reuse i zamrożenie procedury przed fit

Main start 04c175fdc38cd10afa14b9acf9bd8e8f59d5a320. T16.6 audyt i registry odczytano; przeszukanie drzewa oraz code search ensemble weights/fit_ensemble/learned weights/stacking nie wykazało równoważnego odbytego fitu w sprawdzonym zakresie (nie dowód globalnej nieobecności). #198 P3 already implements approved TRAIN-only manifest, weighted pool, prospective independent host proofs, own archive/settlement. Nie przepisywać mechanizmu i nie tworzyć approved P3 packet w T16.7. Reuse kodu T16.6 blob 8450dd68d898502053ce884d6b7f72bfbab750ae, T16.5 blob 4a6e21c49bb9fe3eb6e267dfa2e8f893e59fbeea, scorer 5ae07b0c4c8504423376171091e10950c8d3cba6. M0 i Elo dzielą param/feature lineage, różne funkcje, nie statystycznie niezależne. Nie mnożono wersji temperature.

**Pre-fit commit c6de17200685f85bfd89f5441cccf90c5b033134**, GitHub commit time 2026-12-23T18:48:56Z, na main przed odczytem indywidualnych etykiet T16.7 i uruchomieniem optymalizacji. Przypięto code blob a855cbfc84ecef9c98a3cf1ab7131287f7e9fad6, synthetic tests blob b8eb5e904efd32681fbb5cea818b807612009476, protocol blob 13f0e47901f3f3f9309a24b884b655d3553746ca (canonical SHA 170cdbdaeea0b5fcac2df77db6070bef3fbc33c46d8a580f0545feb76306896a) oraz metadata-only selection blob 258058cf6d29af7b0b7229170043366eaa1f3dab (canonical SHA f812be6aefab154db2d38da689f085e67984efa4ab13a431bf9ad5eee92d3ab9). Nie antydatować fitu na listopad: wyłącznie cutoff historycznej wiedzy; actual reconstruction 23.12. T16.6 160 i wcześniejsze wyniki KB3 były już znane, a więc nawet ten prefit pin przed nową optymalizacją nie czyni ich niezależnym TEST.

## 2. Chronologiczna próba, kontrola danych

T06 run 51227123509, artifact 17618653086; zachowany ZIP SHA256 f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01, SQLite SHA256 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da przed/po. Snapshot 23.12 02:22:48 UTC. Immutable SQLite mode=ro&immutable=1, query_only, integrity ok / FK empty. No source mutation. 503 M0/489 proof+settlement metadata, 307 exact triple; 97 earlier non-HOLD metadata; all strict224 (including exact common160) i original HOLDOUT50 wykluczone przed odczytem pojedynczych prawdopodobieństw i etykiet, fixture identities also disjoint. No ENG TEST.
- Granica dostępności wcześniejszych danych = review 2026-11-23T02:47:33.184434Z inclusive; pierwszy capture strict224 2026-11-23T18:29:13.138923Z, późniejszy o ponad 15 h. Capture, kickoff, observed/settled, parent audit i child audit muszą być <= granica. 85/97, 12 excluded observed/settled late, w tym 4 kickoff late; overlapping reason counts not summed. 11 rekordów kończy się dokładnie o czasie review: celowa inkluzja zgodna z kontrolą czasową metadata <=, wszystkie przed actual first strict capture. Pierwsze uruchomienie selekcji omyłkowo użyło exclusive < (74), odmowa PINNED_SELECTION_DRIFT przed odczytem TRAIN labels lub fit; poprawiono implementację inclusive wcześniej przyjętego cutoff i jawnie przypięto to w spec przed scoringiem. Nie zmieniano granicy po zobaczeniu wyników.
- 85 różnych, all 8 leagues: BEL12 ESP13 FRA9 GER10 ITA12 NED10 POL10 TUR9. 27 z FIT100 to wcześniejsze dozwolone TRAIN members, nie dodawane jako odrębne mecze. Classes 1/X/2=36/18/31; W45=74 (87.06%), W47=11. Bardzo skupiona próbka; brak formalnych CI. Robocze minima wybrane tu dla jednego exploratory pooled fit: >=80 łącznie, >=10/class, >=2 week blocks; nie warunek T16.4 per league ani GATE17, nie power analysis. Wszystkie spełnione, nie dopuszczają promocji. Nie deklarować reprezentatywności lig.
- Membership SHA 0a197799a149b90323942df7e8055c86afc5d21c6331e11e4e7906860ca64ab8, clock map SHA 67a01a31c8c978ea7ec29cd9d6a104883b32d32294300edd99c69099e5766190. Ponownie 85 exact M0 forecast/parent proof/settlement hashes, 170 original child forecast/proof hashes, exact version/parameter/fixture/cutoff and host/source validation by T16.6. Proof-settlement map SHA 4cbe18a9fc20c6e30d7614ff62e6b060ed48826fc1365d52a4fb5e05f27bd180. 85/85 distinct vectors each base pair, no independent reauthentication of original hosts beyond archived evidence. No raw fixtures/predictions posted.

## 3. Jeden rzeczywisty fit

p(label)=sum(w_e*p_e(label)); w in simplex, each >=3/60=5%, grid 1/60. Exhaustively enumerate 1378 legal integer triplets sum 60; objective mean natural LL + .1/2 * sum((w_e−1/3)^2). One symmetric fixed lambda/regime, tie-break objective then squared distance then lexicographic weights in (M0,Elo,Cat) order. No validation, per-league selector, lambda search, discarded runs or refit based on results. Equal grid feasible. Chosen 13/20/27 units; objective .9659709803318612 vs equal .9676188727227126; penalty .0013611111111111113; LL .9646098692207501. Candidate learned weights 21.6667%/33.3333%/45%. TRAIN720 prior unchanged. Values rounded below, full evidence exact.

| Model | N | LL | Brier sum3 | Top1 acc | ECE5 |
|---|---:|---:|---:|---:|---:|
| M0 |85|.98756970|.58726032|.55294118|.17556109|
| Elo-only |85|.97175492|.57711160|.55294118|.06376739|
| CatBoost no-xG |85|.96488919|.57030965|.60000000|.08635689|
| Equal3 |85|.96761887|.57369921|.56470588|.12723912|
| Learned3 |85|.96460987|.57165807|.57647059|.09352281|
| TRAIN720 prior |85|1.06337015|.64455792|.42352941|.01258170|

IN-SAMPLE only. Learned−equal LL −.00300900, Brier −.00204114, accuracy +1/85, ECE5 −.03371631. Learned−Cat LL −.00027932 (tiny, optimized on TRAIN), Brier +.00134842, accuracy −2/85, ECE5 +.00716592. No proof of better standalone. T16.6 metrics on 160 are a different set, not compare directly. Candidate not approved, not formal model winner. No reading strict160 labels in T16.7; T16.8 separately assesses exact same membership and all unchanged base/equal benchmarks, candidate pin frozen now; no retuning on diagnostic result. New prospective set still needed.

## 4. Reproducibility and next step

Candidate canonical SHA 0b174eebaea0fb63d583512b670aeba217961c2a30aebbf3688d6ed29c852c0e/file SHA 9c65c8ce882446e16d7568bbc5462e232ac57b97fc549f7c60b7b44d2d05a689; fit report canonical SHA d53ee4f75e7f77a529bd9ee7fd11155f4ca899d93cce05abefd00ea4bf07263b/file SHA b1653c4029728356c7b8fc66ce6ec4a11e73f5e0d772c37331f960c0e892318f. Code, selection, protocol + candidate and fit-report under research/t16_7. All byte-identical across duplicate selection+fit runs; wrong DB pin and selection pin rejected before output. 19/19 new unit tests plus 98/98 existing T16/T16.5/T16.6/Step17 scorer = 117/117 targeted offline tests, no full repo CI. Explicit no source mutation.

```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest research.t16_7.test_fit_learned_ensemble -q
PYTHONDONTWRITEBYTECODE=1 python -m research.t16_7.fit_learned_ensemble select ledger.sqlite --output selection.json
PYTHONDONTWRITEBYTECODE=1 python -m research.t16_7.fit_learned_ensemble fit ledger.sqlite \
 --selection selection.json --selection-sha f812be6aefab154db2d38da689f085e67984efa4ab13a431bf9ad5eee92d3ab9 \
 --candidate-output candidate.json --output fit-report.json
```

**T16.8 READY for one pinned diagnostic comparison on exact 160:** source candidate hash+protocol/selection/membership and train overlap recheck before opening allowed evaluation; re-use T16.6 proof checks; baseline M0/Elo/Cat/equal/prior must reproduce previous metrics, compare learned without refit; no fresh independent TEST claim, existing 5 weeks, incomplete coverage. T16.9 if justified, an approved prospective pinned manifest compatible with #198 and versions, actual pre-cutoff independent forecasts, new settled common cases, >=100 and >=7 blocks for formal Step17 with remaining GATE16/full-five/other conditions. Candidate is not P3 manifest (flags p3_approved_manifest/production_approved/future_frozen false). Do not deploy or dispatch workflow. Formal 15/29, GATE16/17 PENDING, full-five=0 in pinned archive; independent P0/R13 continuity not checked anew. No sport API/OddsPapi, workflow dispatch, base model training or changes, P0/R13 modifications/metrics, ENG TEST. T16.4 daily monitoring unchanged.
