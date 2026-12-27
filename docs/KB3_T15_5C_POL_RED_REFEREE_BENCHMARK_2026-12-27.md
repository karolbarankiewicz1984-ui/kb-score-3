# KB3 T15.5C — native czerwone kartki POL, rare-event feasibility / paired benchmark

**27.12.2026 — CODE_READY / OFFLINE_TESTS_PASS / WAIT_OWNER_READ_ONLY_RUN.** Właściciel: „Rozpocznij T15.5C — benchmark czerwonych kartek z profilem sędziowskim i bez niego, uwzględniający rzadkość zdarzeń, bez nowych zapytań API i zmian produkcyjnych.” Prerejestracja przed rzeczywistym odczytem/fit. T15.6B COMPLETE, wynik yellow unstable/no-go; zamrozić yellow T15.5B/T15.6B, fouls T15.5/6 NO-GO, T15.7/8 bez zmian. T15.5C był tylko proponowany, bez poprzedniego wykonania.

## Pytanie i zakres

Czy ten sam team-context model w porównaniu paired z dodatkowym historycznym profilem sędziowskim poprawia prognozę co najmniej jednej natywnej czerwonej kartki w meczu i liczbę kartek? Liczymy wyłącznie exact provider-native red_cards home+away z sumą obu połówek, bez interpretacji definicji bukmachera, odtwarzania braków lub kursów. Zero jest prawidłową etykietą, nie brakująca wartość. Liczba 915 meczów z ref ID i red label w historii nie jest liczbą czerwonych kartek ani pozytywnych meczów.

## Snapshot oraz zamrożone dane

Jedna SQLite mode=ro/query_only history snapshot z niezmienionymi T15.4B/T15.5B anchor/inventory/receipt guards, 8 reviewed exclusions, T15.3L complete, 607 backfill IDs, old T15.4 two hashes and T15.4B exact four hashes, no backdating. Osobno exact red support; odczyt native team IDs i red sides z tego samego przypiętego stats receipt, exact All=first+second, paired side sums=labels, zero imputation. Nie uruchamiać executora ani yellow fit. SHA wg owner T15.4B:
- EVENT_PROXY `10d9675a477345f3441191c786b64a84e3e4ddf5689196c94c73cd43efa8a7b8`
- OBSERVED_HISTORY `675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca`
- TARGET_IDENTITY `ded7e3f297d012f57b1496293e4c29abea272fc95d89edd258fe058f0d0506b2`
- TARGET_LABEL `f72d8480fa74deb4a13892484b78cdf43c5c048636c3f2b1da57845fe9450c36`

918 history fixtures 2023/24–2025/26, target 306 2025/26, 306 exact labels, joint count table verified against T15.4B:

| Split |Targets|Labels|Joint>=2|>=5|>=10|>=20|
|---|---:|---:|---:|---:|---:|---:|
|DEV|184|184|179|175|168|164|
|VALID_DIAGNOSTIC|61|61|59|59|57|57|
|RESERVE_DIAGNOSTIC|61|61|61|58|58|58|
|TOTAL|306|306|299|292|283|279|

EVENT_PROXY only cutoff−90 min, maturity+180 min, rolling earlier events, no direct target/same kickoff/future labels. OBSERVED_HISTORY history support zero; no fit. Retrospective target assignment, no PIT or independent holdout. Construct all 306 features before attaching labels. Do not select on events, include all 306 pairs. Ref_n>=2 active if ID exists; missing/low support => exact equality baseline/ref.

## Fixed model + rare-event guard

- Same team home/away pooled context, committed/conceded red sides, shrink each toward league side mean TEAM_K10. Prior includes earlier eligible rows even if referee missing. RED-specific positive intensity floor **0.01** chosen ex ante (rather than 0.1 for fouls/yellow); no fit or selection of floor. REF_K10; z = log(max(floor, shrunk referee mean)/max(floor, league mean)); z=0 when inactive.
- Compare a shared Poisson baseline intensity scale = sum matured DEV outcomes / sum base means; candidate shares scale and multiplies mean by exp(beta*z); fit single pooled ridge10 beta bound ±2 using unchanged T15.5 pure fitter. No per-ref coefficients, multiple model search, or separate event model fitting. Poisson may misrepresent rare-event dispersion/zero inflation; diagnose probability and counts, not assume calibration.
- Mature DEV before earliest VALID target kickoff−90 min (DEV kickoff+180 min <= cutoff). Minimum 100 labels, 80 active, >=15 positive matches (red>=1) and >=15 negatives (red=0), >=10 active positives and >=10 active negatives. Output actual class counts before fit. If guard fails: **READ_ONLY_FEASIBILITY_COMPLETE_NO_FIT**, no fitted parameters/prediction digests, insufficient mature DEV signal. Never lower guard based on data.
- Primary P(red>=1), fixed theoretical line 0.5. Numerically stable Poisson -expm1(-mu). Secondary count NLL/MAE/RMSE and observed/predicted mean; all labels including zeros. Fixed line 1.5 (red>=2) is sparse exploratory only; suppress scoring when classes insufficient, report counts and SPARSE_DIAGNOSTIC_NOT_SCORED. LogLoss and Brier proper probability metrics, mean predicted vs empirical fraction; no accuracy-as-primary (majority zero would mislead) or invented odds.
- EVAL class adequate per split and per line iff >=5 event and >=5 non-event matches, >=3 active event and >=3 active non-event matches. On 0.5 report probability scores even with sparse class support, clearly flagged SPARSE_NO_GATE; no positive signal if either diagnostic split inadequate. 1.5 only scored if adequate in that split, never in decision rule. No post hoc selection or tuning.
- Primary predeclared descriptive rule: in BOTH VALID/RESERVE adequate class support and candidate LogLoss0.5 strictly better, Brier0.5 non-worse and count NLL non-worse (EPS1e-12), then `CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL_FOR_UNCERTAINTY`; else `INSUFFICIENT_DIAGNOSTIC_EVENT_SUPPORT` or `NO_CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL`. Regardless unconditional NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT. Later uncertainty, calibration and genuinely prospective independent evidence necessary; no automatic deployment.
- Same features/paired rows throughout (DEV in-sample, VALID/RESERVE diagnostic). Report full actual matrix SHA, fit parameter and paired prediction SHA if fit. Class table includes N, POS/NEG, ACTIVE/ACTIVE_POS/ACTIVE_NEG for both lines and mature DEV0.5. 0.5 scores and rare class counts, count metrics and status; no private rows/ref IDs exported. Owner output necessary for COMPLETE; STOP if integrity drift.

## Audyt przygotowania

- 376/376 full synthetic regression tests OK (61.369 s). 25 new tests (2.801 s), isolated pinned layout 25/25 (2.732 s). Test no fit for insufficient DEV events, full synthetic pipeline, exact red native sides, rare probability, temporal/missing/fallback, group support and signal, read-only snapshot, no promotion. Bash syntax pass, 44/44 GitHub pins and runner blob verified.
- No provider queries, private writes, actual private data fit, production/guard changes; research/tests/docs [skip ci] only. Runner downloads source from GitHub only and performs read-only local feasibility+conditional in-memory benchmark.

## Komenda UserLAnd

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=ca36691f715646e301495ca5091abe823badcd23
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_5c_pol_red_referee_benchmark.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_5c_pol_red_referee_benchmark.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = \
    "7873440ffaa30a342c030b122ee2144e544be0b7"
  bash "$f" "$ref"
)
```

Przesłać pełne tabele RARE_SUPPORT/SCORES/MARKETS (jeśli fit), SHA i STATUS. Nie obchodzić STOP lub zmieniać guardów.

## Odbiór rzeczywistego benchmarku właściciela — 28.12.2026 00:22 CET

**COMPLETE / OWNER_RETROSPECTIVE_DIAGNOSTIC_PASS / CONSISTENT_DESCRIPTIVE_RED_EVENT_SIGNAL_FOR_UNCERTAINTY.** Zrzut z UserLAnd: 25/25 tests OK (30.234 s), scope POL NATIVE_RED_CARDS EVENT_PROXY RETROSPECTIVE_ONLY, both T15.4B features/identity/label SHA verified True. Config TEAM_K10 REF_K10 MIN_REF2 RIDGE10 beta bound2 floor0.01; mature DEV minima 100/80/15/15/10/10 and eval class minima 5/5/3/3 confirmed. 306 paired labels, base/ref same rows. Fit eligible, mature DEV 183 labels/178 active/20 pos/163 neg/20 active pos/158 active neg; maturity excluded 1; cutoff 2026-02-15T12:15:00+00:00. Shared scale 0.69636083, beta 0.29655789, beta boundary False. OBSERVED_HISTORY fit False, prematch cert0, DEV in-sample, VALID/RESERVE diagnostic not independent holdout; no provider calls/private writes/production/PIT certification True. Status `RETROSPECTIVE_DIAGNOSTIC_COMPLETE`. Odbiór na podstawie terminala właściciela, nie bezpośrednio prywatnej bazy.

### Class support (actual native red events)

|Split|Line|N|POS|NEG|ACTIVE|ACTIVE_POS|ACTIVE_NEG|
|---|---:|---:|---:|---:|---:|---:|---:|
|DEV|0.5|184|20|164|179|20|159|
|DEV|1.5|184|2|182|179|2|177|
|VALID|0.5|61|10|51|59|10|49|
|VALID|1.5|61|0|61|59|0|59|
|RESERVE|0.5|61|13|48|61|13|48|
|RESERVE|1.5|61|0|61|61|0|61|
|MATURE_DEV|0.5|183|20|163|178|20|158|

43/306 (14.05%) matches with >=1 native red, 2/306 >=2 (both DEV); 45 total native red cards (22 DEV,10 VALID,13 RESERVE from means). 0.5 adequately supported by preregistered guard in both diagnostic splits; 1.5 SPARSE_DIAGNOSTIC_NOT_SCORED both (0 positive). Few actual positive diagnostic events (23 combined, not independent holdout).

### ALL paired count scores (5 decimals)

|Split|N|OBS|MAE_B|MAE_R|RMSE_B|RMSE_R|NLL_B|NLL_R|MEAN_B|MEAN_R|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|DEV|184|0.11957|0.21462|0.21353|0.35875|0.35685|0.38823|0.38278|0.12000|0.12004|
|VALID|61|0.16393|0.23704|0.23630|0.37247|0.37167|0.46651|0.46429|0.11113|0.11119|
|RESERVE|61|0.21311|0.28038|0.27768|0.42116|0.42009|0.58166|0.57993|0.11722|0.11508|

### Actual scored markets (theoretical line, not bookmaker quotes)

|Split|Line|N|Actual|P_B|P_R|Brier_B|Brier_R|LogLoss_B|LogLoss_R|Class support|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|VALID|0.5|61|0.16393|0.10496|0.10493|0.13948|0.13893|0.45691|0.45448|ADEQUATE|
|RESERVE|0.5|61|0.21311|0.11040|0.10842|0.17871|0.17797|0.56904|0.56716|ADEQUATE|

VALID relative MAE/RMSE/NLL improvements 0.31/0.21/0.48%, Brier/LL0.5 0.39/0.53%; RESERVE 0.96/0.25/0.30%, Brier/LL0.5 0.41/0.33%. Primary rule passes, modest descriptive effects; calibration-in-large underestimation VALID actual .16393 vs R .10493 (−5.90 percentage points), RESERVE .21311 vs R .10842 (−10.47 pp), B .10496/.11040 slightly less underestimation. Do not equate score improvement to well-calibrated probability, evidence of significance or profitability.

### Zamrożone SHA256 (odczyt terminala)

- Matrix: `4436f9ccb21e55b70bbca8a18a96ae961494f15991828b166c5c11b6633a145c`
- Fit parameters: `e9881e5e291d19641a80c34b65146dd9b707c252b58f2d4dd4120c90241793db`
- Paired predictions: `2f25ecb59d2aafa511ac58911736ba8eb219dbcfa2758e0cd3236cd61fce85a4`

### Decyzja

T15.5C COMPLETE and consistent descriptive signal; unconditional NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT remains. Proposed next T15.6C (name not earlier in registry): independent red rare-event uncertainty on EXACT replay of T15.5C original mature DEV fit (full digest match, 8-decimal display insufficient alone; no tuning/new model). Preregister block resampling UTC ISO calendar weeks 20k replicates, separate VALID/RESERVE, min7 weeks/50 pairs, also report per-week positive-event support, sensitivity of primary 0.5 LL, Brier and count NLL to exclusion of individual weeks; no line 1.5 inference (no diagnostic events); percentile intervals exploratory dependent and small sample. Preserve frozen red fit and yellow/fouls prior NO-GO, no provider calls or private writes, no promotion, no production changes; genuine prospective validation/assignment still required. Await explicit instruction before implementing next step.
