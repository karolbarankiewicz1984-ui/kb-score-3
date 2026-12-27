# KB3 T15.5B — prerejestrowany benchmark żółtych kartek, POL

**27.12.2026 — CODE_READY / OFFLINE_TESTS_PASS / WAIT_OWNER_READ_ONLY_RUN.** Właściciel zlecił benchmark żółtych kartek z profilem sędziowskim i bez niego, zero nowych zapytań API dostawcy i zero zmian produkcyjnych. T15.4B COMPLETE od właściciela 23:26 CET, dokładne hashe poniżej. Nazwa T15.5B nie koliduje z wcześniejszym wykonanym krokiem (w rejestrze była tylko propozycja). Ten dokument zamraża protokół przed jakimkolwiek rzeczywistym fit/evaluation prywatnej bazy.

## Pytanie badawcze
Czy już dostępny historyczny native referee profile wnosi dodatkowy sygnał dla sumy żółtych kartek w meczu (suma home + away exact stat, bez rekonstrukcji braków) w kontrolowanym porównaniu tej samej bazy zespołowej?

Nie badamy kursów, zakładów, ROI, czerwonych kartek, fauli, alternatywnych dystrybucji lub kombinacji zmiennych. Brak PIT i niezależnego holdoutu; wcześniejsze NO-GO fouls, T15.5/6 oraz T15.7/8 bez zmian.

## Zamrożony snapshot i weryfikacja

Jedna transakcja SQLite mode=ro/query_only. T15.4B pełne anchor/receipt/history/inventory check, 8 reviewed exclusions, T15.3L complete, 607 późnych ID, oba stare SHA T15.4, recompute odczytowy i nowe SHA. Dodatkowo home/away native team ID i exact side splits (all + obie połowy) z tego samego przypiętego receipt stats i sumą identyczną z etykietą. Zero imputacji. Wszelkie niezgodności zatrzymują pracę.

SHA256 wg terminala właściciela T15.4B:
- EVENT_PROXY `10d9675a477345f3441191c786b64a84e3e4ddf5689196c94c73cd43efa8a7b8`
- OBSERVED_HISTORY `675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca`
- TARGET_IDENTITY `ded7e3f297d012f57b1496293e4c29abea272fc95d89edd258fe058f0d0506b2`
- TARGET_LABEL `f72d8480fa74deb4a13892484b78cdf43c5c048636c3f2b1da57845fe9450c36`

918 history fixtures 2023/24–2025/26, 306 targets 2025/26, 303 exact yellow labels.

| Split | Targets | Labels same paired | Joint>=2|>=5|>=10|>=20|
|---|---:|---:|---:|---:|---:|---:|
|DEV|184|183|178|173|167|163|
|VALID_DIAGNOSTIC|61|61|59|59|57|57|
|RESERVE_DIAGNOSTIC|61|59|59|56|56|56|
|TOTAL|306|303|296|288|280|276|

EVENT_PROXY only: cutoff kickoff−90 minutes, maturity kickoff+180 minutes; use all previously matured event-time exact history, no target/future/simultaneous data; retrospective assignment (not certified). OBSERVED_HISTORY verified zero history, no fit. Features for ALL 306 targets before attaching available label; matched pair on all 303 labels. No changes to target order or splits. Missing ref or fewer than two earlier exact yellow matches => exact equality baseline/candidate for that target.

## Model preregistration — no hyperparameter search

Use the existing pinned T15.5 pure team-base, fit, predict and metrics routines, without editing T15.5. Identical Poisson likelihood assumption for both models (potential misspecification/overdispersion must be considered separately, not selected on diagnostic results).
- Team-context baseline from pooled earlier exact home/away counts (cards received/conceded by both sides), shrink each team-side/opponent mean toward league half-mean with TEAM_K=10. Combine both teams symmetrically, floor 0.1. League prior includes eligible rows without referee ID.
- Shared scale = sum matured DEV outcomes / sum DEV base means. Candidate shares that exact baseline scale; z = log(max(0.1, referee shrunk mean)/max(0.1, league mean)), REF_K=10, MIN_REF=2, z=0 on missing/low support. Candidate mean = shared baseline mean × exp(beta*z). Fit only one pooled beta with ridge=10 and bound [-2,+2], deterministic bisection. No per-ID fitted parameters.
- Fit on paired DEV labels whose kickoff+180 min <= earliest VALID target kickoff−90 min. At least 100 mature DEV labels and at least 80 active referee profiles (also inherited lower guard). Fixed parameters for VALID and RESERVE. Later rolling input history may include earlier matured event-time validation outcomes as sequential features, not as fitting labels; this is retrospective and NOT a true point-in-time proof or independent validation.
- Metric primary paired Poisson NLL on all paired rows per split; MAE, RMSE, observed/predicted mean; report subsets N>=2/5/10/20 descriptively (no post hoc subset selection). Fixed half-integer lines 3.5, 4.5, 5.5 chosen ex ante for probability diagnostics, not actual bookmaker odds. Brier and LogLoss on VALID/RESERVE; report actual rate, mean predicted probability, scores on identical pairs. No calibrating probabilities by VALID/RESERVE.
- Descriptive rule (not promotion): candidate NLL strictly lower and MAE non-worse on ALL paired rows in BOTH VALID and RESERVE (EPS 1e-12); if both, `CONSISTENT_DESCRIPTIVE_SIGNAL_FOR_UNCERTAINTY`, otherwise `NO_CONSISTENT_DESCRIPTIVE_SIGNAL`. No multiplicity-adjusted inference or independence claims. Formal uncertainty, calibration and genuinely forward comparison separate even upon positive signal. No certified prematch assignment, no deployment.
- Report actual matrix SHA256, fit params SHA256 and paired-predictions SHA256 for later exact replay. Only aggregates/digests, no export of private rows or profile IDs, no persistent models. Expect owner `T15_5B_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE` or STOP; do not mark COMPLETE without actual receipt.

## Audyt przygotowania

- 327/327 regression and focused synthetic tests (64.295 s). 22 new tests (2.913 s), isolated pinned layout 22/22 (3.443 s). Bash syntax OK; 42/42 GitHub pins and runner blob verified. No provider calls, private writes, actual private data fit, production changes, or PIT certification from preparation.
- All research/test/docs commits [skip ci]; no changed production code.
- Owner runner performs tests then the purely in-memory benchmark, no provider calls, no private writes, no persistent training artifact and no production changes; GitHub content API downloads pinned code only.

## Komenda UserLAnd

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=2c26da38d0e4baf4bcd4a7f7085310b82b69843e
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_5b_pol_yellow_referee_benchmark.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_5b_pol_yellow_referee_benchmark.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = \
    "104694495ab95b4b044c39f303146d12c7223876"
  bash "$f" "$ref"
)
```

Przesłać pełny output scores/markets/SHA/status (w razie potrzeby 2 ekrany). Nie obchodzić STOP lub zmieniać zabezpieczeń. Kolejny krok zależy od rzeczywistych wyników, nie od samego pokrycia.

## Odbiór rzeczywistego benchmarku właściciela — 27.12.2026 23:36 CET

**COMPLETE / OWNER_RETROSPECTIVE_DIAGNOSTIC_PASS / CONSISTENT_DESCRIPTIVE_SIGNAL_FOR_UNCERTAINTY.** Zrzut z UserLAnd: 22/22 tests OK (28.783 s), scope POL YELLOW_CARDS EVENT_PROXY RETROSPECTIVE_ONLY; T15.4B both feature/identity/label SHA verified True. Konfiguracja TEAM_K10 REF_K10 MIN_REF2 RIDGE10 beta bound2 floor0.1. Mature DEV minimum100/active80, actual 182 labels, 177 active, 162 REF_GE20, 1 DEV maturity excluded; cutoff 2026-02-15T12:15:00+00:00. Shared scale 1.00864305, REF_BETA 0.60061604, boundary False. 303 paired labels, base/ref same rows True. OBSERVED_HISTORY fit False, prematch cert0, DEV in-sample, VALID/RESERVE diagnostic not independent holdout; no provider calls/private writes/production changes/PIT certification True. Status `RETROSPECTIVE_DIAGNOSTIC_COMPLETE`. Odbiór na podstawie terminala właściciela, nie bezpośrednio prywatnej bazy.

### ALL paired scores (terminal, 5 decimals)

|Split|N|OBS|MAE_B|MAE_R|RMSE_B|RMSE_R|NLL_B|NLL_R|MEAN_B|MEAN_R|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|DEV|183|4.25683|1.82438|1.77263|2.21719|2.14843|2.20286|2.16921|4.22614|4.25138|
|VALID|61|3.72131|1.84919|1.81293|2.25444|2.25537|2.22054|2.21752|4.20197|4.24452|
|RESERVE|59|4.03390|1.70219|1.68282|2.08051|1.99980|2.15198|2.11240|4.16803|4.17963|

VALID MAE 1.96% i NLL 0.14% lepsze, RMSE minimalnie gorszy 0.04%; RESERVE MAE 1.14%, NLL 1.84%, RMSE 3.88% lepsze. Średnie predykcji obu wariantów powyżej empirii w VALID i RESERVE: VALID bias B +0.48066 vs R +0.52321, RESERVE B +0.13413 vs R +0.14573; nie uznawać poziomu kalibracji za potwierdzony. DEV in-sample nie jest dowodem generalizacji.

### Markets (terminal; fixed theoretical lines, not bookmaker quotes)

|Split|Line|N|Actual|P_B|P_R|Brier_B|Brier_R|LogLoss_B|LogLoss_R|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|VALID|3.5|61|0.49180|0.60390|0.60921|0.26695|0.26113|0.72796|0.71799|
|VALID|4.5|61|0.29508|0.41038|0.41791|0.22147|0.21925|0.63532|0.63029|
|VALID|5.5|61|0.22951|0.24782|0.25590|0.17787|0.17468|0.54152|0.53257|
|RESERVE|3.5|59|0.57627|0.59739|0.59819|0.24497|0.23468|0.68335|0.66146|
|RESERVE|4.5|59|0.38983|0.40379|0.40578|0.22941|0.22688|0.65067|0.64506|
|RESERVE|5.5|59|0.27119|0.24246|0.24510|0.19429|0.18569|0.57526|0.55143|

Wszystkie 6 porównań Brier i wszystkie 6 LogLoss poprawione; nie są to niezależne testy, bo wspólne mecze i zagnieżdżone linie. Relative Brier improvement VALID 2.18/1.00/1.79%, RESERVE 4.20/1.10/4.43%; corresponding LogLoss 1.37/0.79/1.65% i 3.20/0.86/4.14%.

### Zamrożone SHA256 (odczyt z terminala)

- Matrix: `7570a0297843cc8fcb7d33f6dd7913ed2a5a817c54ea71520a31735955c621e7`
- Fit parameters: `d88acd5ec12b95e088aa9500b35c0033ded8b209dd54cda35a1115615676aeb1`
- Paired predictions: `3884d2c1ebc1408c7ece972fc2da53b39a7a9df1c4f9095d54e4b4a69f5df1f3`

Scale i beta wyświetlono z dokładnością 8 cyfr po przecinku; tych zaokrąglonych wartości nie należy traktować jako gwarantujących dokładną równość pełnego prediction SHA. Do exact replay odtworzyć deterministycznie pierwotny fit wyłącznie na identycznych dojrzałych DEV labels i weryfikować pełne matrix/fit/prediction SHA; żadnego nowego wyboru parametrów, dodatkowych danych ani dopasowania do diagnostycznych splitów. Jeśli SHA niezgodne, STOP i odrębna diagnostyka (nie dopasowywać wyników). 

### Decyzja

Benchmark complete i przeszedł prerejestrowaną regułę opisową, **nie GO do produkcji**. T15.6B (robocza nazwa, po sprawdzeniu kolizji): paired uncertainty on VALID/RESERVE, wcześniej zamrozić metodę UTC ISO-week cluster bootstrap 20 000 reps (minimum 7 weeks/50 matches per split, własne stałe seeds), delta R−B, 95% exploracyjne intervals, leave-one-week-out, weekly sign; RMSE poprawnie z pooled squared losses. Verify actual hashes and printed scores/market tables; zachować 303 pary / 61 i 59 diagnostycznych. Bez nowych provider HTTP, prywatnych zapisów, zmian modeli produkcyjnych czy nowych wyborów parametrów, nie deklarować independent holdout/PIT ani wnioskować profitability. T15.5/T15.6 fouls NO-GO pozostaje, T15.7/8 bez zmian. Czerwone kartki osobno po zamknięciu yellow uncertainty, a prawdziwy forward wciąż konieczny.
