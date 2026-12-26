# T15.3D — pełny kwalifikowany sezon POL 2025/26 (26.12.2026)

**OWNER REQUESTED EXPANSION / READ-ONLY PLANNER OFFLINE PASS / REAL OWNER PLAN PENDING / NO EXECUTOR / NO PROVIDER CALLS.**

## Decyzja i uzasadnienie

Po zamknięciu T15.3C właściciel polecił przejść do T15.3D i napisał: „masz zgodę na zapytania. Ustaw tyle zapytań ile faktycznie pomoże wyszkolić model”. Właściciel delegował dobór racjonalnej liczby zapytań. Wybrano **uzupełnienie całego kwalifikowanego sezonu 2025/26** w jednym źródle Soccer Data Pro, nie kolejną małą próbę ani wybór po wyniku/liczbie fauli. T15.3A: 306 fixture, 306 stats, 225 exact fouls, 303 exact yellow, 306 exact red w 2025/26. Dwa wcześniejsze sezony mają odpowiednio 0/2 exact fouls, dlatego hurtowe pobieranie ich details teraz nie zwiększy istotnie próby fauli. W pierwotnym odczycie 302 eligible 2025/26; 27 endpointów już użyto w T15.3B/C (26 accepted, jeden transport failure NO_RETRY). Stąd **maks. 275 nowych details** jako oczekiwana górna granica, nie potwierdzony jeszcze wynik lokalnego audytu.

Proponowany twardy limit całej fazy: **286 HTTP**, 275 detail GET + do 11 fresh quota probes; partie do 25 detail +1 probe (≤26 partia), limit lokalny 800/UTC dzień,30/rolling min, provider 1000/day/60/min. Nie uzupełniać luk kolejnymi sezonami, nie ponawiać failed detail, nie pobierać stats/lineups/odds. Kwota 907/day,49/min z T15.3C jest historyczna. Aktualna quota nieznana. Ewentualna przerwa między partiami/koniec dnia wymaga normalnej kontroli limitów; NIE oznacza automatycznego retry. Wykonawca ma później przypiąć exact plan SHA/cap, listę wszystkich partii, trwały jednorazowy marker i wspólny collector.lock, kontrolę day/minute/świeżych kwot i historycznych wykluczeń przed rezerwacjami. Nie zmieniać polityki globalnej ani usuwać nierozstrzygniętego status0. Plan odbieramy teraz; dokładny SHA i cap wymagają lokalnych danych. Żadnego uprawnienia do HTTP nie nadaje sam planner.

## Odczyt

- Ta sama prywatna baza SQLite: mode=ro, query_only, snapshot; nie odczytuje klucza. Odtwarza marker i pokwitowania T15.3C, exact owner aggregate 11/10, 26 combined/15 distinct oraz support faule 3/3/0/0/0, żółte 25/14/9/0/0, czerwone 26/15/9/0/0. Odtwarza sześć dotychczas reviewed nierozstrzygniętych prób, w tym status0 nadal bez retry; nowa unresolved lub drift = STOP.
- Ponowna inwentaryzacja wszystkich 918 meczów POL 2023/24–2025/26 na zweryfikowanych canonical lists i źródłowych receipt/raw hashes, identity/maturity/exact All=H1+H2. Liczba rzeczywistych ID i support ≥2/5/10 per referee per field odrębnie dla sezonów i całego archiwum. Bez łączenia provider IDs, bez jakiejkolwiek certyfikacji historycznego PIT. Pierwsze 27 meczów bloku musi pozostać zamknięte.
- Wybór wszystkich pozostałych **kwalifikowanych** 2025/26 według kickoff UTC i native match ID. Wyłącznie brak detail, brak jakiejkolwiek prior history, brak list ID/konfliktów, co najmniej jedno prawidłowe pole okresowe (faule/żółte/czerwone). Nie wybiera się na podstawie wartości statystyki, wyniku ani osoby sędziego. Każdy target rewalidowany przez przypięty request guard bez transportu.
- Canonical plan SHA wiąże snapshot inventory, poprzednie approval/receipt/exclusion pins, raw coverage/list/stats, exact targets i disjoint batch sizes. Zmienna aktualna quota nie jest częścią immutable planu; odrębnie zwykły guard pierwszej partii i full-plan day headroom. Raportuje tylko agregaty/digest; nie wypisuje ID/nazw/score/kluczy/raw.
- Plan 286 to **górna granica**, nie obietnica przyrostu. Oczekiwany upper limit 225 kwalifikowanych meczów fauli w 2025/26 nawet przy pełnym ID (rzeczywisty przyrost, liczba powtórzeń per referee i użyteczność modelowa nadal UNKNOWN). Przed fit: chronologiczne rolling profile tylko na wcześniej zakończonych meczach, shrinkage/minimum support ustalone przed testem, temporal split, no-leak i paired benchmark względem baseline. Nie zakładać, że 225 wystarczy na niezależny holdout. Oddzielny dowód nominacji przed cutoff (PIT). Inne sezony/ligi dopiero po osobnej ocenie przyrostu.
- Modele, produkcja, pętle P0/R13, budżety, Chroniony ENG TEST/HOLDOUT50, GATE16/17 i formalne 15/29 bez zmian.

## Piny i testy

Przypięty commit z plannerem, testami i runnerem: `4b0b2da1197a04a86ad48c46b4f6c4f6f5305b0b`.
- `research/t15/kb3_t15_3d_pol_season_plan.py` blob `0858c048df97566897d48d287db4089c27c4df8f`.
- `tests/test_t15_3d_pol_season_plan.py` blob `eea6debe5d8885ff9d395c0e1cc7af279198212d`.
- `research/t15/run_t15_3d_pol_season_plan.sh` blob `ae7fd64cbfb93365437fe9b5fce93a57672435cd`.

**12/12 nowych testów; 89/89 łącznie uruchomione testy izolowanego runnera PASS** (synthetic mock + real SQLite tryb read-only, unchanged bytes), bash -n PASS, wszystkie 29 odziedziczone Git blob pins zweryfikowane, nowe pliki porównane z zapisanymi blobami GitHub. Testy: 275/286 pełna syntetyczna próba, wykluczenia/redukcja bez podmiany, uporządkowanie, cap, duplicate/scope/incomplete/pin drift, exact owner support, guard/day/minute, no network/field leakage. Nie deklarować odczytu rzeczywistych prywatnych bytes ani skuteczności treningowej.

Następny odbiór: odczyt właściciela z UserLAnd — `T15_3D_READ_ONLY_PASS`, `T15_3D_PLAN_SHA256`, support, pola i `T15_3D_PROPOSED_HTTP_CAP`, status READY albo jawne WAIT/STOP; zero zapytań sportowych w tej aktualizacji. Jeśli real plan poprawny, dopiero przygotować wykonawcę przypiętego do dokładnego SHA i niższego lub równego 286 capu, z etapowym audytem. Stary T15.3C pozostaje zamknięty.
