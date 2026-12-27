# KB3 — T15.3E: plan starszej historii sędziowskiej POL
**27.12.2026 (Europe/Warsaw). Status: OFFLINE_PLANNER_READY / WAIT_OWNER_READ_ONLY_RECEIPT.** Polecenie właściciela: „Rozpocznij T15.3E — przygotuj plan uzupełnienia historycznych profili sędziowskich Ekstraklasy bez nowych zapytań API.” Zero zapytań do Soccer Data Pro, żadnego odczytu klucza ani zapisu prywatnej bazy, brak treningu, zmian produkcyjnych lub PIT certification. GitHub służy wyłącznie do pobrania kodu i testów.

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
