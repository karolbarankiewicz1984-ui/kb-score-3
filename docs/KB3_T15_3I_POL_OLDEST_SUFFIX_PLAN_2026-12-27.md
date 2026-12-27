# KB3 — T15.3I: odczytowy plan dokończenia T15.3H
**27.12.2026 (Europe/Warsaw). Status: OFFLINE_RECOVERY_PLANNER_READY / WAIT_OWNER_READ_ONLY_RECEIPT.** Właściciel: „T15.3l” w kontekście kontynuacji H. Zgodnie z [odbiorem H](KB3_T15_3H_POL_OLDEST_SEASON_EXECUTE_2026-12-27.md) NIE wznawiać starego markera H. 0 nowych autoryzowanych prób i 0 provider calls; tylko plan.

## Zakres i zabezpieczenia
- H STOP_TRANSPORT: 21 attempts, 1 accepted probe + 19/19 native details (13 distinct, 0/19/19 pairs) + 1 failed status0. Ostatnie accepted quota 663/day, 40/min; nie bieżący dowód. H nadal INCOMPLETE. Reverify H marker/SHA, wszystkie H accepted receipt pins, dokładny failed receipt (status0 HTTP_STOP, empty digest, no raw/observation/retry/checkpoint, one attempt/receipt), F/D/C anchors i dokładnie 6+1 unresolved reviewed rows. Nie kasować ani nie zmieniać ledgera, nie uznawać niepotwierdzonego zdarzenia za wynik.
- Odtworzenie w pamięci jedynie flagi odrzuconego endpointu i 19 accepted H targetów w spójnym snapshot; weryfikacja oryginalnego G i F inventory SHA, brak innych driftów. Selekcja dokładnego suffixu oryginalnego chronologicznego H po 19 accepted i 1 failed, żadnego ponowienia/substitution, 284 previously untouched details, 11×25+9; 12 fresh quota probes; cap 296, 21+296=317 pierwotnego budżetu arytmetycznie. Właściwe potential yellow/red i SHA z telefonu. Przy wszystkich prawidłowych ID do 915/918, historyczne niedostępne rekordy nie uzupełniać na siłę.
- Ordinary guard nadal blokuje (nowe unresolved + latest HTTP0). T15.3I nie zmienia guardów: odczyt lokalnych pending/account/last HTTP/day/rolling caps; nie świeża provider quota. Status BLOCKED_SEPARATE_SCOPED_GUARD_APPROVAL_REQUIRED jeśli dokładne prerequisites, inaczej BLOCKED_OTHER_REVIEW_REQUIRED/STOP. Ewentualna osobna zgoda na exact SHA/cap oraz bardzo wąski pierwszy nowy probe do późniejszego bound executora (roboczo T15.3J), analogia T15.3C; nie usuwać unresolved, nie zmieniać globalnej polityki. Po zaakceptowanym probe ordinary per-account guard z dokładnie reviewed exclusions, tylko suffix, brak retry, świeży probe w każdej partii i pełne remaining headroom; STOP na drift. Żadna zgoda nie została jeszcze udzielona na 296 prób. 
- Mode=ro/query_only + BEGIN, no transport, no private writes, no retry/stats/lineups/training/PIT/cert, bez zmian guardów/produkcji, T15.7 forward, R13/P0, T16.4, Step17 i championów.

## Implementacja i odbiór
Pinned runner commit `6c15f66f5bbf6c6f0386412f690ebb09f0a35fbb`, blob `b62c8b520fc1066f192ca9c08fe328597c3bc531`; 29/29 zależności verified, 184/184 testy offline PASS (170 regresji + 14 nowych, 42.803 s Python 3.12.16; włączenie ResourceWarning jako error i brak tych ostrzeżeń). Telefon wykona tylko 14 nowych testów, gdyż 170 już PASS na tym samym przypiętym kodzie H; nowa suita rzeczywiście buduje synthetic H prefix ledger i weryfikuje transport stop, exact suffix, readonly, drift, brak headroom, blocked state. Nie są odbiorem rzeczywistej bazy.

```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=6c15f66f5bbf6c6f0386412f690ebb09f0a35fbb

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3i_pol_oldest_suffix_plan.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_3i_pol_oldest_suffix_plan.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"

  test "$(git hash-object "$f")" = "b62c8b520fc1066f192ca9c08fe328597c3bc531"
  bash "$f" "$ref"
)
```
Oczekiwane: 14 tests OK, `T15_3I_H_STOP_PREFIX_AND_PRIOR_INVENTORY_VERIFIED True`, `REVIEWED_HISTORY_EXACT_PRIOR_PLUS_FAILURE True`, 284 target details, 12 probes, proposed cap 296, ORIGINAL_PLUS_PROPOSED_CAP 317, actual PLAN_SHA256, ordinary guard False, scoped prerequisites state, `AUTHORIZED_HTTP 0`, `PREMATCH_ASSIGNMENT_CERTIFIED 0`, `BLOCKED_SEPARATE_SCOPED_GUARD_APPROVAL_REQUIRED` lub inny STOP. Przed wykonaniem potrzebny rzeczywisty odczyt właściciela, nie traktować jako zgody.

## Odbiór właściciela 27.12.2026 20:01 CET — T15.3I PLAN VERIFIED / WAIT SCOPED APPROVAL

Źródło: zrzut terminala UserLAnd właściciela. 14/14 nowych testów OK (152.526 s), 19 zachowanych accepted H, 1 transport detail wykluczony bez retry, H prefix/prior inventory verified True, reviewed history exact prior plus failure True. Rzeczywisty plan SHA256 `2305298fb6025429ef72a2c00289a9beb8d492f28db472463b365f75d57557e4`. 284 wyłącznie wcześniej niezapytane szczegóły (11×25 + 9), 12 quota probes, proposed HTTP cap 296, original plus proposed 317. Obecnie 631/918 z ID, 29 distinct; pary fouls/yellow/red 227/623/631. Potencjalnie dodatkowo 0/282/284 par, ogółem 227/905/915; dla 2023/24 górne granice 0/302/304. Konto związane, pending attempts/probes 0/0, local UTC day reservations 338/800, rolling reservations 0/30, full plan day headroom True, first batch numeric minute headroom True. Last attempt HTTP 0, last probe HTTP 200, provider remaining UNKNOWN_NO_FRESH_PROBE. Ordinary history guard False, scoped recovery prerequisites True, authorized HTTP 0, prematch certified 0. Status `BLOCKED_SEPARATE_SCOPED_GUARD_APPROVAL_REQUIRED` zgodny z oczekiwaniem. Read-only PASS, no provider calls, no private writes, no retry, no guard changes, no training/PIT. Dokumentacja przyjęta; T15.3J nie jest jeszcze autoryzowany. Wymagana odrębna zgoda właściciela na dokładnie ten SHA/cap, wąską procedurę pierwszej kontroli limitu mimo historycznego HTTP 0, dalsze partie wyłącznie po poprawnych świeżych kontrolach i zachowaniu wszystkich wspólnych limitów; STOP przy każdej niezgodności. Nie ponawiać H ani nieudanego szczegółu.
