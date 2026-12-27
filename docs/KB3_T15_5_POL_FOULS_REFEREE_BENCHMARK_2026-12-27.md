# T15.5 — isolated POL fouls referee benchmark (27.12.2026)

Status: REAL OWNER RETROSPECTIVE DIAGNOSTIC COMPLETE / NO CONSISTENT DESCRIPTIVE SIGNAL / NO PRODUCTION PROMOTION.
Owner requested T15.5 after completed T15.4. No new sport API, no production changes, no PIT or promotion.

## Frozen protocol before private fit
* T15.3D exact marker, prior/receipts/checkpoints, reviewed unresolved history, inventory in SQLite mode=ro/query_only + BEGIN. Recompute both T15.4 feature SHA against owner screenshot (EVENT_PROXY ca29e4050f1949654046a08456ff313c3cea2c153bd5cfb904d1fa0900957ddd; OBSERVED_HISTORY 675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca). Exact support 184/61/61 target split, labels 103/61/61, joint N>=2 64/58/61, >=5 22/49/56, >=10 1/13/39. Fail closed on drift. No fit on OBSERVED_HISTORY: zero support, no certified assignment. All 306 feature targets first; attach exact foul labels separately afterwards, no target substitution. Same match IDs for base and candidate; 225 paired label rows. Target 2025/26 retrospective only, not independent holdout; no access ENG TEST/HOLDOUT50.
* Historical match-level foul side totals require exact nonnegative integers home/away and All=H1+H2, source-native identity and accepted raw SHA; reuse T15.4 event proxy cutoff kickoff−90m and maturity kickoff+180m. No future/current/same-kickoff results. At each target date, past outcomes can update rolling features as a retrospective proxy (not contemporaneous receipts); model parameters remain frozen after DEV.
* Shared **stand-alone research baseline**, not a claim about the current production R11f model: earlier source-native team foul committed/conceded rates pooling home/away roles, shrink each toward half the earlier league total mean with fixed TEAM_K=10. Predict total as (home committed + away conceded + away committed + home conceded)/2, floor 0.1. Missing team support shrinks to league prior. Shared calibration scale = sum DEV y / sum DEV base; computed only from DEV label rows matured by earliest VALID target cutoff. Exclude boundary DEV rows that do not meet maturity. Predeclared small-sample guard: >=60 matured labels and >=25 with referee N>=2; otherwise STOP. DEV metrics diagnostic/in-sample (any excluded boundary rows not fit).
* Candidate: same baseline scale and rows, multiply mean by exp(beta * z), z = log(shrunk referee mean / earlier league mean) with each positive floor 0.1; T15.4 K=10. z=0 with fewer than 2 prior exact referee matches/missing ID, exactly baseline fallback. Single pooled beta, no per-referee fitting; deterministic convex Poisson NLL + 10*beta^2/2 (ridge toward zero), bounded [-2,2], 80 bisection steps. Signed beta allowed, no causal interpretation; chosen constants fixed without tuning. No validation/reserve outcome used for coefficient fit or threshold selection.
* Report MAE, RMSE, average Poisson NLL (incl. log factorial), predicted vs observed mean, all rows and predeclared N>=2/5 subsets on DEV/VALID/RESERVE; paired Brier and binary Log Loss for fixed illustrative O/U thresholds 19.5/24.5/29.5 on VALID/RESERVE (Poisson probabilities; no actual market line, odds or profitability claims). Report actual vs predicted event fractions. Count rows and feature SHA, calibrated scale/beta, maturity exclusions and boundary. No raw outcomes/IDs/forecasts persisted or emitted. Descriptive signal only if candidate NLL strictly lower and MAE nonworse on both full VALID and full RESERVE; otherwise NO_CONSISTENT_DESCRIPTIVE_SIGNAL. This does not constitute a statistical test or approval; T15.6 paired uncertainty and fresh genuine PIT evidence separate. No automatic retraining, tuning, deployment or stage progression.
* Unknown historical publishing times and retrospective target assignment are unresolved; prematch assignment certified 0. Production gates, P0/R13, budgets and ENG TEST/HOLDOUT50 unchanged.

## Offline verification
23 new tests, 139/139 total PASS, including team-side math, maturity/exclusion of current/same-kickoff/future, no label filtering of features, minimum referee support fallback, digest-drift fail-closed, fit only DEV, validation target outcome cannot change coefficient fit, both split descriptive rule and count/Brier/Log Loss metrics. bash -n, 37 dependency pins PASS, remote blobs verified.
Runner ref `ce5e164c7e272f4eef59f6da9f0642e6db9230b4`, blob `19d5ca86492e8e1052679e9d2932046d5910b914`. Model code `12c8e795a4161081a62631dc4ebf77c0f7f250b1`, test `36a18a072f09bc974b67ce7fd504f88215f4fe09`. Owner can run the exact pinned ref on UserLAnd; expect `T15_5_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE` or explicit fail-closed STOP. Need screenshot of fit, scores, markets, signal and status; private database not accessed by assistant, actual benchmark not run yet. All operations read-only on private data, fit in memory only. Do not rerun prior intake executors.

## 27.12.2026 07:25 CET — real owner result: retrospective diagnostic COMPLETE, no consistent signal

Owner screenshot at ref `ce5e164c7e272f4eef59f6da9f0642e6db9230b4`, runner blob `19d5ca86492e8e1052679e9d2932046d5910b914`. 139/139 tests OK in 177.452 s; ResourceWarning from synthetic test SQLite, not proof of actual corruption. Both T15.4 hashes verified, matrix SHA `62dbce0552a01aa802cd89842b24f2846d42eb7c430a794017304b2515ec46b8`. TEAM_K=10, REF_K=10, MIN_REF=2, RIDGE=10, BETA_BOUND=2 as frozen. DEV fit 102 (63 active, 21 >=5); 1 DEV maturity exclusion; fit cutoff 2026-02-15T12:15:00+00:00; shared scale 1.05071875, beta 0.43412456, not boundary. 225 paired labels, exact same rows. Fit in RAM only; no observed-history fit.

Scores as displayed (split, sample, N, OBS, MAE_B, MAE_R, RMSE_B, RMSE_R, NLL_B, NLL_R, MEAN_B, MEAN_R):
```
DEV ALL 103 24.6796 4.5327 4.4726 5.4603 5.3741 3.1362 3.1170 24.7329 24.7736
DEV GE2 64 25.1875 4.7648 4.6680 5.6904 5.5567 3.1974 3.1666 24.9723 25.0377
DEV GE5 22 25.8636 4.1176 4.0905 4.8337 4.8030 3.0157 3.0099 25.3844 25.6318
VALID_DIAGNOSTIC ALL 61 25.1803 4.7207 4.6458 5.7812 5.6861 3.1837 3.1632 26.2779 26.2200
VALID_DIAGNOSTIC GE2 58 25.0690 4.7479 4.6691 5.8239 5.7246 3.1929 3.1713 26.2939 26.2329
VALID_DIAGNOSTIC GE5 49 25.2041 4.8909 4.7956 5.9931 5.8876 3.2305 3.2070 26.3452 26.2514
RESERVE_DIAGNOSTIC ALL 61 25.1803 4.3089 4.3109 5.4346 5.4400 3.1039 3.1046 26.3496 26.4205
RESERVE_DIAGNOSTIC GE2 61 25.1803 4.3089 4.3109 5.4346 5.4400 3.1039 3.1046 26.3496 26.4205
RESERVE_DIAGNOSTIC GE5 56 24.9107 4.5220 4.5155 5.6066 5.6154 3.1370 3.1384 26.3288 26.3888
```

Markets (split, line, N, actual, p_base, p_ref, Brier_B, Brier_R, binary LogLoss_B, LogLoss_R):
```
VALID_DIAGNOSTIC 19.5 61 0.80328 0.90866 0.90530 0.15850 0.15838 0.49558 0.49365
VALID_DIAGNOSTIC 24.5 61 0.54098 0.62253 0.61712 0.22278 0.22123 0.63506 0.63149
VALID_DIAGNOSTIC 29.5 61 0.24590 0.26093 0.25850 0.17165 0.17160 0.52206 0.52324
RESERVE_DIAGNOSTIC 19.5 61 0.78689 0.90934 0.91121 0.18238 0.18326 0.59058 0.60178
RESERVE_DIAGNOSTIC 24.5 61 0.59016 0.62661 0.63145 0.22961 0.22614 0.65151 0.64473
RESERVE_DIAGNOSTIC 29.5 61 0.22951 0.26670 0.27140 0.16610 0.16697 0.50843 0.51057
```
Rates from rounded screenshot values: VALID full MAE −1.59%, RMSE −1.64%, NLL −0.64%; RESERVE full MAE +0.05%, RMSE +0.10%, NLL +0.02% (positive is worse). Both models overpredict mean on split validation/reserve; candidate does not reliably correct this. Some subgroups/thresholds improve while others worsen; do NOT select a threshold or support subgroup based on reserve outcome. Beta positive not causal evidence. No uncertainty intervals; no independent holdout; no proven absence of true referee effect.

`T15_5_SIGNAL NO_CONSISTENT_DESCRIPTIVE_SIGNAL`, `T15_5_STATUS RETROSPECTIVE_DIAGNOSTIC_COMPLETE`, `T15_5_OBSERVED_HISTORY_FIT False PREMATCH_ASSIGNMENT_CERTIFIED 0`, `T15_5_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_PRODUCTION_CHANGES_NO_PIT_CERTIFICATION True`. **T15.5 CLOSED technically; NO-GO for production or treating signal gate as passed.** No refit/retune, no extra detail requests, no automatic T15.6 gate pass. T15.6 can only be descriptive paired uncertainty on frozen retrospective predictions if separately requested, not confirmatory; genuine paired prospective benchmark requires valid pre-match assignment and observed history. Priority recommendation: prepare separate T15.7 prospective capture/verification design for official/native assignment snapshot <= kickoff−90m plus source timestamp, receipts and later matured outcomes, before a fresh chronological benchmark. No live collection or new provider calls authorized/executed in this update. Do not equate reference baseline with production R11f. P0/R13, production, ENG TEST/HOLDOUT50, budgets and formal gates untouched. Assistant transcribed aggregate screenshot evidence only, not private DB bytes.
