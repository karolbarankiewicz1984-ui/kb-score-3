# KB3 T15.6C — native czerwone kartki POL: paired rare-event uncertainty

**28.12.2026 — CODE_READY / OFFLINE_TESTS_PASS / WAIT_OWNER_READ_ONLY_RUN.** Właściciel: „Rozpocznij T15.6C — analizę niepewności i stabilności benchmarku czerwonych kartek, uwzględniając rzadkość zdarzeń, bez nowych zapytań API i zmian produkcyjnych.” Prerejestracja przed jakimkolwiek rzeczywistym odczytem wyników niepewności. T15.5C COMPLETE na podstawie zrzutu właściciela, opis w [T15.5C](KB3_T15_5C_POL_RED_REFEREE_BENCHMARK_2026-12-27.md).

## Zamrożona próba, hipoteza i kontrole

- POL 2025/26, provider-native exact red_cards, EVENT_PROXY, porównanie paired identycznych wierszy baseline team vs referee. 306 labeled targets 184 DEV / 61 VALID_DIAGNOSTIC / 61 RESERVE_DIAGNOSTIC. >=1 red: 20/10/13 (43/306); >=2 red: 2/0/0. Linia 1.5 nie jest oceniana ani bootstrapowana; żadnego wyboru linii po wyniku.
- T15.4B/T15.5C cały odczyt i anchory bez zmian (jedna SQLite mode=ro/query_only snapshot, match team IDs i red-side sums, cztery T15.4B SHA, 607 backfill, 8 reviewed exclusions). OBSERVED_HISTORY nie dopasowywana i prematch assignment cert 0.
- Przed niepewnością: hash exact matrix `4436f9ccb21e55b70bbca8a18a96ae961494f15991828b166c5c11b6633a145c`; wszystkie rare-support counts T15.5C, mature DEV exact 183/20pos/163neg/178active/20activepos/158activeneg, 1 excluded; cutoff 2026-02-15T12:15:00+00:00. Deterministyczny replay dokładnie pierwotnego m.fit(train) raz, wyłącznie mature DEV, zero wyboru nowych parametrów. Pełny FIT SHA `e9881e5e291d19641a80c34b65146dd9b707c252b58f2d4dd4120c90241793db`, 8-place scale0.69636083 beta0.29655789 boundary False; paired predictions SHA `2f25ecb59d2aafa511ac58911736ba8eb219dbcfa2758e0cd3236cd61fce85a4`. Verify także rounded 5-place count scores wszystkich splitów, 0.5 markets obu diagnostic splitów, exact class tables, T15.5C signal. STOP przy niezgodności; nie zastępować pełnych SHA zaokrąglonymi parametrami.
- T15.5C descriptive primary event LL VALID .45691→.45448, RESERVE .56904→.56716; Brier .13948→.13893 / .17871→.17797; count NLL .46651→.46429 / .58166→.57993. Niewielka poprawa, a P(R) .10493/.10842 zaniżone wobec actual .16393/.21311. 23 positive diagnostic matches, nie niezależny holdout.

## Prerejestrowana metoda

Oddzielnie VALID i RESERVE: UTC ISO week block cluster bootstrap 20 000 powtórzeń (seeds 156201/156202) z powtórzeniami całych tygodni, tyle tygodni ile w danym splicie. Jedna próbka tygodni na wszystkie metryki, obie prognozy parowane, różne rozmiary bloków; ważenie po meczach, RMSE z pooled squared errors. DEV nie uczestniczy. Fixed original predictions, no bootstrap refit, no re-tuning. 95% percentile intervals (linear interpolation) tylko opisowe/eksploracyjne, niesymultaniczne, nie dowód testu istotności ani niezależnego holdoutu; nieliczne i potencjalnie zależne bloki, wykazywana liczba wspólnych tygodni pomiędzy splitami.

- Primary: **event Log Loss 0.5** (P(any native red) = -expm1(-mu), clipping jak T15.5C). Secondary: Brier 0.5, count NLL, MAE, RMSE. Wszystkie delta R minus B; negatywna wartość to poprawa. Raport point, 95% interval, liczby tygodni better/worse, LOO range. Brak benchmarku kursów, brak rekomendacji zakładów.
- Min. 50 paired labels, 7 distinct weeks, oryginalne T15.5C class floors (>=5 positive, >=5 negative, >=3 active positive, >=3 active negative) do obliczenia interval. Przy braku support: point/LOO jeśli wykonalne, interval NA, nie zaliczać stabilności.
- Dodatkowe zabezpieczenie rare-event (ustalone ex ante): >=3 positive weeks i >=3 negative weeks; wszystkie leave-one-week-out subsets zachowują oryginalne class floors. Wszystkie bootstrap replicates zachowane, także bez positive/negative (LL/Brier/NLL pozostają zdefiniowane); brak odrzucania/re-draw lub class stratification. Raport N/POS/NEG/ACTIVE/AP/AN dla każdego tygodnia, positive/negative weeks, LOO support, zero-positive/zero-negative/degenerate i below-original-class-floors replicate counts. Gdy >2.5% replicates ma tylko jedną klasę albo koncentracja/LOO narusza wymogi: `RARE_EVENT_SUPPORT_FRAGILE`; nie interpretować jako stabilność. Proporcja below floors informacyjna, nie dodatkowy próg.
- Raport osobno positive i negative event LL (liczby i delty, opisowo), calibration-in-large actual, pB, pR, pB−actual, pR−actual. To odczyt kalibracji, nie rekalibracja. Linia 1.5 zawsze `SPARSE_DIAGNOSTIC_NOT_SCORED` (0 diagnostic positives).
- Gate opisowy: jeśli support i rare gate przechodzą, w **obu** splitach upper percentile bound primary 0.5 LL < -EPS i max LOO primary < -EPS; max LOO Brier0.5 i count NLL <= EPS. Inaczej `DESCRIPTIVE_RED_EVENT_SIGNAL_UNCERTAIN_OR_UNSTABLE`. Spełnienie = `STABLE_DESCRIPTIVE_RED_EVENT_SIGNAL_FORWARD_ONLY` (tylko dalsze badania). **Bezwarunkowo NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT.** Niezależne forward unseen, przedmeczowa certyfikacja i kalibracja pozostają warunkami dalszych rozważań. Żółte i faule zamrożone NO-GO, T15.7/8 bez zmian.

## Audyt przygotowania

- 179/179 pinned regression tests OK (54.524 s), w tym 24 nowe (0.121 s). 40 000 synthetic bootstrap draws (2x20 000) wykonane z pełną konfiguracją, bez dostępu do realnych danych. 46/46 plików przypiętych blob SHA, z czego 44 wcześniej zweryfikowane odczyty i 2 nowe źródła/testy; runner bash syntax pass, GitHub blob verified. Testy obejmują replay hash/support/cutoff/scores/predictions, exact DEV only, UTC boundary, bootstrap pairing i unequal blocks, pooled RMSE, zero-positive replicates, concentration/active-class/LOO guards, no line1.5 computation i unconditional NO_GO. Nie jest to dowód actual outcome.
- Research/tests/docs [skip ci] only. Zero provider HTTP, prywatnych zapisów, zmian guard/modeli/produkcji. Polecenie pobiera jedynie zatwierdzony kod z GitHub, testy 25 T15.5C + 24 T15.6C, następnie tylko odczyt i ephemeral replay/uncertainty. Nie uruchamia executorów, nie ponawia Step17, nie zmienia T15.7/8.
- Runner commit `ab4c22311af29b2b8e0ab26b9e05c7d7175789e7`, blob `730955e3e4a88b3320b33418f865d36c2963e569`. Nie uznawać T15.6C COMPLETE przed właścicielskim wynikiem z lokalnej bazy.

## Polecenie UserLAnd

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=ab4c22311af29b2b8e0ab26b9e05c7d7175789e7

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_6c_pol_red_paired_uncertainty.sh"

  gh api "repos/$repo/contents/research/t15/run_t15_6c_pol_red_paired_uncertainty.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"

  test "$(git hash-object "$f")" = \
    "730955e3e4a88b3320b33418f865d36c2963e569"

  bash "$f" "$ref"
)
```

Przesłać cały fragment od testów OK po STATUS oraz tabele WEEK_SUPPORT, BOOTSTRAP_CLASS_SUPPORT, METRIC, CLASS_LOGLOSS, CALIBRATION_IN_LARGE, STABILITY_GATE. Jeśli STOP, przesłać jego treść bez obchodzenia kontroli.


## Odbiór rzeczywisty właściciela — 28.12.2026 01:02 CET

**COMPLETE / OWNER_PAIRED_RETROSPECTIVE_DIAGNOSTIC_PASS / DESCRIPTIVE_RED_EVENT_SIGNAL_UNCERTAIN_OR_UNSTABLE / NO_GO_PROMOTION.** Zrzut z UserLAnd: 49/49 tests OK (26.810 s), exact T15.5C matrix/fit/predictions SHA/rare support/scores verified True, exact DEV replay, no new parameter selection/no bootstrap refit True, scale0.69636083 beta0.29655789. UTC ISO week block bootstrap 20000 per split, seeds156201/156202, min7 weeks/50 pairs, min class weeks3, max degenerate fraction0.025, all original LOO class floors True. One shared ISO week across splits; diagnostic, not independent holdout. Odczyt z terminala właściciela, nie bezpośrednio prywatnej bazy.

### Weekly class support (actual)

|Split|UTC week|N|POS|NEG|ACTIVE|ACTIVE_POS|ACTIVE_NEG|
|---|---|---:|---:|---:|---:|---:|---:|
|VALID|2026-W07|2|0|2|2|0|2|
|VALID|2026-W08|9|1|8|9|1|8|
|VALID|2026-W09|9|1|8|9|1|8|
|VALID|2026-W10|10|1|9|10|1|9|
|VALID|2026-W11|9|2|7|9|2|7|
|VALID|2026-W12|11|1|10|11|1|10|
|VALID|2026-W14|4|1|3|4|1|3|
|VALID|2026-W15|7|3|4|5|3|2|
|RESERVE|2026-W15|6|1|5|6|1|5|
|RESERVE|2026-W16|9|2|7|9|2|7|
|RESERVE|2026-W17|9|4|5|9|4|5|
|RESERVE|2026-W18|7|1|6|7|1|6|
|RESERVE|2026-W19|9|2|7|9|2|7|
|RESERVE|2026-W20|11|2|9|11|2|9|
|RESERVE|2026-W21|10|1|9|10|1|9|

VALID n61/8 weeks/max11; positive weeks7/negative weeks8, LOO adequate8/8. RESERVE n61/7 weeks/max11; positive weeks7/negative weeks7, LOO adequate7/7. Each 20000 reps, zero positive/zero negative/degenerate all 0. VALID 54 below original class floors (0.27%), RESERVE 0; all samples retained, prereg rare gate passes (below-floors tally informational). 23 actual positive diagnostic matches total. Line1.5 sparse not scored both splits.

### Paired results, R minus B (negative better)

|Split|Metric|Delta|CI low|CI high|Week better|Week worse|LOO min|LOO max|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|VALID|LOGLOSS_0.5|-0.002428|-0.014953|0.007680|6|2|-0.006096|0.002128|
|VALID|BRIER_0.5|-0.000551|-0.002930|0.001308|5|3|-0.001294|0.000289|
|VALID|NLL|-0.002223|-0.014107|0.007390|6|2|-0.005681|0.002083|
|VALID|MAE|-0.000740|-0.003687|0.001820|4|4|-0.001802|0.000038|
|VALID|RMSE|-0.000806|-0.003730|0.002167|5|3|-0.001881|0.000503|
|RESERVE|LOGLOSS_0.5|-0.001875|-0.015519|0.014018|5|2|-0.007840|0.002001|
|RESERVE|BRIER_0.5|-0.000741|-0.003452|0.002451|5|2|-0.002026|0.000020|
|RESERVE|NLL|-0.001731|-0.014488|0.013008|5|2|-0.007263|0.001909|
|RESERVE|MAE|-0.002700|-0.004549|-0.000588|6|1|-0.003509|-0.001942|
|RESERVE|RMSE|-0.001071|-0.004731|0.003175|5|2|-0.002828|-0.000048|

All point metrics improve slightly, but both primary 0.5 event LL CIs cross zero and LOO max positive. Both secondary guard metric LOO max positive. Reserve MAE CI wholly negative and RMSE LOO max negative, exploratory only; cannot change primary or select metrics post hoc. 95% descriptive intervals not simultaneous, few dependent clusters and shared week; no proof of absence of effect.

### Event/nonevent Log Loss and calibration (descriptive)

|Split|Class|N|LL B|LL R|Delta|
|---|---|---:|---:|---:|---:|
|VALID|POS|10|2.225242|2.212514|-0.012727|
|VALID|NEG|51|0.110180|0.109772|-0.000408|
|RESERVE|POS|13|2.237265|2.239834|0.002569|
|RESERVE|NEG|48|0.117226|0.114147|-0.003079|

|Split|Actual|P B|P R|B minus actual|R minus actual|
|---|---:|---:|---:|---:|---:|
|VALID|0.163934|0.104965|0.104935|-0.058970|-0.059000|
|RESERVE|0.213115|0.110400|0.108423|-0.102714|-0.104692|

Reserve improvement in overall event LL masks worsening on positive cases; predicted incidence is materially below observed rate in both samples, not calibrated. No calibration fit or retuning.

### Decyzja i dalszy tor

`T15_6C_STABILITY_GATE DESCRIPTIVE_RED_EVENT_SIGNAL_UNCERTAIN_OR_UNSTABLE`; `T15_6C_GATE NO_GO_PROMOTION NO_INDEPENDENT_HOLDOUT NO_PIT`; prematch assignment certified 0, no provider calls/private writes/production changes True, status `PAIRED_RETROSPECTIVE_DIAGNOSTIC_COMPLETE`. Freeze T15.5C/6C. Yellow T15.5B/6B and fouls T15.5/6 remain NO-GO. Historical POL T15.3L 915/918 native ID/29 referee IDs, 905 yellow and 915 red exact paired history labels, 227 fouls; do not repeat or acquire the remaining three IDs solely for completeness. Real pre-kickoff T15.7 pilot only after correct time, fresh schedule proof and separate approval; T15.7A/B already passed read-only, T15.7C/D wait for their windows, T15.8 reserved for real freeze panel. Proposed next separate read-only source-native plan for ESP (La Liga), one season first, reuse T15.2B existing receipts and prior independent league audits; verify exact field pairs/availability/previous attempts/identity, no mixing providers, no new provider calls or model changes, no automatic acquisition or promotion. Conditional next scope GER/FRA. No step initiated automatically; await explicit owner instruction; provisional multi-league label T15.9A only after confirming no name collision/plan compatibility.
