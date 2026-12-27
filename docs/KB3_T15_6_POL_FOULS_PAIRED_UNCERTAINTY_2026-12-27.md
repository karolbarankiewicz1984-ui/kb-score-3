# T15.6 — POL fouls paired weekly uncertainty (27.12.2026)

Status: REAL OWNER PAIRED RETROSPECTIVE DIAGNOSTIC COMPLETE / ALL 18 INTERVALS INCLUDE ZERO / PRODUCTION NO-GO.
Owner requested T15.6 after technically complete T15.5 with NO_CONSISTENT_DESCRIPTIVE_SIGNAL. This is post-result exploratory diagnostics, not the formal prospective confirmatory gate.

## Frozen protocol
* Reuse pinned T15.5 read-only SQLite snapshot (mode=ro, query_only, BEGIN) and all prior source-native marker/receipt/identity/period and T15.4 SHA checks. Recompute T15.5 feature matrix and require exact owner matrix SHA `62dbce0552a01aa802cd89842b24f2846d42eb7c430a794017304b2515ec46b8`. Identical 225 paired label rows 103/61/61, mature DEV 102/63 active/21 GE5, cutoff 2026-02-15T12:15:00+00:00. No new data, no actual market odds, no ENG TEST/HOLDOUT50.
* **No fit**: use owner-displayed frozen shared scale 1.05071875 and referee beta 0.43412456 (rounded to eight decimals in T15.5; original full precision not available here). Verify ALL scores (DEV/VALID/RESERVE) at 4 decimals and every VALID/RESERVE illustrative market score at 5 decimals against screenshot, tolerance half printed unit + 1e-6 to allow replay rounding; same 225 IDs and no consistent descriptive signal required. STOP on any drift. No coefficient or threshold tuning.
* Only VALID_DIAGNOSTIC and RESERVE_DIAGNOSTIC (61 exact pairs each, 122 total, never pool) in uncertainty; DEV only for integrity check. UTC ISO calendar weeks, complete nonempty paired match clusters within each split; report number of occupied weeks, max week N, range and any overlap of ISO weeks across splits (do not assume splits independent). Match-weighted paired deltas candidate minus baseline, negative better. Exact same rows per model, no post-result subgroup selection.
* Fixed **20,000** bootstrap repetitions per split, seeds 15601/15602 respectively, sample the same number of whole observed week clusters with replacement. Keep each block's actual match count, divide sums by total sampled matches. RMSE difference computed as difference of square-root mean squared errors, not mean of per-match RMSEs. Empirical percentile endpoints 2.5/97.5% with linear interpolation. Minimum **7 nonempty weeks and 50 pairs per split** chosen for this exploratory diagnostic, otherwise no intervals (NA); point deltas remain descriptive. Report weeks with negative/positive delta and min/max leave-one-week-out paired delta as sensitivity, NA if fewer than 2 clusters.
* Primary descriptive count metric Poisson NLL; MAE/RMSE and Brier/binary Log Loss at the exact preexisting fixed illustrative 19.5/24.5/29.5 thresholds are secondary. No actual line or profitability conclusion. Intervals not simultaneous or adjusted for multiple comparisons, cannot establish causal effect or statistical significance; small number of calendar clusters, repeated teams/referees, possible dependence across weeks and reused retrospective data limit inference. Even if interval excludes zero, no formal gate passage or model promotion. Preserve T15.5 failed descriptive gate, observed history support=0, pre-match assignment certified=0. T15.7 prospective snapshot/observed data and fresh paired test required before deployment.
* Only aggregate metrics and no private writes, key access, provider calls, refitting, production changes, scheduler changes, P0/R13, budgets or formal gate changes.

## Offline verification
23 new tests, 162/162 total passed. Checks: pairing, duplicate/mixed split refusal, week UTC grouping, matching T15.5 losses, unequal cluster weighting, repeated sampled clusters, RMSE transformation, deterministic seed/order, zero/improvement/harm, minimum week/sample guards, leave-one-week-out, score and matrix drift, replay with no call to fit. bash -n, 39 dependency blob pins, remote SHA verification. Actual private DB not accessed by assistant; realized intervals pending owner UserLAnd.
Runner ref `60fa8a2ce2f4780d7f5bb7503cf6bfcee1ee3ba9`, blob `b18204575320c6617509c34951998acdbb597b7e`. Code `d6392d395f86b9ceb5d9e5768c49fd22841ff09d`, tests `eb642545c05967da9b521c88710b3d912e19faae`. Expected `T15_6_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE` (or fail-closed STOP). `T15_6_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT` regardless of descriptive intervals. No T15.7 execution or new sport API in this step.

## 27.12.2026 08:40 CET — real owner paired retrospective diagnostic COMPLETE

Evidence: owner UserLAnd screenshot at runner ref `60fa8a2ce2f4780d7f5bb7503cf6bfcee1ee3ba9`, blob `b18204575320c6617509c34951998acdbb597b7e`. Assistant transcribed aggregate screenshot only, not private DB bytes. 162/162 tests OK (190.961 s); ResourceWarning from synthetic test SQLite, not proof of actual DB corruption. T15.5 matrix and rounded scores verified; fixed scale 1.05071875, beta 0.43412456, NO_REFIT True. UTC ISO week cluster bootstrap 20000 draws per split (40000 altogether), min 7 weeks/50 pairs, seeds 15601/15602. VALID N=61, weeks=8, max week N=11, range 2026-W07–W15; RESERVE N=61, weeks=7, max week N=11, range 2026-W15–W21; 1 shared ISO week. Both descriptive interval guards met.

Columns: metric, delta R-B, percentile lower, upper, week better, week worse, LOO min, LOO max.
```
VALID_DIAGNOSTIC
NLL           -0.020509 -0.047530  0.010659 5 3 -0.030892 -0.010924
MAE           -0.074935 -0.215157  0.100552 5 3 -0.141911 -0.033021
RMSE          -0.095077 -0.208395  0.056043 5 3 -0.134207 -0.053784
BRIER_19.5    -0.000126 -0.003166  0.002937 4 4 -0.000786  0.001345
BRIER_24.5    -0.001552 -0.011502  0.008394 4 4 -0.004879  0.002133
BRIER_29.5    -0.000054 -0.005427  0.007795 5 3 -0.002508  0.001934
LOGLOSS_19.5  -0.001930 -0.017221  0.013168 3 5 -0.005266  0.005463
LOGLOSS_24.5  -0.003572 -0.024575  0.017430 4 4 -0.010580  0.004129
LOGLOSS_29.5   0.001183 -0.012893  0.022531 5 3 -0.005145  0.005998
RESERVE_DIAGNOSTIC
NLL            0.000724 -0.023428  0.020816 3 4 -0.005725  0.009657
MAE            0.002004 -0.098200  0.141826 4 3 -0.063476  0.025105
RMSE           0.005346 -0.112450  0.110290 3 4 -0.023733  0.047687
BRIER_19.5     0.000879 -0.002986  0.004579 3 4 -0.000227  0.002298
BRIER_24.5    -0.003471 -0.011248  0.004775 4 3 -0.006436 -0.001514
BRIER_29.5     0.000864 -0.005243  0.006368 3 4 -0.001079  0.002986
LOGLOSS_19.5   0.011198 -0.011366  0.034820 3 4  0.003445  0.019529
LOGLOSS_24.5  -0.006778 -0.023231  0.010367 4 3 -0.012897 -0.002648
LOGLOSS_29.5   0.002144 -0.014024  0.016454 3 4 -0.002512  0.007624
```

All 18 exploratory percentile intervals include zero. VALID full primary NLL, MAE, RMSE point deltas and leave-one-week-out ranges are negative, but corresponding RESERVE intervals and LOO ranges span zero. Brier/LogLoss 24.5 reserve has negative LOO range, but interval includes zero and threshold selection based on reserve is prohibited. No proof of effect or proof of no effect. Intervals exploratory/not simultaneous; few clusters, repeated teams/referees, inter-week dependence and shared week; no independent holdout.

`T15_6_STATUS PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE`, `T15_6_T15_5_SIGNAL NO_CONSISTENT_DESCRIPTIVE_SIGNAL`, `T15_6_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT`, `T15_6_PREMATCH_ASSIGNMENT_CERTIFIED 0`, `T15_6_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_REFIT_NO_PRODUCTION_CHANGES True`. **T15.6 exploratory calculation closed, formal confirmatory gate NOT passed.** No new fit or tuning, no promotion, no new sport API. Recommend T15.7 design/verification of genuinely prospective native referee assignment snapshot before kickoff−90m, with recorded/observed clocks and later matured exact data. Need actual prospective evidence and adequate observed-history support before fresh benchmark; not certified by historical capture. Do not select reserve subgroup or threshold. P0/R13, production, ENG TEST/HOLDOUT50, budgets and formal gates untouched. No T15.7 execution in this update.
