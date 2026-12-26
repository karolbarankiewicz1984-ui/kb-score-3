# T15.2B3b — plan weryfikacji szczegółów sędziowskich (26.12.2026)

**B3a owner independent audit PASS / B3b plan offline PASS / owner read-only run pending / 0 HTTP authorized.**

**26.12.2026 08:29 CET — T15.2B3a OWNER INDEPENDENT READ-ONLY AUDIT PASS / T15.2B3b READ-ONLY PLAN OFFLINE PASS / REAL PLAN PENDING.** Zrzut z jawnego `--audit`: 12/12 testów OK, `T15_2B3A_READ_ONLY_NO_PROVIDER_CALLS`, COMPLETE, ten sam SHA `cbbf8eb0c66b4ec64409fc173ad7c7c3e6ccc0e1df2791f05a349a9cacf2ef2b`, 17 historycznych attempts, 16 accepted, 0 reuse/blocked, wszystkie agregaty 16/4/16/16/16 oraz 952/day 43/min zgodne z 08:25 (nie nowe requesty). Nie ponawiać B3a. [T15.2B3b](KB3_T15_2B3B_DETAIL_PLAN_2026-12-26.md): odczytowy exact plan jednego detail na każdy z 16 już wybranych meczów/sezonów, żeby sprawdzić zgodność native referee list/detail i tożsamość/regulation, nie szukać nowych meczów ani indywidualnych wyników. 16 list referee IDs to nie 16 różnych osób; planner zlicza distinct i presence pól phase bez utożsamiania faz. 4/16 fouls exact oraz 16/16 yellow/red exact pozostają niezmienione; details nie naprawią braków okresowych. Reuse verified detail, konflikt STOP, prior history bez retry, brakujące detail max 16 + 1 świeży quota tylko po osobnej zgodzie na wynik planu, nie autoryzowano HTTP. Plan hash wiąże B3a marker, 16 list+stats receipt SHA, ID (lokalnie, nie drukować), właściwe endpointy i cache. Local caps 800/30, 5 exact B2 reviewed exclusions only, provider fresh remaining UNKNOWN. 12 nowych testów, 125/125 offline PASS, bash -n PASS; runner 24 testy fake/no sports API. B3b nie certyfikuje fazy/cross-provider/PIT/training. Asystent nie odczytał rzeczywistych prywatnych bytes, wynik audytu pochodzi z terminala właściciela. P0/R13, budżety, modele, workflow, ENG TEST, HOLDOUT50 i formalne gate bez zmian.

## Co i po co

Wcześniejszy B3a wykazał 16 poprawnych natywnych list i stats, 16/16 identyfikatorów sędziego na listach, 16/16 dokładnych sum żółtych i czerwonych, tylko 4/16 dokładnych sum fauli. B3b nie jest kolejnym pobieraniem statystyk. Celem jest odrębne potwierdzenie zgodności tożsamości sędziego i meczu list ↔ detail w każdym z już zaakceptowanych scope/sezonów. Jeden detail na próbkę pozwoli przetestować także sezony, w których faule nie spełniają kontraktu (próbka kartek). Nie dobieramy meczów na podstawie wyników. Liczebność maksimum 16, nie 21; pięciu wykluczeń B2 nie ponawiamy.

## Odczytowy kontrakt

- Przypięty B3a SHA i marker approval, pełny B2/B3a audit w jednej transakcji SQLite mode=ro/query_only; wymagana kompletna zgodność agregatów ze zrzutem 08:29, 17/16/0/0, quota 952/43 z ostatniego receipt.
- Ponowna kontrola exact list + stats raw SHA, native match, season, competition, home/away, kickoff, regulation i referee shape. Plan wiąże raw SHA, endpoint, native ID sędziego oraz dostępność okresów; drukowane tylko agregaty, SHA planu, liczba propozycji, distinct IDs i obecność pól fazy (nie certyfikat fazy). Różne ID nie oznaczają niezależności próbek.
- Jeśli istnieje accepted detail, sprawdzić raw/receipt, native identity, kickoff, strony, jawny regulation i agreement z list referee ID. Reuse zamiast GET; konflikt STOP; jakikolwiek wcześniejszy attempt/receipt bez verified checkpoint = BLOCKED, nie retry. Jeśli wszystkie cached i verified, zero nowych HTTP.
- Guard na exact pięć już audytowanych B2 exclusions, bez zmiany legacy guard, inne unresolved STOP. Local 800/day, 30/min. Provider remaining UNKNOWN bez probe. Plan max 1 fresh quota+16 detail GET; osobna zgoda i osobny adapter wykonawczy dopiero po odczycie konkretnego SHA/limitów. Aktualny runner nie ma ścieżki execute. Brak klucza, transportu, nowych statystyk, list, lineup, OddsPapi.
- Detail agreement potwierdzi native source consistency, nie historyczne pre-match PIT, nie cross-provider identity, nie formalne qualification phase. Brakujące period sums nie imputować. Brak training, calibration, model changes, EVAL, ENG TEST, HOLDOUT50, dispatch/workflow i P0/R13 changes.

## Dowody offline

- `research/t15/kb3_t15_2b3b_plan.py` blob 056b68d32acd2c847275b56a6211bab29aea21f2
- `tests/test_t15_2b3b_plan.py` blob 82764e554b8b23b555c24a7a0882671ad658537b
- `research/t15/run_t15_2b3b_plan_readonly.sh` blob cb2fbe8178466b1ea82b71d663d1ef1abb32ab1a
- Nowe 12/12 i 125/125 łącznie offline PASS, bash -n PASS, przypięte zależności verified git hash. Synthetic fixtures/fake transport only; do rzeczywistego odczytu potrzebny UserLAnd.
- Oczekiwany output `T15_2B3A_INDEPENDENT_READ_ONLY_AUDIT_PASS`, `T15_2B3B_STATUS PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL` lub jawny review/no new HTTP, `T15_2B3B_AUTHORIZED_HTTP_ATTEMPTS 0`, `T15_2B3B_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION`. Dokładny SHA i cap dynamicznie na telefonie, nie zgadywać.
