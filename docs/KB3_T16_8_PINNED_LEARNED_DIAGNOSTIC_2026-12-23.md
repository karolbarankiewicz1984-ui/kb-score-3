# KB3 T16.8 — pinned learned Ensemble retrospective diagnostic, 23.12.2026

**T16_8_PINNED_DIAGNOSTIC_COMPLETE / MIXED / NO_PROMOTION.** Real 1X2 evaluation on the already viewed strict160 from T16.6, fixed T16.7 weights 13/60,20/60,27/60. Improves equal-weight mix in proper losses; CatBoost no-xG remains pointwise better in both losses and accuracy. Learned ECE better than Cat but worse than equal; no claim of superiority or independence. No tuning, replacement, freeze, approval or model deployment.

## Preconditions and traceability

Main start/pinned candidate commit e828b626656615fd9033b81ed91b9b0e0257d344. Verified ancestor c6de17200685f85bfd89f5441cccf90c5b033134 (ahead 1, behind 0) pins protocol/selection before fit, candidate already committed prior to this rescore. T16.6/7 backlog and records checked, no equivalent T16.8 in main. Restored 25 exact Git blobs from pinned head. T06 run 51227123509, artifact 17618653086; ZIP SHA256 f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01; SQLite SHA256 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da before/after, archived as of 23.12 02:22:48 UTC. Immutable SQLite query_only, integrity ok, no FK failures. Source not modified. No private raw/row-level records exported.

Before EVAL rows: verified canonical hashes of candidate, protocol, selection, fit report and T16.6 evidence; metadata-only selection exactly matched T16.7 (85 TRAIN from 97 earlier non-HOLD, 12 excluded for late clocks; prior FIT100 overlap 27 allowed for T16.7 only). Verified chronology cutoff inclusive 2026-11-23T02:47:33.184434Z, first strict capture 2026-11-23T18:29:13.138923Z, no TRAIN/EVAL id or fixture intersection. T16.6 EVAL excludes original FIT100 and HOLDOUT50 before row reads; no TRAIN outcome reads here, no labels for other 64 strict cases or protected HOLDOUT50, no ENG TEST. TRAIN proof+settlement pin checked against the prior committed candidate/report, not reread TRAIN rows (no refit). Same 160 original M0 hashes, settlements, parent host proofs and 320 child forecast/proof hashes, actual native 90min results, exact clocks, versions and pins verified by existing T16.6 code. Candidate has no original prematch freeze/host proof, only retrospective inference on historical bases. M0/Elo base parameters shared, not independent samples.

- Canonical candidate: `0b174eebaea0fb63d583512b670aeba217961c2a30aebbf3688d6ed29c852c0e`
- Canonical equal-three: `e41a640b6ad1b4fa7e9f655585f86324f32356f274bc9eaea79291c2fc58245e`
- Canonical fit-report: `d53ee4f75e7f77a529bd9ee7fd11155f4ca899d93cce05abefd00ea4bf07263b`
- Canonical protocol: `170cdbdaeea0b5fcac2df77db6070bef3fbc33c46d8a580f0545feb76306896a`
- Canonical selection: `f812be6aefab154db2d38da689f085e67984efa4ab13a431bf9ad5eee92d3ab9`

- TRAIN membership: `0a197799a149b90323942df7e8055c86afc5d21c6331e11e4e7906860ca64ab8`; TRAIN proof+settlement: `4cbe18a9fc20c6e30d7614ff62e6b060ed48826fc1365d52a4fb5e05f27bd180`.
- EVAL membership: `9f36d33692e33f98a22fad1a107e24a2e5dc22d8b10c7aeafe7fb87c113e9466`; EVAL proof+settlement: `06ce2638d496dbf2fc9f1d50457b0ea03bde4c9bdc0c8ecf5ffedce170b8ceb4`.
- 160/224 common (71.43%); 64 missing. 67 home/39 draw/54 away; ISO week sizes 20/54/23/61/2.
- All five prior benchmarks reproduce exactly, globally, per league and week, also diversity/class counts, coverage and proof membership.

## Observed metrics — identical 160 fixtures

Brier=sum of squared errors across 3 classes, ECE=top1 confidence 5 bins only (not classwise calibration). Lower LL/Brier/ECE preferred; higher top1 accuracy preferred. No ranking by ECE alone.

| Method | n | Log Loss | Brier sum3 | Accuracy | ECE5 |
|---|---:|---:|---:|---:|---:|
| M0 Elo+Poisson | 160 | 1.02710057 | 0.61578962 | 50.000% | 0.04653796 |
| Elo | 160 | 1.02650598 | 0.61686249 | 50.000% | 0.02527679 |
| CatBoost no-xG | 160 | 1.00521259 | 0.59869224 | 53.125% | 0.05173273 |
| Equal 1/3 | 160 | 1.01101139 | 0.60481362 | 51.875% | 0.01970832 |
| Learned T16.7 | 160 | 1.00831077 | 0.60267645 | 51.875% | 0.02756847 |
| TRAIN720 class prior | 160 | 1.07583533 | 0.65178627 | 41.875% | 0.01736111 |

| Reference | Learned minus reference LL | Brier | Accuracy pp | ECE5 |
|---|---:|---:|---:|---:|
| M0 Elo+Poisson | -0.01878981 | -0.01311317 | +1.875 | -0.01896949 |
| Elo | -0.01819521 | -0.01418604 | +1.875 | +0.00229168 |
| CatBoost no-xG | +0.00309818 | +0.00398421 | -1.250 | -0.02416425 |
| Equal 1/3 | -0.00270063 | -0.00213717 | +0.000 | +0.00786015 |
| TRAIN720 class prior | -0.06752456 | -0.04910982 | +10.000 | +0.01020736 |

## League breakdown (exploratory)

| League | n | Learned LL | Brier | Acc | ΔLL vs Cat | ΔBrier vs Cat | ΔLL vs equal | ΔBrier vs equal |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BEL | 14 | 1.013199 | 0.607442 | 42.86% | +0.003160 | +0.006978 | -0.004780 | -0.003349 |
| ESP | 24 | 0.923365 | 0.542224 | 58.33% | +0.026463 | +0.024604 | -0.009400 | -0.007397 |
| FRA | 10 | 1.201338 | 0.729049 | 50.00% | -0.115683 | -0.062213 | +0.026376 | +0.014580 |
| GER | 20 | 0.911137 | 0.530884 | 65.00% | +0.023689 | +0.017691 | -0.006691 | -0.005367 |
| ITA | 24 | 1.095662 | 0.665615 | 41.67% | -0.001862 | +0.004287 | -0.000191 | -0.001124 |
| NED | 23 | 1.046609 | 0.627502 | 43.48% | -0.007806 | -0.003052 | +0.000754 | +0.000166 |
| POL | 17 | 0.965819 | 0.575020 | 52.94% | +0.001983 | -0.001226 | -0.002624 | -0.001463 |
| TUR | 28 | 0.998616 | 0.600709 | 57.14% | +0.024640 | +0.007348 | -0.008488 | -0.003856 |

Learned improves both proper losses vs equal in 6/8 leagues (FRA and NED worse); vs Cat in 2/8 (FRA, NED). No per-league reweighting, samples 10–28 too small. POL mixed vs Cat, ITA mixed.

| ISO week | n | Learned LL / Brier | Cat LL / Brier | Equal LL / Brier |
|---|---:|---:|---:|---:|
| 2026-W48 | 20 | 0.916377 / 0.535621 | 0.939602 / 0.540844 | 0.912914 / 0.534921 |
| 2026-W49 | 54 | 1.087643 / 0.656121 | 1.101675 / 0.667864 | 1.085506 / 0.654461 |
| 2026-W50 | 23 | 0.981023 / 0.591549 | 0.976812 / 0.587045 | 0.985169 / 0.594195 |
| 2026-W51 | 61 | 0.964783 / 0.573145 | 0.934544 / 0.551713 | 0.974479 / 0.579761 |
| 2026-W52 | 2 | 1.427065 / 0.858890 | 1.538840 / 0.876344 | 1.392079 / 0.849485 |

Learned beats equal in both losses in W50/W51, loses W48/W49/W52. 5 ISO weeks <7 Step17, CI95 unavailable for all paired references; W52 only 2 matches. No formal superiority or independent confirmation. Prior has lower top1 ECE than all because it predicts constant frequencies; that metric alone does not establish a good predictor. Accuracy 83/160 learned=equal; Cat 85/160, M0/Elo 80/160, prior 67/160. Learned −Cat LL +.00309818 and Brier +.00398421 (worse), Δaccuracy −2/160, ECE −.02416425 (better). Learned −equal LL −.00270063, Brier −.00213717 (better), same top1 and worse ECE +.00786015. T16.7 training results not comparable directly to this cohort.

## Verification and next action

- Script `research/t16_8/audit_learned_ensemble.py`, evidence `research/t16_8/evidence/diagnostic.json`, canonical SHA256 ad0e5bdbb7bdefbb78aea43e0aa140f2d7c3405a1c5f04467450fae39e7ce61b, bytes SHA256 998f07dc12e2e5e3ecdc715e72cf2544e7811f1b4f35d6fc90a674edf4539ae7.
- 19 new offline unit tests plus 117 prior targeted tests = 136/136 PASS. Repeat identical bytes, corrupted DB pin rejects before scoring and existing output refuses overwrite. No new optimizer call. Source hash unchanged.
- Replay (from repo root with pinned ledger copy): `PYTHONDONTWRITEBYTECODE=1 python -m research.t16_8.audit_learned_ensemble /path/to/ledger.sqlite --output /tmp/t16_8-new.json`.
- **NO-GO promotion / keep learned as unapproved research candidate.** No new fit, no adapting weights to these outcomes, no automatic choice of Cat champion. T16.9 decision/eligibility and reuse #198 future P3 manifest/freeze workflow only with explicit separate approval: prospective independent unchanged candidate vs original bases and equal rule if justified, genuine pre-cutoff host proofs and actual common settlements, ≥100 and ≥7 blocks for formal Step17 plus other original conditions (GATE16, full-five, actual CI). Otherwise defer learned candidate and continue T17 existing odds operator evidence without blocking independent natural monitoring. Pointwise Cat advantage is diagnostic, not deploy authorization.
- No sports API/OddsPapi, workflow dispatch, model fits, production changes, P0/R13 loop changes or new R13 metrics. Formal 15/29, GATE16/GATE17 PENDING, full-five=0 in prior pinned archive. T16.4 daily monitoring unchanged. New prospective EVAL=0. Live phone status not freshly checked.
