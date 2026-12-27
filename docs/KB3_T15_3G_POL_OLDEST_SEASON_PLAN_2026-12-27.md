# KB3 — T15.3G: plan ostatniego starszego sezonu POL 2023/24
**27.12.2026 (Europe/Warsaw). Status: COMPLETE_READ_ONLY_PLAN / WAIT_SEPARATE_HTTP_APPROVAL.** Właściciel: „Rozpocznij t15.3g”. Zero autoryzowanych nowych prób Soccer Data Pro, zero provider calls, odczytu klucza, private writes, treningu i PIT. GitHub służy wyłącznie do pobrania kodu/testów. [Odbiór T15.3F](KB3_T15_3F_POL_OLDER_SEASON_EXECUTE_2026-12-27.md).

## Zakres
- T15.3F COMPLETE: 317 attempts, 304 details/304 native IDs/26 distinct, 13 accepted probes/batches, BCDF combined 605 details/605 ID/28 distinct; odbiór F oraz 133 testy PASS na telefonie. Pełny profil 612/918 ID/28 distinct, exact pairs 227 fouls/604 yellow/612 red; 2024/25 306/306 i 2025/26 305/306 nie ponawiać.
- T15.3G revaliduje F i D/C anchors, wszystkie F 317 receipt pins, niezmienione wykluczenia historyczne, oryginalny plan/inventory F przez rekonstrukcję stanu przed F, oraz stan bazowy wszystkich sezonów; mode=ro/query_only + BEGIN, no transport, tylko agregaty i digest. STOP przy niezgodności. Następnie wyznacza wyłącznie pełny kwalifikowany sezon 2023/24 w chronologii kickoff/id, bez wcześniejszego endpointu/cache/history/konfliktu ID, przy zaakceptowanym exact stats period. Nie odtwarzać historycznego failed detail 2025/26.
- 2023/24 wcześniej 306 fixtures, 305 stats accepted, 1 ID, 0 exact fouls, 303 exact yellow, 305 exact red ogółem; historyczne 304 eligible (nie nowy zatwierdzony plan). Roboczy sufit 304 details, 13 probes, 317 HTTP, potencjalnie do 302 nowych yellow/304 red, 0 fouls; po poprawnych ID łącznie do 916/918 native ID, 906 yellow/916 red, 227 fouls. Nie gwarancja i nie zgoda. Rzeczywiste target count, potential new pairs i SHA wyłącznie z telefonu. 
- Jeśli uzasadniony plan, osobna akceptacja konkretnego SHA i cap przez właściciela przed T15.3H. Shared caps 800 UTC day / 30 rolling min; wykorzystać istniejące local counters, quota provider UNKNOWN_NO_FRESH_PROBE, 25 details + 1 świeża quota probe na partię. Bez retry/replacement/stats/lineups, innych sezonów/lig, PIT/cert/treningu, zmiany championów/produkcji, T15.7 forward, R13/P0, T16.4 i Step17. T15.5/6 NO-GO fauli pozostaje.

## Implementacja i odbiór
Pinned runner commit `baf2102194c8ac063fc80c1c4e518a983f25e8d1`, blob `44e90cb51eb789614557e7af288528cc73b09e01`; 39/39 zależności verified, 151/151 testów offline PASS (133 regresji + 18 nowych, 23.776 s, Python 3.12.16; włączenie ResourceWarning jako error i brak tych ostrzeżeń). Testy syntetyczne, nie odbiór rzeczywistej bazy. 
```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=baf2102194c8ac063fc80c1c4e518a983f25e8d1

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3g_pol_oldest_season_plan.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_3g_pol_oldest_season_plan.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = "44e90cb51eb789614557e7af288528cc73b09e01"

  bash "$f" "$ref"
)
```
Oczekiwane: 151 tests OK, `T15_3G_PRIOR_T15_3F_COMPLETE_AND_INVENTORY_VERIFIED True`, target count/field upper, batch sizes, actual plan SHA256, shared guard state, `T15_3G_PRIOR_HISTORY_EXACT True`, `T15_3G_AUTHORIZED_HTTP 0`, `T15_3G_PREMATCH_ASSIGNMENT_CERTIFIED 0`, `T15_3G_STATUS PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL` (lub NO_NEW_HTTP_NEEDED/PLAN_WAIT_LOCAL_QUOTA_OR_REVIEW, STOP na drift). Odczyt właściciela potrzebny przed COMPLETE; brak automatycznej zgody na H. Po potencjalnym H: rolling wielosezonowe, prerejestrowany benchmark kartek; prospektywna walidacja osobno.


## Odbiór właściciela — 27.12.2026, 17:45 CET
Dowód: zrzut terminala UserLAnd przekazany przez właściciela (102321.jpg); runner i blob zgodne. **T15.3G COMPLETE_READ_ONLY_PLAN / WAIT_SEPARATE_HTTP_APPROVAL.** 151/151 tests OK (477.633 s), `T15_3G_PRIOR_T15_3F_COMPLETE_AND_INVENTORY_VERIFIED True`.
- 918 canonical fixtures, 917 stats accepted, 612 native ID/28 distinct; exact pairs 227/604/612 (faule/yellow/red), 2023/24 306 fixtures, 305 stats accepted, 1 ID, 0/1/1 historical pairs, 304 eligible. Pozostałe sezony bez zmian.
- Rzeczywista delta: 304 details, 12×25+4; 13 quota probes; exact proposed/hard cap 317. Potencjalnie nowe exact pairs 0/302/304; górny warunkowy pułap 2023/24 0/303/305, całości 227/906/916; do 916/918 native ID przy poprawnych odpowiedziach. Nie gwarancja dostępności ani poprawy modelu.
- `T15_3G_PLAN_SHA256 757014c3254b73daa100da66fcbb28b1c800674a6e852207a18d2e6018503ede`.
- Account binding present True; pending attempts/probes 0/0; caps 800 UTC day / 30 rolling min; local reservations 317/0, latest attempt/probe HTTP 200/200; full-plan local day headroom True (317+317=634 <=800 w chwili odczytu), first-batch ordinary guard True. Provider quota UNKNOWN_NO_FRESH_PROBE.
- `T15_3G_PRIOR_HISTORY_EXACT True`, `T15_3G_AUTHORIZED_HTTP 0`, `T15_3G_PREMATCH_ASSIGNMENT_CERTIFIED 0`, `PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL`, `READ_ONLY_PASS NO_PROVIDER_CALLS NO_PRIVATE_WRITES NO_RETRY NO_GUARD_CHANGES NO_TRAINING NO_PIT_CERTIFICATION`. Nie ponawiać.
- **Decyzja następna:** rekomendujemy T15.3H — exact SHA powyżej, max 317 prób, wyłącznie po osobnej zgodzie właściciela i przygotowaniu/zweryfikowaniu bound executora. Fresh quota przed każdą partią, shared lock, one-use, reservations, no retry/substitution, STOP na drift lub brak headroom; zachować wcześniejsze wykluczenia, brak stats/lineups, innych sezonów/lig, zmian produkcyjnych, T15.7, R13/P0, T16.4. Po H przygotować rolling historia i prerejestrowany benchmark kartek; brak podstaw do ponownego strojenia fauli.
