# T15.2 — kontrolowany pilot sędziowski: A / POL (24.12.2026)

**OWNER_APPROVED_PREPARATION / T15_2A_PLAN_AND_OFFLINE_TESTS_COMPLETE / OWNER_PREFLIGHT_PENDING / NO_PROVIDER_CALL_AUTHORIZED_YET.** Właściciel odpowiedział „Zatwierdzam” na propozycję przygotowania T15.2 dla maksymalnie 30 nowych meczów bez OddsPapi, z dokładnym limitem HTTP do ustalenia przed pobraniem. Nie jest to wykonanie ani nieograniczona zgoda na GET.

## Dowód i kolejność
- T15.1 rzeczywisty zrzut UserLAnd 24.12 00:26: 8485 finished list PitchAPI, 0 referee ID/nazwa, 1581 prospective list 0 ID/nazwa, 7404 matched T04. Nie powtarzać list ani prób, nie wnioskować o całym API.
- T15-local Soccer Data: 918 zweryfikowanych historycznych list POL w 3 sezonach, 3 accepted details z natywnymi referee ID, 915 bez accepted details. Istniejące stats/receipt i identyfikatory meczów. Nie powtarzać trzech pilotów, list, stats lub lineup. Reuse poprzednika; dane historyczne nie dowodzą assignment przed cutoff.
- **Partia A: 9 nowych POL**, po 3 na sezon 2023/24, 2024/25, 2025/26. Jeden mecz z każdej chronologicznej tercji sezonu, deterministycznie najbliższy środkowi tercji z kwalifikowanych braków. Wybór bez opierania na wyniku, liczbie fauli lub kartek; jedynie obecność/spójność danych. Brak kwalifikowanego meczu w tercji = nie przesuwać do innej, jawnie BLOCKED. Wykluczyć detail checkpoint, każdy historyczny receipt/attempt danego endpointu (w tym błędy), każdy istniejący ref ID na listach, brak accepted stats, niespójny 90-min fixture lub okresy fauli.
- **Partia B: maks. 21 nowych meczów — BEL/ESP/FRA/GER/ITA/NED/TUR po 3**, dopiero po wyniku A i zweryfikowaniu odpowiednich natywnych Soccer Data competition/season/match IDs i lokalnego cache. Nie używać PitchAPI ID w Soccer Data. Pełny HTTP plan B (catalog/list/detail oraz ewentualny probe) wymaga osobnego odczytu i akceptacji. ENG chroniony TEST pozostaje poza zakresem; jakikolwiek ENG pilot wyłącznie odrębna zaakceptowana niechroniona kohorta. Nie pobierać career totals ani dodatkowych stats jeśli już są w cache.

## Partia A — proponowany twardy budżet HTTP
| Kategoria | Maksymalna liczba prób |
|---|---:|
| Świeży kontrolny GET kwoty na znanym POL coverage endpoint (tylko quota, nie aktualizować historycznego checkpointu) | 1 |
| GET /v1/matches/{match_id} dla dokładnie wybranych brakujących details | 9 |
| Powtórzenia / inne endpoints / OddsPapi | 0 |
| Razem | 10 |

Ten limit jest propozycją przed właściwą autoryzacją. Brak wykonania nowych zapytań. Przed live: świeże prawdziwe quota z odpowiedzi, powiązanie konta z tym samym key_sha, brak niezamkniętych prób / rozbieżności, brak równoległego użycia konta, wspólny collector.lock i wspólny ledger attempts/receipts/auto_probes. Dotychczasowy cap lokalny 800/dobę UTC, 30/ruchomą min; provider ostatnio potwierdzone 1000/dobę, 60/min nie jest świeżym saldem. Nie zmieniać guardów ani starej zgody. Rzeczywiste koszty/liczniki obu okien sprawdzić, brak kwoty/401/403/429/404/nie-200, nieprawidłowy payload, konflikt ID, brak wymaganych właściwości, przerwane reservation: STOP bez auto-retry. Nie uruchamiać starego collectora hurtowo: #228 next_request obejmuje tylko BASE_SEASONS i wymusza poprzednie etapy; jego plan nie stanowi pozwolenia na doczytanie 25/26 details. Dla live stworzyć odrębne ograniczenie do preflight sha i wybranych requestów, reużyć mechanizmów walidacji/receipt/lock rezerwując każdą próbę we wspólnym ledgerze; nie przesyłać raw ani key poza urządzenie. Realne odebranie = counts i potwierdzony kształt/clock/ID, nie obietnica przewagi modelu.

## Gotowy odczytowy preflight
`research/t15/kb3_t15_2_pol_referee_plan.py` blob e7cf30db4221f5a95d643b3e51936b015c4f0b0e, `research/t15/run_t15_2_pol_plan_readonly.sh` blob be84e62722bb7efce62d8d19995c61d43f4b2103. Runner pobiera tylko przypięte 4 pliki GitHub i porównuje Git blob SHA, istniejące schema #228, T15 verified list functions i POL phase-A account preflight. Read-only SQLite mode=ro, PRAGMA query_only, snapshot; weryfikacja 918 fixture/12 canonical pages, existing accepted detail and stats chain/identity, kontrola ścisłych sum All/first_half/second_half obu stron dla fauli (kartki dodatkowe liczniki; nie wybierać po wartości). Wspólne attempts i auto_probes, UTC day i rolling minute; nie czyta wartości klucza ani raw do stdout. Generuje deterministic plan SHA256 lokalnie w pamięci, wypisuje tylko agregaty, nie zapisywać identyfikatorów w repo. Kwota providera UNKNOWN, authorized attempts=0. Wynik PLAN_READY_FOR_SEPARATE_HTTP_APPROVAL tylko gdy 9 kwalifikowanych w odpowiednich tercjach i local guards; w razie mniej brak uzupełniania poza tercją. 13/13 testów syntetycznych (w tym 918 synthetic fixtures mocked integration, stabilny digest, 0 pending guards i rolling cap), bash -n PASS. Rzeczywista baza/kwalifikacja jeszcze nieodczytana, test nie jest dowodem 9 realnych ID. Wszystko bez zmian source/P0/R13, nowych fitów, workflow dispatch, sport API, OddsPapi, freeze, formal PIT. ENG TEST nieodczytany; formalne 15/29.

## Odbiór rzeczywistego preflightu — 24.12.2026 00:51 CET

Źródło: zrzut terminala właściciela, runner przypięty do `0b3c169ea3bbad4cad2a2c691e9f35ef364e197f`, blob `be84e62722bb7efce62d8d19995c61d43f4b2103`. Odczyt PASS, ale pierwotny plan 9 meczów **PLAN_BLOCKED_REVIEW_REQUIRED**.

| Sezon | List verified | Detail cached | No accepted stats | Fouls periods not verified | Eligible | Selected | Selected: faule/żółte/czerwone |
|---|---:|---:|---:|---:|---:|---:|---|
| 2023/2024 | 306 | 1 | 1 | 304 | 0 | 0 | 0/0/0 |
| 2024/2025 | 306 | 1 | 0 | 303 | 2 | 1 | 1/1/1 |
| 2025/2026 | 306 | 1 | 0 | 81 | 224 | 3 | 3/3/3 |
| Razem | 918 | 3 | 1 | 688 | 226 | 4 | 4/4/4 |

Wszystkie list referee ID / prior detail history excluded = 0. Brak weryfikacji okresów nie oznacza, że statystyk całego meczu nie ma. Wybór pozostaje deterministyczny i bez przesuwania meczów między tercjami. Rzeczywiste liczniki:
- `T15_2A_PLAN_SHA256 2a8dd3a447a2c9b2806a6762fee75e4ef6e5a1e4ebacaaefb5ab3629ab22ff3b`
- `POL_LOCAL_ACCOUNT_BINDING_PRESENT True`; lokalne rezerwacje 2/dobę, 0/min; pending attempts/probes = 0; ostatnie attempt/probe HTTP 200; cap 800/dobę UTC, 30/min.
- `T15_2A_LOCAL_GUARDS_OK True`; provider remaining UNKNOWN_NO_FRESH_PROBE.
- `T15_2A_PROPOSED_HTTP_CAP 10`; `T15_2A_AUTHORIZED_HTTP_ATTEMPTS 0`.
- `T15_2A_PREFLIGHT_READ_ONLY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION`.

### Zmniejszony pilot — propozycja do osobnej akceptacji

Nie wykonywać pierwotnego planu 9. Dopuścić wyłącznie dokładnie 4 wybrane przez istniejący plan cele (1 z 24/25 i 3 z 25/26), nie zmieniając zasad selekcji. Twardy proponowany limit 5 prób HTTP: 1 świeży quota GET, 4 match-details, 0 retry, 0 innych endpoints. Nadal 0 autoryzowanych prób; bieżący odczyt nie jest zgodą na GET. Po zgodzie zaimplementować i przetestować izolowany adapter: odtworzenie i porównanie powyższego SHA-256, cztery cele, ten sam account binding, wspólny collector.lock, ledger attempts/receipts/auto_probes, bieżące limity, brak pending i STOP przy każdej niezgodności lub błędzie. Nie modyfikować oryginalnego read-only preflightu ani jego progu 9. Cel: potwierdzić obecność natywnego referee ID w nowych detalach i zgodność identyfikacji, nie trenować ani nie certyfikować PIT. Brak 2023/24 i niepełny 2024/25 jawnie ograniczają próbkę; analiza przyczyny okresów później oddzielnie. B i pozostałe niewypełnione cele wymagają nowych planów i osobnej decyzji; ENG TEST chroniony. Nie zmieniano P0/R13, budżetów, modeli, formalnej certyfikacji ani workflow; brak nowych zapytań sportowych.

## Autoryzacja zmniejszonego pilota i gotowy adapter — 24.12.2026

Właściciel odpowiedział „Zatwierdzam wszystkie zapytania do API” bezpośrednio na prośbę o autoryzację maksymalnie 5 prób Soccer Data Pro dla tej partii. Zakres wykonania tego adaptera: dokładnie przypięty plan SHA, 1 quota +4 detail, twardy cap 5, brak ponowień, bez OddsPapi. Nie jest to zniesienie capów, upoważnienie do zmiany guardów ani uruchomienia B na niezweryfikowanej liście.

- `research/t15/kb3_t15_2_pol_referee_execute.py` blob 21b74544cb03e3fbb50d6934c993158bd80d91de; `tests/test_t15_2_pol_referee_execute.py` ea9c03ff87c5c92e808376b71b7d2c0bd026cfdc; `research/t15/run_t15_2_pol_execute.sh` 4cc10ad3a4be2c77b557c25c639ebc136920310a.
- 30/30 testów offline (13 oryginalnego doboru +17 nowego adaptera: 5 calls, completeness, re-run block, guard, quota, identity, missing/name-only referee, credential handling, interruption). Bash składnia PASS. Żadnego rzeczywistego sport API w testach.
- Przed wykonaniem runner sprawdza Git blob SHA wszystkich modułów i testów oraz uruchamia testy. Adapter odtwarza oryginalny plan na istniejącej bazie pod wspólnym lockiem; zgadza się wyłącznie określona suma kontrolna i cztery cele, 0/1/3, wszystkie okresy. Stosuje wspólny ledger attempts/receipts/auto_probes i dotychczasowe zasady review, binding klucza, cap 800/dobę/30/min, 1-use marker prywatny, 5 łącznie. Każdy GET rezerwuje attempt przed wysłaniem. Probe nie aktualizuje checkpointu coverage; detail z prawidłową tożsamością i quota zapisuje surową odpowiedź i checkpoint atomowo jako LIVE_GET. Brak identyfikatora przy poprawnej odpowiedzi to negatywny wynik pilota; konflikt ID/shape, quota, status, payload, pending, plan drift, brak dostępu => STOP bez automatycznych prób.
- Odbiór: `T15_2A_PILOT_STATUS COMPLETE`, `T15_2A_ATTEMPTS 5`, `T15_2A_ACCEPTED_DETAILS 4`, rzeczywiste `T15_2A_REFEREE_ID` i `T15_2A_DISTINCT_REFEREES`, a następnie odczyt `--audit` bez provider calls (sprawdza przypięty plan, raw sha, checkpoint, fixture, stats i quota). Brak zaświadczenia PIT; nie ma trenowania ani przewagi modelu.
- **Status: OWNER APPROVED / OFFLINE 30 PASS / OWNER EXECUTION PENDING.** Autoryzowane 5; wykonane 0 w tym kroku do momentu potwierdzenia lokalnego terminala. Asystent nie ma lokalnej bazy ani klucza; żaden klucz, raw payload ani match ID nie trafia do GitHub. P0/R13 nie zatrzymywane; Step17/Watchdog nie ponawiane; budżety i modele bez zmian.

## Rzeczywisty wynik wykonania — 24.12.2026, 01:15 CET

Źródło: zrzut terminala właściciela po uruchomieniu commitu `0cf7957be24836f3c84e0a17bfa89dacb7b15b52`. Potwierdzone:
- `Ran 30 tests in 0.299s`, `OK`; ResourceWarning sqlite3 unclosed database w testach (kontekst połączenia zarządza transakcją, nie zamknięciem), nie jest test failure ani dowód utraty danych; live zakończony i prompt wrócił. Nie powtarzać wykonania; niezależny odczyt B0 nie uruchamia starego zestawu testów i zamyka połączenie jawnie.
- `T15_2A_PILOT_STATUS COMPLETE`; `T15_2A_PLAN_SHA256 2a8dd3a447a2c9b2806a6762fee75e4ef6e5a1e4ebacaaefb5ab3629ab22ff3b`.
- `T15_2A_ATTEMPTS 5`; `T15_2A_ACCEPTED_DETAILS 4`; `T15_2A_REFEREE_ID 4`; `T15_2A_DISTINCT_REFEREES 3`; `T15_2A_REFEREE_NAME_ONLY 0`; `T15_2A_REFEREE_MISSING 0`.
- `T15_2A_PROVIDER_DAY_REMAINING_LAST_RECEIPT 995`; `T15_2A_PROVIDER_MINUTE_REMAINING_LAST_RECEIPT 55`. Ostatnia odpowiedź, nie świeże saldo w późniejszym czasie.
- `T15_2A_NO_TRAINING_NO_PIT_CERTIFICATION True`.

**REAL OWNER PILOT COMPLETE / INDEPENDENT READ-ONLY AUDIT PENDING.** 4/4 nowe detale mają ID; razem z trzema wcześniejszymi przybyło do 7 historycznych meczów POL z ID (bez domniemania liczby unikalnych sędziów między zbiorami). Nie ma dowodu assignment przed cutoff, przewagi modelu, reprezentatywności lub 100% pokrycia dostawcy. Bez ponawiania GET. Następny krok: [B0 niezależny odbiór A i odczytowa inwentaryzacja siedmiu lig](KB3_T15_2B_REFEREE_SCOPE_DISCOVERY_2026-12-24.md). Asystent nie odczytał bezpośrednio bazy właściciela; zrzut dokumentuje wynik lokalnego programu z wewnętrzną weryfikacją. Formalne 15/29, brak treningu/zmiany produkcji/guardów.

## Odbiór właściciela 26.12.2026

**26.12.2026 — T15.2A niezależny audit PASS i T15.2B0 OWNER READ-ONLY PASS (zrzut terminala 05:10 CET).** 5/5 testów, 5 attempts A, 4 accepted details, 4 native referee ID, 3 distinct, 0 name-only/missing; ostatni receipt 995/55 to historyczny stan quota. B0: BEL/ESP/FRA/GER/ITA/NED/TUR wszystkie 7 pól inventory = 0 (w sprawdzanym zakresie metadata). Local binding True, day/minute reservations i pending 0, latest attempt/probe 200, provider UNKNOWN_NO_FRESH_PROBE. R13 PID 21260 działał w chwili odczytu; brak nowego dowodu P0/panelu i rozliczeń R13. Nie ponawiać A/B0. Asystent nie ma bezpośrednio prywatnych bytes; terminal potwierdza wynik runnera. T15.2B1: właściciel „Wykonuj następny krok”; przypięty plan max 8 HTTP (1 quota + 7 coverage), zero retry, bez list/stats/details/odds. [Plan i runner](KB3_T15_2B1_COVERAGE_2026-12-26.md). 53/53 offline testów PASS; realny UserLAnd run PENDING, wykonania sport API w tej aktualizacji 0. Bez zmian modeli/produkcji, formalnych bramek i pętli.
