# KB3 T15.6B — paired uncertainty, żółte kartki POL

**27.12.2026 — CODE_READY / OFFLINE_TESTS_PASS / WAIT_OWNER_READ_ONLY_RUN.** Właściciel: „Rozpocznij T15.6B — analizę niepewności i stabilności benchmarku żółtych kartek, bez nowych zapytań API i zmian produkcyjnych.” Prerejestracja przed rzeczywistą analizą na telefonie. W rejestrze T15.6B było wyłącznie propozycją, bez wcześniejszego wykonania. Dotychczasowy T15.6 dotyczy fauli i pozostaje NO-GO.

## Zakres i odtworzenie zamrożonego benchmarku

T15.5B owner receipt 27.12.2026 23:36 CET: 303 paired labels, 183 DEV/61 VALID_DIAGNOSTIC/59 RESERVE_DIAGNOSTIC, 182 matured DEV, 177 active, 162 GE20, 1 DEV maturity excluded; cutoff 2026-02-15T12:15:00+00:00; scale 1.00864305 beta 0.60061604 (both displayed rounded), beta not on boundary. Consistent descriptive signal (NLL and MAE improved both diagnostic splits); all six Brier and LogLoss scores improve but dependent, mean prediction bias remains. T15.4B/T15.5B snapshot readonly anchors and receipt checks including 607 backfill IDs, all four original T15.4B hashes and labels. Exact same target chronology, team/ref profiles and labels.

Frozen full SHA256 from owner T15.5B:
- Matrix `7570a0297843cc8fcb7d33f6dd7913ed2a5a817c54ea71520a31735955c621e7`
- Fit parameters `d88acd5ec12b95e088aa9500b35c0033ded8b209dd54cda35a1115615676aeb1`
- Paired predictions `3884d2c1ebc1408c7ece972fc2da53b39a7a9df1c4f9095d54e4b4a69f5df1f3`

Read using unchanged T15.5B read-only function. Recompute matrix and verify SHA before reproducing fit; parity of exact mature DEV count/active/GE20/cutoff and excluded maturity; call unchanged deterministic T15.5B fit on precisely those DEV inputs to recover full-precision values; require original fit and predictions SHA (not merely display precision), rounded coefficients and ALL scores and six market tables 5-decimal receipt, and original signal. No new parameter tuning, no fit on diagnostic labels, no refit in bootstrap. This replay is necessary because terminal displays rounded coefficients; no new model is saved or promoted. On discrepancy STOP, no workaround or adjustment of coefficients. Actual data remain on owner device.

## Preregistered uncertainty protocol

- Only VALID_DIAGNOSTIC (61 labels) and RESERVE_DIAGNOSTIC (59 labels), separate: never pool into independent holdout; DEV excluded from uncertainty. Count common UTC ISO-week keys across diagnostic splits to reveal dependency. Same paired predictions for both models.
- For each split group paired per-match loss vectors into nonempty UTC ISO weeks. Resample whole week blocks, with replacement, same number of blocks as observed, 20 000 draws. Fixed seeds VALID 156101, RESERVE 156102. Common draw of weeks for all nine metrics, preserve match-pair relation and week sizes; aggregate by match count (ratio of sums). RMSE difference computed by taking roots of pooled squared error means (not averaging weekly RMSE).
- Primary NLL; secondary MAE, RMSE, Brier and LogLoss on fixed theoretical lines 3.5, 4.5, 5.5. DELTA = R−B, negative better. 95% descriptive percentile intervals via linear interpolation (2.5/97.5 percentiles), only when at least 7 nonempty weeks and >=50 pairs per split; otherwise report NA intervals, explicit insufficiency. Week-better/week-worse counts (EPS 1e-12), no tie counted as improvement, and full leave-one-week-out min/max per metric. Report N, week count, max week size, week range.
- Predeclared conservative descriptive gate: both NLL upper interval bounds <−EPS AND both NLL worst LOO deltas <−EPS AND both MAE worst LOO deltas <=EPS => `STABLE_DESCRIPTIVE_SIGNAL_FORWARD_ONLY`; else `DESCRIPTIVE_SIGNAL_UNCERTAIN_OR_UNSTABLE` or `INSUFFICIENT_WEEK_SUPPORT`. This gate does not promote or prove significance. No selecting particular lines or optimistic subgroups. NLL primary; all other metrics descriptive, not simultaneous confidence intervals. Small cluster count and dependency across weeks/splits/referees, retrospective input/assignment, possible Poisson misspecification and calibration bias remain limitations.
- Unconditional gate `NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT` and prematch assignment cert0. Forward prospective testing is needed regardless of outcome, no production updates; T15.5/6 fouls frozen NO-GO, T15.7/8 unchanged. Czerwone kartki osobno, po odbiorze. 
- Oczekiwanie output terminala z obydwoma tabelami intervals/LOO, gate i status `PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE`. Brak COMPLETE bez rzeczywistego odbioru.

## Audyt przygotowania

- 351/351 full offline tests (61.625 s), 24 new focused tests (0.691 s) and 24/24 in isolated pinned layout (0.780 s); full synthetic 20 000-replicate smoke all 9 metrics checked (0.325 s). Actual private data not available to assistant; no result asserted before owner execution.
- 44/44 GitHub pinned files and runner blob verified, bash syntax pass, [skip ci] research/tests/docs commits only. No provider queries, private writes, private data replay in preparation, production or guard changes. Owner runner downloads pinned source only from GitHub, reads private SQLite read-only and computes ephemeral exact replay and uncertainty.

## Komenda UserLAnd

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=8bafcd5d3165c17ac6321edca361e0dcec108bdd
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_6b_pol_yellow_paired_uncertainty.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_6b_pol_yellow_paired_uncertainty.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = \
    "552ff03785b0c40880f64fc9ad29f4c9a093762f"
  bash "$f" "$ref"
)
```

Przesłać pełny output, najlepiej oba diagnostic splits i końcowy gate/status. STOP przesłać bez zmiany guardów, markerów czy hashy.
