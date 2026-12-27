# T15.4 — POL native chronological rolling referee profiles (26.12.2026)

Status: REAL OWNER READ-ONLY PROFILE FEASIBILITY COMPLETE / NO PIT CERTIFICATION.
T15.3D completed and independently audited by owner, 286 attempts consumed; never rerun its executor.
T15.4 is preparation, no new sports API calls, no training or production changes.

## Frozen design before private audit
* 918 previously verified source-native POL fixtures from 2023/24–2025/26 as history; all 306 finished 2025/26 targets, including the missing native referee, not selected by label or current match statistics. Exact D plan/marker, receipt identities/raw SHA, reviewed exclusions and owner inventory counts must match; no names/list-only identity substitutions. Each prior field requires verified regulation All = H1 + H2 for both sides. Totals are home + away.
* At target kickoff minus 90 min use only strictly earlier matches with kickoff + 180 min <= cutoff (fixed maturity proxy, not actual observed final-whistle time). Exclude current, same-kickoff and future matches. Per-field cumulative mean and N, last five/ten **available exact** matches for same native referee (null if insufficient), league mean and N from all prior exact stats regardless of referee coverage, smoothed mean (sum + 10 * league mean)/(N + 10) and delta. K=10 fixed a priori, no optimization. With no referee support use league fallback and mark it; absent prior stays null, true zero is not missing. Flags for missing identity and N<5. No target values/label availability in target feature generation or split.
* Two distinct diagnostic modes: EVENT_PROXY (retrospective event-time maturity, original publication not proven) and OBSERVED_HISTORY (also requires explicit observed UTC AND accepted recorded UTC before cutoff; unknown legacy clock is excluded; ref history requires both stats and referee detail clocks, league prior only stats). **Both** use retrospective target identity, not proven prematch assignment. Neither is certified PIT. Prematch assignment certified = 0. No true holdout/evidence of predictive improvement claimed.
* Outcome-independent chronological 60/20/20 target fixture rank partition (DEV, VALID_DIAGNOSTIC, RESERVE_DIAGNOSTIC), keep entire same-kickoff blocks in preceding partition. Disjoint identifiers, actual sizes measured on owner device. Not independent held-out season; earlier experiments exposed 2025/26. Separate support diagnostics for each field/mode/partition: total targets, exact target label present, league prior, missing referee, zero referee history, prior >=2/5/10 and joint prior + exact target label. Canonical feature matrix digests without labels; raw rows remain in memory. No observed score/fit, no tuning, no promotion. T15.5 only after reviewed support, no production integration until PIT and benchmark gates.
* SQLite mode=ro/query_only + BEGIN snapshot, no private writes or key access, no sports provider transport. No future target outcomes used in features; historical assignment/publication limitation explicit. Guard changes, retry, ENG TEST/HOLDOUT50, P0/R13 and formal gates out of scope. GitHub only fetch of pinned code and tests.

## Verified offline
17 new tests, 116 total passed locally; tests check current/same-kickoff/future mutation, maturity boundary, late/unknown observation, independent field missingness, missing ID fallback, rolling windows, exact zero, digest/partition stability, joint support and smoothing. bash -n and 35 dependency blob pins locally pass; new remote blobs verified at ref `13e9f164e0427f574d6f4a7f1d21a98b49dea0d1`. No real private database accessed here.

Runner `research/t15/run_t15_4_pol_rolling_profiles.sh` blob `fba0d42f17594db2b86127f01c02aa8d1f75af35`. UserLAnd: fetch runner at exact ref, verify git hash-object, execute with that exact ref only. Expect `T15_4_STATUS READ_ONLY_PROFILE_FEASIBILITY_COMPLETE` and `T15_4_NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_TRAINING_NO_PIT_CERTIFICATION True`; actual aggregate support SHA and split diagnostics pending owner screenshot. Rerunning read-only audit after interrupted GitHub download is safe; never rerun T15.3D executor.

## 27.12.2026 05:41 CET — real owner read-only audit COMPLETE

Evidence: owner UserLAnd screenshot, runner ref `13e9f164e0427f574d6f4a7f1d21a98b49dea0d1`, blob `fba0d42f17594db2b86127f01c02aa8d1f75af35`. Assistant read aggregate result from screenshot, not private DB. 116/116 tests OK in 181.180s; ResourceWarning from synthetic test SQLite connection is not a real DB error. Prior T15.3D complete verified. Scope POL source native season 2025/26 targets, 918 history fixtures, 306 targets, splits 184/61/61, K=10, cutoff 90 min, maturity 180 min. Not independent holdout.

Feature digests (as displayed):
* EVENT_PROXY: `ca29e4050f1949654046a08456ff313c3cea2c153bd5cfb904d1fa0900957ddd`
* OBSERVED_HISTORY: `675b811a67cd01cb859dad0b66b8669f0032639209235153b51f2f7b1b3303ca`

EVENT_PROXY scores are coverage, NOT predictive performance. Columns: TARGETS LABEL LEAGUE MISSING_REF ZERO N2 N5 N10 JOINT2 JOINT5 JOINT10 JOINT_LEAGUE.

```
TOTAL fouls       306 225 306 1 87 191 127 53 183 127 53 225
TOTAL yellow_cards 306 303 306 1 23 262 201 125 260 200 125 303
TOTAL red_cards   306 306 306 1 22 263 203 126 263 203 126 306
DEV fouls          184 103 184 1 86 72 22 1 64 22 1 103
DEV yellow_cards   184 183 184 1 22 143 92 29 143 92 29 183
DEV red_cards      184 184 184 1 21 144 93 30 144 93 30 184
VALID_DIAGNOSTIC fouls        61 61 61 0 1 58 49 13 58 49 13 61
VALID_DIAGNOSTIC yellow_cards 61 61 61 0 1 58 53 46 58 53 46 61
VALID_DIAGNOSTIC red_cards    61 61 61 0 1 58 53 46 58 53 46 61
RESERVE_DIAGNOSTIC fouls        61 61 61 0 0 61 56 39 61 56 39 61
RESERVE_DIAGNOSTIC yellow_cards 61 59 61 0 0 61 56 50 59 55 50 59
RESERVE_DIAGNOSTIC red_cards    61 61 61 0 0 61 57 50 61 57 50 61
```

OBSERVED_HISTORY: no league prior, no referee support or joint support in any field/split; ZERO=306 total each field (184/61/61 by split), target labels and missing-ref identical to EVENT_PROXY. Explicit observed/recorded clocks do not establish historical availability before target cutoff. Both modes use retrospective assignment. Prematch assignment certified 0. Status `READ_ONLY_PROFILE_FEASIBILITY_COMPLETE`, `NO_PROVIDER_CALLS_NO_PRIVATE_WRITES_NO_TRAINING_NO_PIT_CERTIFICATION True`.

**T15.4 closed.** T15.5 recommendation only: allow an isolated exploratory retrospective fouls experiment (not a production model, not PIT, not independent holdout), with identical baseline/candidate target rows and frozen chronology. DEV exact labels 103, joint N>=2 64, N>=5 22, N>=10 only 1, so do not fit individual referee parameters or tune many hyperparameters. Consider one fixed/shrunk pooled referee effect and league fallback; baseline comparability/metrics and no-leak checks must be frozen before fit. VALID/RESERVE 61/61 each (joint N>=5 49/56). Reserve is retrospective diagnostic only; no threshold tuning on it. If gates fail, report insufficiency/no-go. No observed-history fit, no promotion, no new sport API needed for this first offline diagnostic. Consider additional genuinely exact support only after measurement, not indiscriminate detail calls for old seasons. Prospective prematch snapshots needed for T15.7, separate authorized work. P0/R13, production, ENG TEST/HOLDOUT50, formal gates and budgets unchanged; no T15.5 executed in this update.
