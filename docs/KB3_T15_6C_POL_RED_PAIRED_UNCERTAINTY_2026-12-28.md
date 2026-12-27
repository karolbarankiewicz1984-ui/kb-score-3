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
