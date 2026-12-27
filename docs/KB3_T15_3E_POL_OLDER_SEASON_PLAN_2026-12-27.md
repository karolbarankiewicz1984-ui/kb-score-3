# KB3 — T15.3E: plan starszej historii sędziowskiej POL
**27.12.2026 (Europe/Warsaw). Status: COMPLETE_READ_ONLY_PLAN / WAIT_SEPARATE_HTTP_APPROVAL.** Polecenie właściciela: „Rozpocznij T15.3E — przygotuj plan uzupełnienia historycznych profili sędziowskich Ekstraklasy bez nowych zapytań API.” Zero zapytań do Soccer Data Pro, żadnego odczytu klucza ani zapisu prywatnej bazy, brak treningu, zmian produkcyjnych lub PIT certification. GitHub służy wyłącznie do pobrania kodu i testów.

## Zakres i uzasadnienie
- T15.3D zweryfikowany u właściciela: 275 details, 11 probes, COMPLETE, 305/306 native ID w 2025/26 (23 distinct), exact pairs 225/302/305 (faule/żółte/czerwone).
- 2024/25: 2/306 ID, exact pairs 1/2/2; 2023/24: 1/306 ID, exact pairs 0/1/1. Uzupełnienie 2024/25 ma wesprzeć przede wszystkim kartki. Dotychczasowy audyt exact periods 2024/25: faule 2, żółte 301, czerwone 306; same details nie naprawią brakujących period pairs fauli. Bez gwarancji dostępności ID i wzrostu jakości modelu.
- Pierwszy priorytet 2024/25, całe kwalifikowane spotkania w kolejności kickoff/id. 2023/24 tylko inwentaryzacja; 2025/26 zamknięty. Brak reattempt, cache replay, stats, lineups, cross-provider join, selekcji wyniku/arbitra lub replacement.
- Weryfikacja approval marker i planu T15.3D, T15.3C/prior receipt pins, wszystkich 286 prób D i dokładnych 6 reviewed exclusions, canonical lists/coverage, exact period sums, stats SHA, native ID conflicts; twarda kontrola zgodności bazowej 3 sezonów. W razie różnic STOP/review, brak automatycznego zwiększenia skali.
- 304 to górny limit nowych szczegółów, NIE rzeczywisty wynik selekcji, nie zgoda. Partie do 25 + jedna świeża quota probe (max 13), maksymalny przyszły cap 317. Realny N, per-field potential, SHA256 i aktualne *lokalne* headroom wyłącznie z odczytu telefonu. Plan hash wiąże historyczne receipt pins, pełną inwentaryzację, targety i kolejność; aktualna quota dostawcy nieznana. Lokalny 800/day UTC i 30/rolling min niezmienione. Ewentualny T15.3F wymaga osobnego exact przyjęcia SHA/cap przez właściciela oraz osobnego bound executora z one-use, lock, fresh quota i fail closed.
- Nie zmieniamy T15.7 forward, T16.4, P0/R13, Step17, championów, chronionego ENG TEST. T15.5/6 NO-GO pozostaje.

## Implementacja, testy i odbiór
Pinned runner: `7474a4155087deabf55cce88440b97adafc6d6e8`, blob `826927eaefc38fdc6dfa885b0f0908949102bf2d`; 35 zależności zweryfikowanych z GitHub, 116/116 testów lokalnych offline (17 nowych, 99 regresji). SQLite mode=ro/query_only + BEGIN, no transport, tylko agregaty i digest; runner pobiera wyłącznie kod/testy GitHub do temp. Testy syntetyczne nie są odbiorem rzeczywistej bazy właściciela.

```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=7474a4155087deabf55cce88440b97adafc6d6e8
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_3e_pol_older_season_plan.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_3e_pol_older_season_plan.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = "826927eaefc38fdc6dfa885b0f0908949102bf2d"
  bash "$f" "$ref"
)
```
Oczekiwany: 116 tests OK, `T15_3E_PRIOR_T15_3D_COMPLETE_VERIFIED True`, target count i field upper, batch sizes, actual plan SHA256, `T15_3E_AUTHORIZED_HTTP 0`, `T15_3E_PREMATCH_ASSIGNMENT_CERTIFIED 0`, `T15_3E_STATUS PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL` (lub NO_NEW_HTTP_NEEDED/PLAN_WAIT_LOCAL_QUOTA_OR_REVIEW, albo STOP na drift). Odczyt właściciela potrzebny przed oznaczeniem T15.3E complete. Nie uruchamiać T15.3F bez potwierdzenia wartości i oddzielnej zgody.


## Odbiór właściciela — 27.12.2026, 13:53 CET
Dowód: zrzut terminala UserLAnd przekazany przez właściciela (102318.jpg), runner/commit i blob zgodne z protokołem powyżej. **T15.3E COMPLETE (read-only plan); `PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL`.** 116/116 tests OK, 183.246 s. Widoczne dwa ResourceWarning (unclosed SQLite connections; testy/GC, nie błąd testów); nie traktować ich jako dowodu awarii bazy. Do porządku technicznego test-only przy kolejnym etapie, bez ponawiania odczytu tylko dla ostrzeżeń.

- `T15_3E_PRIOR_T15_3D_COMPLETE_VERIFIED True`; rzeczywiste 918 fixtures, 917 stats accepted, 308 native referee IDs / 24 distinct. 2025/26 nadal 305/306 ID (23 distinct), 2024/25 2/306 ID, 2023/24 1/306 ID.
- Rzeczywiście zakwalifikowano **304** nowe details 2024/25. Partie 12 × 25 + 4; 13 quota probes; exact proposed/hard cap **317** (304+13). 2023/24 304 eligible wyłącznie informacyjnie, poza zakresem. Potencjalne nowe exact pairs: faule 1, yellow 299, red 304. Warunkowy górny pułap 2024/25 przy prawidłowych ID: odpowiednio 2, 301, 306; nie gwarancja rezultatów. Łącznie wszystkie trzy sezony: obecnie 226/305/308 exact pairs, warunkowo 227/604/612 po tym rozszerzeniu.
- `T15_3E_PLAN_SHA256 aa59e8d0ac66a8abcba1ef35c39fb8622c7204194c00e42e76cfe57eea40c950`.
- Account binding present True; pending attempts/probes 0/0; local caps 800 UTC day / 30 rolling minute; local reservations 0/0, latest attempt/probe HTTP 200/200; full-plan local headroom True, first-batch ordinary guard True. Provider quota UNKNOWN_NO_FRESH_PROBE (nie wnioskować o bieżącym limicie dostawcy).
- `T15_3E_AUTHORIZED_HTTP 0`, `T15_3E_PREMATCH_ASSIGNMENT_CERTIFIED 0`, `T15_3E_READ_ONLY_PASS NO_PROVIDER_CALLS NO_PRIVATE_WRITES NO_RETRY NO_GUARD_CHANGES NO_TRAINING NO_PIT_CERTIFICATION`. Brak zmian produkcyjnych.
- **Decyzja następna:** rekomendujemy T15.3F, dokładnie powyższy plan, max 317 prób, jedynie po odrębnej zgodzie właściciela na ten SHA i budżet oraz przygotowaniu/zweryfikowaniu bound executora. Cel kartki, nie obietnica poprawy modelu. Żadna zgoda nie została jeszcze udzielona. Przed każdą partią świeża kontrola limitu dostawcy, zachować shared lock/one-use/reservation, bez retry, substitutions, stats/lineups, bez zmian guardów i T15.7, R13/P0, T16.4. STOP przy niezgodności lub braku headroom.
