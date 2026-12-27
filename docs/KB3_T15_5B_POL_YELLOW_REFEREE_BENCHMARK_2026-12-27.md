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
