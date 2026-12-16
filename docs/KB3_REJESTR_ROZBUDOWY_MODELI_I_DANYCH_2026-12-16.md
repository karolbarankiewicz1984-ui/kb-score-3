# KB3 — rejestr rozbudowy modeli, TOP i źródeł danych

**Utworzono: 16.12.2026 (Europe/Warsaw).** Rejestr projektowy, żywy dokument — aktualizować po każdej decyzji, badaniu, zakupie lub wdrożeniu. Nie zastępuje formalnego planu 29 kroków ani [rejestru operacyjnego](KB3_ACTIVE_STATUS_AND_NEXT_ACTIONS_2026-11-24.md). Decyzje o nowych modelach pozostają oddzielone od bieżącej eksploatacji.

## Odbiór R11d — PR #228, 16.12.2026 (BLOKADA przed wdrożeniem)

[PR #228](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/228), draft/open, head `6e8b4e9fbd514622b60a0115f194a54497e3b47f`; 5 plików (kolektor, parser, testy i dokumentacja), Codex deklaruje 22 + 14 testów PASS offline i zero API. Brak przypisanego przebiegu Actions dla tego head podczas odczytu. Nie merge'ować ani odpalać kolektora na OPPO w obecnej wersji. Niezależny przegląd kodu / kontraktu dokumentacji i widocznych rzeczywistych R11b/c wykazał deterministyczne niezgodności:

1. `schema.coverage`: kod oczekuje `competition_id`, `name` jako sezon, `finished` i `team_stats.covered`; prawidłowy katalog `data.id`, `seasons[].year` (np. 23/24), `events.finished`, `data_types.team_stats.covered_events`. Potwierdzone lokalnym poleceniem i [referencją](https://soccer-data.co/docs/reference/coverage/league). Obecnie import coverage nie przejdzie.
2. `schema.fixture`/compare: API list/details używa `utc_date`, `home_team.id/name`, `away_team.id/name`, `competition_id`, `season_id`, `score.regulation.home/away` (lub jawne normal-time score zgodnie z kontraktem). Kod używa innych aliasów (`kickoff`, `home`, `away`, `score.full_time`), wymaga porównania list i detail po zweryfikowanej tożsamości i danych 90 min. [List](https://soccer-data.co/docs/reference/matches/list), [detail](https://soccer-data.co/docs/reference/matches/show).
3. `verified_body`/`schema.stats`: rzeczywisty `data.overview.<stat>.all.{home,away}` z null w niektórych okresach; kod wymaga `periods.full_time` lub `period=full_time` i `home/away` na poziomie wejścia. Potwierdzone w R11c, [stats](https://soccer-data.co/docs/reference/matches/stats). Zachować walidację pełnego meczu bez dogrywki, null != 0, liczby nie bool, właściwe powiązanie ID, nie wymyślać pola period.
4. [Lineups](https://soccer-data.co/docs/reference/matches/lineups) `data.type=played`, `data.home.id`, `data.away.id`, `starting_xi`. Kod oczekuje `type` wewnątrz strony. Sprawdzić ID obu drużyn i 11+11, nadal retrospective.
5. [Shotmap](https://soccer-data.co/docs/reference/matches/shotmap): `match_id`, `event.home_team_id/away_team_id`, `data[]` tablica, `team_id`, `expected_goals`, `minute`, `meta.is_final` zamiast obiektu `data.shots`, `side`, `xg`, `period`; nie uznawać niepotwierdzonego okresu ani tolerancji za prawidłowe. Zablokować fazę, jeśli nie można dowieść regulaminowego czasu i definicji, zachować precyzję źródła, sprawdzić own goal/shootout. Nie uruchamiać teraz shotmap na żywo.
6. [Rate limits](https://soccer-data.co/docs/concepts/rate-limits): oficjalnie znane `X-RateLimit-Limit/Remaining/Reset` (minuta) i `X-Daily-Quota-Limit/Remaining/Reset` (doba UTC) — udokumentowane, ale nie odczytane na tym koncie; po dopasowaniu parsera zaproponować jeden osobno zaakceptowany test nagłówków bez ujawniania klucza. Zachować fail-closed, 50/800/30, stale/cache, blokadę i księgę prób; nie fabrykować salda.
7. Dodać automatyczne **offline** tworzenie manifestu importu dla konkretnych `~/KB3/private/soccer-coverage-*.json` i `soccer-pilot-*/{23-24,24-25,25-26}-{list,detail,stats,lineups}.json` z lokalnych plików; wykrywać konflikty i niepełne paczki, nie powtarzać API. Pilot wcześniej miał zapytanie list tylko z season_id/status/per_page=1; nie twierdzić, że wysłał competition_id/page, zachować rzeczywiste parametry/provenance, osobno klucz kanoniczny dla deduplikacji. Zsyntetyzować testy wg dokumentowanego wire shape, nie publikować raw. `plan` i import lokalny mają przyjąć istniejące 1+12 plików oraz podać liczebności i kwarantannę, a nie wymagać od właściciela ręcznego przepisywania ID. Wymagać odbioru na telefonie przed collect.

Poprawki w **tym samym PR #228**, bez ponownego pisania mechanizmów, bez live calls i bez merge; synchronizacja zmian rejestru main, raport testów offline z rzeczywistym kształtem odpowiedzi, nowe krótkie polecenie instalacyjne/offline oraz odrębny plan odbioru limitów. Nie zmieniano produkcji ani nie wykonano wywołań przez asystenta. R11d: implementacja prototypu zakończona, **odbiór NEGATYWNY (wire contract)**; nie powtarzać R11a-c.

### Poprawka 7 niezgodności w PR #228 — weryfikacja offline

Wersja po przeglądzie obsługuje format katalogu, list i szczegółów z wynikiem regulaminowym, stats `overview.*.all`, lineup typu `played`, format shotmap oraz oficjalne nazwy nagłówków minutowych i dobowych. Faza shotmap jest zablokowana do potwierdzenia zakresu i definicji, w tym samobójów i serii karnych. Import odnajduje pliki R11b/R11c lokalnie, zachowuje rzeczywiste parametry zapytania próbki oraz oddzielny klucz deduplikacji. **PASS offline — 29 testów kolektora i 14 istniejących testów pilota oraz watchdoga.** Syntetyczna paczka 1+12 przechodzi i jest idempotentna. Zero wywołań Soccer Data API. PR pozostaje otwarty. Odbiór na telefonie i jeden odrębnie zaakceptowany test limitów opisuje [instrukcja UserLAnd](KB3_R11D_SOCCER_DATA_USERLAND.md).

## Aktualizacja 16.12.2026 — dostęp Soccer Data Pro i kierunek lokalny

- Właściciel poinformował, że ma dostęp API do **Soccer Data Pro**. Nie kupować kolejnej subskrypcji ani generować nowego klucza bez potrzeby. Plan i rzeczywiste limity jeszcze niezweryfikowane; autoryzacja potwierdzona (R11a); żadnego klucza nie pozyskano do czatu ani repozytorium.
- Kierunek rekomendowany po rozmowie: Local First na OPPO Find X9 Pro (UserLAnd): dane, obliczenia, trening lekkich modeli, prognozy, rozliczenia i panel lokalnie. Brak nowego serwera/VPS; GitHub głównie kod i dokumentacja. Pełne przeniesienie obecnych zadań GitHub Actions wymaga odrębnego planu, weryfikacji bibliotek ARM64 i odbioru ciągłości; nie wyłączać działających workflow na tym etapie.
- Następny etap R11a: lokalny sekret w `~/KB3/private/soccer-data.key` (tryb 0600, bez Git i logów); pojedynczy test GET `https://api.soccer-data.co/v1/competitions?per_page=1` z nagłówkiem `X-Api-Key` zgodnie z [dokumentacją](https://soccer-data.co/docs/authentication). Klucz wprowadza właściciel lokalnie, bez echa. HTTP 200 potwierdza autoryzację, nie pełne pokrycie ani plan. Test wykonany przez właściciela na OPPO/UserLAnd 16.12.2026 o 21:41 CET: screenshot `HTTP: 200` oraz `SOCCER DATA API: OK`, skrypt zakończył się bez błędu; zapis lokalnego sekretu potwierdzony pośrednio przez wykonanie skryptu. Nie pobrano ani nie ujawniono klucza. R11a ZAKOŃCZONY.
- R11b: po potwierdzeniu dostępu i akceptacji limitu pilotażu mapowanie lig/sezonów, izolowany prywatny cache i mała próbka Ekstraklasy 2023/24–2024/25 oraz meczów wspólnych; sprawdzić xG, sędziów, absencje, statystyki. Rozdzielić identyfikatory źródeł, definicje, czasy dostępności, koszty zapytań. Nie nadpisywać bazy PitchAPI, nie zmieniać budżetu innych źródeł, modeli, formalnych gate ani writera. Brak automatycznej integracji produkcyjnej; surowe dane nie trafiają do publicznego GitHub.
- Stan: **dostęp, autoryzacja, katalog i pilot trzech meczów potwierdzone; integracja lokalna oczekuje**. Wstępny pilot zamiast kolejnego zakupu.

### R11b — katalog pokrycia Ekstraklasy potwierdzony (16.12.2026)

Jedno zapytanie do katalogu pokrycia Ekstraklasy: `GET /v1/coverage/leagues/competition_lvmv7dytkozr` (ID potwierdzone w [katalogu dostawcy](https://soccer-data.co/competitions/ekstraklasa), [schemat](https://soccer-data.co/docs/reference/coverage/league)). Zapis prywatnej odpowiedzi na telefonie, wynik liczbowy: sezon, liczba zakończonych meczów oraz pokrycie team_stats, xg, lineups, player_stats dla sezonów 2022/23–2026/27. Pokrycie katalogowe nie dowodzi uprawnienia do faktycznego odczytu ani poprawności indywidualnych obserwacji. Następnie próbki rzeczywistych meczów, kontrola limitu i licencji; nie pobierać hurtowo przed weryfikacją. Na razie bez zmian kodu, modeli, writera, workflow i istniejących danych.

**Wynik wykonania na OPPO/UserLAnd, 21:43 CET (zrzut właściciela, `COVERAGE: OK`):**

| Sezon | Finished | Team stats | xG | Lineups | Player stats |
|---|---:|---:|---:|---:|---:|
| 20/21 | 240 | 238 | 0 | 240 | 240 |
| 21/22 | 306 | 306 | 0 | 306 | 306 |
| 22/23 | 306 | 305 | 305 | 305 | 305 |
| 23/24 | 306 | 305 | 305 | 306 | 306 |
| 24/25 | 306 | 306 | 306 | 306 | 306 |
| 25/26 | 306 | 306 | 306 | 306 | 306 |
| 26/27 | 160 | 160 | 160 | 160 | 160 |
| Razem | 1930 | 1926 | 1382 | 1929 | 1929 |

Pokrycie deklarowane przez autoryzowany endpoint, nie dowód odczytu wszystkich meczów w planie Pro. 23/24 + 24/25: 612 zakończonych, 611 ze stats i xG, potencjalne uzupełnienie braków; 22/23 dodatkowo 305 xG w katalogu. Zapis prywatnej odpowiedzi na telefonie `~/KB3/private/soccer-coverage-*.json`. Nie sumować z PitchAPI przed deduplikacją. R11b katalog ZAKOŃCZONY.

**R11c — pilot próbkowy ZAKOŃCZONY:** maks. 12 GET, po jednym zakończonym meczu z sezonów 23/24, 24/25, 25/26 (ostatnie spotkanie wg domyślnego sortowania), każdy: lista jednego meczu, szczegóły (tożsamość, czas, wynik 90 min, sędzia), `/stats` (faule, rożne, żółte, czerwone, strzały, celne, xG), `/lineups` (typ, liczba XI). Użyć ID z lokalnego receipt coverage, zapisać tylko lokalne odpowiedzi i czasy odczytu; brak zawodników/absencji i shotmap w pierwszym pilocie. Archiwalna lineup `played` nie jest dowodem wiedzy przed kickoff. Stop przy HTTP 401/403/429 lub błędzie, brak retry; nie modyfikować produkcji. Po weryfikacji próbki porównanie wspólnego meczu PitchAPI i analiza budżetu, zanim zacznie się hurtowe pobieranie.

### R11c wynik 16.12.2026 21:50 CET — 12/12 wywołań, PILOT: OK

Zrzut właściciela z UserLAnd potwierdza odczyt 3 zakończonych meczów (po jednym w sezonach 23/24, 24/25, 25/26), 3/3 z kompletem obu stron w 7 sprawdzonych polach: fouls, corner_kicks, yellow_cards, red_cards, total_shots, shots_on_target, expected_goals; 3/3 sędzia i 11+11 starting XI `played`. Łącznie 12 GET, bez błędów; dane lokalnie w `~/KB3/private/soccer-pilot-*`. To dowód dostępu do tych trzech meczów/endpointów w tych sezonach, nie weryfikacja statystyk względem PitchAPI, uprawnień do wszystkich meczów, szerszych statystyk zawodników, historii kontuzji ani formalnego PIT. W szczególności nie rozstrzyga definicji drugiej żółtej, kartek ławki i zgodności xG z shotmap. Nie ponawiać autoryzacji, katalogu ani identycznej próbki. W rejestrze publicznym wyłącznie agregaty; nie publikować raw ani wartości wierszy dostawcy.

### R11d — kolejny etap: lokalny, testowalny kolektor i porównanie (zadanie dla Codex)

- Code search 16.12: brak istniejącej integracji Soccer Data w indeksowanym kodzie, **jest istniejący `scripts/kb3_secondary_source_pilot.py`** z manifestem NED/POL do 30 meczów i `strict_match()` (read-only, licencja, ręcznie zweryfikowany crosswalk, liga/sezon/obie drużyny, wynik 90 min, UTC ±15 min, semantyka yellow); także `scripts/kb3_historical_pitchapi_backfill.py`, `scripts/kb3_history_readonly_quality_gate.py`, istniejące research bazy i raporty. Nie tworzyć duplikatu tych mechanizmów. Zweryfikować current main i wcześniejsze PR przed zmianą.
- Zadanie implementacyjne: w osobnym PR przygotować **wyłącznie lokalny adapter/collector Soccer Data**, Python stdlib (ARM64 UserLAnd bez dodatkowych zależności), domyślnie offline/dry-run, korzystający z proponowanego katalogu `~/KB3/private/soccer-data/` lub jawnie wskazanego prywatnego katalogu (poza repo), z `~/KB3/private/soccer-data.key`. Zaimportować istniejące lokalne pliki coverage/pilot z zachowaniem provenance; nie dublować wywołań ani nie fabrykować `observed_at` (dla dotychczasowych plików oznaczyć odczyt potwierdzony tylko pośrednio / timestamp pliku, brak pewnego czasu publikacji). Osobne niezmienne raw/receipts z SHA256, UTC, status, ścieżka endpointu bez sekretu, walidacja identyfikatorów oraz dziennik budżetu; atomowy checkpoint, idempotencja, wznowienie po przerwaniu Android, brak wycieku sekretów/treści, twardy single-writer lock. SQLite/cachowanie prywatne, jawna kwarantanna sprzeczności.
- Lokalny `plan` bez sieci ma wyliczać zakres i koszt na podstawie coverage, kontrolować klucz tylko podczas jawnego `collect`; paginacja maks. 100 i stop na meta.total_pages. Pierwsze zakresy POL 23/24 i 24/25; 25/26 jedynie próbka wspólna do porównania. Kolejność: terminarze i stats, później szczegóły (sędzia), shotmap, składy po potwierdzeniu budżetu/definicji. Brak automatycznego pobrania innych lig, rynku odds i przyszłych meczów. Nie pobierać chronionego TEST (ENG 2026/27). Nie zastępować PitchAPI ani nie scalać bez zweryfikowanego crosswalk. Wykorzystać istniejące `strict_match`/quality gates, z osobnym protokołem dla pozostałych pól i xG (różny model xG; wewnątrz jednego źródła porównać shotmap vs stats, tolerancję uzasadnić; przy odchyleniach brak automatycznego nadpisania). Brak historycznego first-published => RETROSPECTIVE RESEARCH, nie formalny PIT.
- [Oficjalne limity](https://soccer-data.co/docs/concepts/rate-limits): Pro 1000/dobę UTC, 60/min; odczytywać rzeczywiste nagłówki limitów, fail-closed przy nieznanym/wyczerpanym limicie, 401/403/429; liczyć wszystkie próby także błędne; konserwatywny proponowany własny limit do 800 prób/dobę i do 30/min, nie przekraczać łącznego rzeczywistego salda, pierwszy odbiór maks. 50 jawnie zaakceptowanych prób (nie oznacza autoryzacji uruchomienia). Brak automatycznego upgrade, płatnego przekroczenia i auto-schedule, nie używać wielu kluczy w celu ominięcia kwoty. Plan bazowy dwa sezony to 8 stron list (306+306 przy 100/page) + do 612 stats, mniej gdy reuse; pełniejsze dane cztery endpointy/mecz do ok. 2456 wywołań łącznie, orientacyjnie 4 doby przy budżecie 800, w zależności od braków, retry, limitów. Najpierw potwierdzić warunki prywatnego przechowywania/modelowania i faktyczne konto.
- Testy offline wyłącznie syntetyczne: budżety per UTC/day/min, stop 401/403/429, retry niezbędny z limitem i bez pętli, przerwanie/wznowienie, dwa procesy, brak podwójnego pobrania/rejestru, pagination, null vs zero, typ home/away/period, uszkodzony JSON, zgodność i brak identyfikatora, brak leaków klucza i chronionych danych. Dostarczyć raport offline PASS, PR bez automatycznego merge/uruchamiania provider calls, krótkie polecenie UserLAnd `plan` i proponowane `collect` do późniejszego odbioru. Bez zmian działających modeli, A8/A9, writera, workflow, gate, kluczy i produkcji. **R11d — poprawiona implementacja i testy offline.** Odbiór na telefonie pozostaje otwarty.

## 1. Ustalenia i ograniczenia właściciela

- Cel: większa sprawdzona skuteczność i wiarygodność prawdopodobieństw, dzienna zakładka **TOP KB3** w panelu. Priorytet piłka nożna i rynki użyteczne: 1X2, podwójna szansa, bramki, BTTS, faule, kartki, rożne, strzały; pozostałe tylko po weryfikacji kontraktów rynkowych.
- TOP: przed kickoff, dzień Europe/Warsaw, proponowany próg prawdopodobieństwa 67% (nie udokumentowana trafność ani ocena 67/100), sprawdzenie zgodności kierunków modeli, maks. 3 propozycje na mecz, bez wymuszania liczby. Kurs >=1,20 tylko jeśli realny, zweryfikowany dla dokładnego rynku, bukmachera, linii, okresu i selekcji. Bez kursu osobna lista badawcza, nie lista zweryfikowanych ofert. Nie traktować korelacji między rynkami jako niezależnych zdarzeń.
- Telefon OPPO Find X9 Pro + Android/UserLAnd pozostaje jedynym aktywnym writerem A8/A9. Trening challengerów docelowo lokalnie w izolacji; cięższe eksperymenty wyłącznie po pomiarach wydajności, bez nowego VPS i bez restartu writera w trakcie odbioru ciągłości. Model, parametry, budżety, chroniony TEST i niezmienne księgi nietknięte.
- Soccer Data Pro: właściciel zgłosił posiadanie dostępu; brak zgody na dodatkowe zakupy lub płatne wywołania poza uzgodnionym pilotem. Pierwsze prace offline. Korzystać z aktualnych źródeł i istniejących kontraktów; nie duplikować kodu/research PR. P0 rozliczenia i odbiór #226 oraz #227 nadal priorytetem. Nie obchodzić guardów.
- Do czasu dowodu na niezależnych zamrożeniach każdy nowy model/zmiana wagi/kalibrator jest RESEARCH/SHADOW. Brak automatycznej promocji Championa.

## 2. Inwentaryzacja danych (potwierdzony punkt odniesienia)

Odczyt [raportu 16.12 — 7688 obserwacji](../data/pit_sidecar/historical_multistat/2026-12-16/run-49816880588-1-summary/ROLLING_AFTER_RECHECK.json) i [podsumowania pozyskania](../data/pit_sidecar/historical_multistat/2026-12-16/run-49816880588-1-summary/ACCELERATED_CAPTURE_REPORT.json): 9038 zindeksowanych zakończonych meczów; 7688 z obserwacjami statystyk; 1350 bez statystyk; 6841 zweryfikowanych xG w archiwum retrospektywnym; 847 niezweryfikowanych (w tym 846 rozbieżności shots vs stats). 8 krajowych lig (BEL/ESP/FRA/GER/ITA/NED/POL/TUR) + UCL.

| Pole obu drużyn | Kompletne rekordy |
|---|---:|
| Faule, rożne, strzały ogółem/celne/niecelne, czerwone kartki | po 7688 |
| Żółte kartki (po badawczych overlay recheck) | 7264 |
| Zweryfikowane xG | 6841 |
| Pozostałe: spalone, obrony, podania, przechwyty, strzały z pola karnego i spoza | dostępne w raporcie źródłowym |

| Pary obu drużyn z pełnym oknem | last5 | last10 | last15 |
|---|---:|---:|---:|
| Core (strzały, faule, rożne, żółte kartki) | 5583 | 4566 | 3740 |
| Zweryfikowane xG | 2117 | 685 | 224 |

Dane są **retrospektywne badawcze**, bez potwierdzenia oryginalnego czasu publikacji wszystkich historycznych wartości. Nie certyfikują stricte PIT. UCL ma ograniczone pokrycie pełnych okien (10 core5/284), POL: 374 obserwacje, 228 core5, 69 xG5; brak katalogu POL 2023/24 i 2024/25 wg istniejącego raportu. Oddzielać sezony i dostawców, bez uzupełniania braków zerami.

Inne rozłączne zakresy dowodów, **nie sumować ksiąg**:
- M0 trzy ligi: manifest prywatny po migracji 172 prognozy / 169 rozliczeń / 3 pending; odzysk obserwacji 16.12 i pierwszy naturalny cykl otwarte.
- M0-720 8 lig: [receipt 16.12](../data/pit_sidecar/m0_720_eight/2026-12-16/settle-034559295589/RECEIPT.json) 431 rozliczeń / 63 oczekujące; oddzielne FIT/HOLDOUT i gate.
- A8/A9: potwierdzone 636 frozen / 364 settled / 272 pending rano 16.12; zapisy rynku, nie niezależne mecze. Odczyt słownika 19:28: 169 nazw, 148/148 drużyn z ledgeru, 37 dojrzałych pending, 36 potwierdzonych finished w cache, 0 statystyk w odpowiednich receipts, 0 provider calls. Nie przesądza, że dostawca w ogóle nie ma tych statystyk. Odbiór nazw w panelu jeszcze należy potwierdzić.
- [Step17 16.12](../data/pit_sidecar/step17_native_xg_eight/2026-12-16/XG_READINESS_RECEIPT.json): 197 zweryfikowanych xG prospektywnego źródła, 0/31 pełnych par xG last5, 31/33 calls; kolekcja priorytetowa 0 prób (UTC_DAY_MISMATCH). #226 naprawa publikacji kolejki wymaga naturalnego odbioru. 33 to wewnętrzny limit konkretnego workflow, nie dowód limitu dostawcy/konta.
- [Ablacja xG5 na 627 tych samych meczach](../data/audits/step17_xg5_ablation/STEP17_XG5_ABLATION_49758837204_1.json): bez xG 50,24% top1, Brier sum3 0,613614, LL 1,024370; z xG 49,12%, Brier 0,613956, LL 1,025323; ECE5 niższe z xG. Badanie retrospektywne, nie sukces produkcyjny. Nie powtarzać identycznej ablacji w nowym kodzie.

## 3. Istniejące mechanizmy i kolejność prac

Poisson i Negative Binomial (A8/A9), M0, Elo-only, CatBoost no-xG działają/badawczo zbierają porównania; V3-R, xG5 i ensemble wciąż badawcze/zależne od danych. Wykorzystać istniejące narzędzia audytu, kalibracji, freeze, last5/10/15, ledger rynkowy, split i porównania; **nie duplikować** #181, #190, GATE16/GATE17, historycznych badań V3-R, testów i mapowania.

| ID | Zadanie | Stan / zależności |
|---|---|---|
| R00 | Stabilność i rozliczenia: źródło + kolejka + zachowanie historii | W TRAKCIE w rejestrze głównym; odbiór naturalny, nie powtarzać migracji |
| R01 | Audyt 7688 historycznych obserwacji + dostępność przy rzeczywistych cutoff; kontrola chronionego TEST i definicji | DO ZROBIENIA — rozszerzyć istniejący audyt, zero API; zidentyfikować braki per liga/rynek/okno |
| R02 | Wspólny zbiór cech chronologicznych (core5/10/15, home/away, siła rywala, forma) | DO ZROBIENIA — wykorzystać istniejące cechy V3-R, bez redefinicji |
| R03 | TOP KB3 — oddzielna wersjonowana warstwa prezentacji read-only | DO ZROBIENIA — stopniowo, bez zmian prognoz; warunki z sekcji 1, jawny status kalibracji i brak kursu |
| R04 | Dixon-Coles + referencyjny dwuwymiarowy Poisson i regresja logistyczna | KANDYDAT — najpierw sprawdzić istniejący code search, potem warianty na wynikach; osobny challenger bramkowy |
| R05 | Hierarchiczny model count (Poisson/NB, częściowe współdzielenie parametrów lig/drużyn, home/away) | KANDYDAT — A8/A9 oddzielnie: faule, kartki, rożne, strzały; per rynek, braki jawne, dopiero później sędzia |
| R06 | LightGBM, porównawczo XGBoost na tych samych cechach i podziale | KANDYDAT — alternatywy do istniejącego CatBoost, najpierw proste baseline'y; nie zmieniać champion |
| R07 | Dynamiczna siła drużyn, decay i korekta siły przeciwników | KANDYDAT — rozszerzyć istniejącego Elo, nie implementować od zera |
| R08 | Ensemble i selektor per liga/rynek, z regularizacją wag | ISTNIEJĄCY PROTOTYP — najpierw jednolity paired benchmark; żadnych wag dopasowanych na holdout/test |
| R09 | Kalibracja sigmoid/Platt, temperature (M0 już ma wersję) i izotoniczna | ROZSZERZENIE ISTNIEJĄCEGO — tylko uzasadniona liczebność, rozdzielone fit/holdout, bez autozmian |
| R10 | Wykrywanie niepewności, drift, korelacje i ochrona przed przeciekiem | ROZSZERZENIE ISTNIEJĄCEGO — analizować też coverage i selekcję TOP; nie liczyć zależnych rynków jako niezależnych |
| R11 | Rozbudowa danych: sędziowie, składy, absencje, statystyki za 90 minut, xG/advanced, rest days | DO AUDYTU — najpierw aktualny PitchAPI; Soccer Data Pro — dostęp zgłoszony, lokalny pilot przed wdrożeniem |
| R12 | Zweryfikowane historyczne i przedmeczowe ceny, szczególnie Superbet.pl/STS | DO AUDYTU — istniejący OddsPapi MultiModel, legalny współdzielony dostęp, limit, dopasowanie tożsamości i czasu |
| R13 | Prospektywny benchmark champion/challenger, osobne niezmienne prognozy | WYMAGANY — identyczne mecze i cutoff, prequential/walk-forward, Brier/LL, reliability, coverage, trafność, CI klastrowane po meczu/tygodniu; ROI jedynie chronologicznie zweryfikowane kursy z symulacją, nie gwarancja skuteczności |
| R14 | Kontrolowana decyzja o promocji i integracji TOP | ZABLOKOWANE do dowodów, ręczna decyzja, bez ingerencji w działający writer przed odbiorem |

Kolejność: R00 i R01, następnie R02/R03 badawczo, R04/R05/R06/R07, R08–R10, R13, dopiero R14. R11/R12 po audycie istniejących źródeł równolegle jako badanie dostępności, nie płatne pobieranie. Oceniać trafność przy identycznym pokryciu oraz ilu przypadków filtr TOP odmawia, nie optymalizować wyłącznie trafności. Istniejące GATE16/17 i 15/29 pozostają bez zmian.

## 4. Rozpoznanie dostawców, 16.12.2026 (oficjalne informacje, nie test konta)

### A. PitchAPI — pierwszy wybór: obecne źródło

- [Aktualny cennik](https://pitchapi.dev/pricing): Free 15 000 req/dzień, bieżący + poprzedni sezon; Pro 4,99 EUR/miesiąc + VAT, deklarowany brak dziennej kwoty, limit trwały 2400 req/min i dostęp do archiwum w ramach faktycznego katalogu (globalnie do 2021); Data 9,99 EUR/miesiąc + VAT z eksportem. Dostawca deklaruje konta sprzed uruchomienia płatnych planów zachowujące **Pro permanentnie**. Nie wiemy, jaki jest stan konkretnego konta właściciela, więc zweryfikować panel/metadata limitów przed zmianą.
- [Dokumentacja](https://pitchapi.dev/docs) / [bulk exports](https://pitchapi.dev/docs/exports): 16 datasetów NDJSON/Parquet, w tym matches, team/player stats, shots, events, lineups, advanced, heatmaps; 25 zadań eksportu/dzień, 7 dni retencji jobów, limit 2 GiB/plik. Przydatne do hurtowego uzupełniania archiwów za zgodą; nie omijać ograniczeń, licencja/kwoty wspólne dla konta.
- [Ekstraklasa](https://pitchapi.dev/leagues/ekstraklasa-poland): katalog deklaruje tylko 2025/26 i 2026/27 (612 spotkań), a nie wcześniejsze sezony. Zmiana planu nie tworzy brakujących danych. Dokumentacja lineups odróżnia składy prognozowane od potwierdzonych. Nie potwierdzono kompletnej historii absencji, sędziów ani kursów bukmacherskich.
- [Warunki](https://pitchapi.dev/terms): deklarują możliwość badań, przechowywania i publikacji pochodnych; mimo tego zachować istniejące prywatne archiwum. SDK/endpoint i nazwy pól sprawdzić w izolacji (stare piny nie muszą obsługiwać nowych eksportów).

**Wniosek:** najpierw weryfikacja rzeczywistego planu i nowej oferty oraz budżetu całego konta, nie zmieniać automatycznie limitu 33. Data za 9,99 EUR/mies. może ułatwić pozyskanie historii bez tysięcy pojedynczych zapytań, ale nie rozwiąże braku starych sezonów POL, PIT, tożsamości ani definicji.

### B. Soccer Data (soccer-data.co) — najbardziej interesujący drugi dostawca do pilotażu

- [Pro i pozostałe plany](https://soccer-data.co/pricing): Pro 4,99 USD pierwszy miesiąc, potem 19 USD/mies., 1000 req/dzień, 5 lat historii; Growth 70 USD/mies., 3000 req/dzień i 10 lat; Business 120 USD/mies., 10 tys./dzień i 10 lat. Ceny deklarowane, faktyczna należność i podatki na stronie płatności, automatyczne odnowienie do weryfikacji.
- [Zakres danych](https://soccer-data.co/docs/introduction): wyniki, statystyki meczowe i zawodników, mapy strzałów xG, składy, sędziowie oraz [absencje/zawieszenia](https://soccer-data.co/docs/reference/teams/injuries). [Statystyki meczu](https://soccer-data.co/docs/reference/matches/stats) rozróżniają obie strony i okresy, w tym faule, rożne, kartki, strzały ogółem/celne, null. [Sędzia](https://soccer-data.co/docs/reference/matches/referee) możliwy do powiązania z meczem — historyczna kariera sumaryczna zawiera późniejsze mecze, zakaz użycia jako historycznej cechy bez odtworzenia cutoff.
- [Katalog rozgrywek](https://soccer-data.co/competitions), [Ekstraklasa](https://soccer-data.co/competitions/ekstraklasa) (14.12.2026): statystyki 2020/21–2026/27, xG od 2022/23; dla brakujących 2023/24 99,7% mecze z xG i 2024/25 100% wg deklaracji dostawcy; 306 spotkań w każdym z tych dwóch sezonów. Pro deklaruje 5 lat, sprawdzić realny dostęp. To kandydat do uzupełnienia 612 spotkań katalogowych POL, nie gwarancja 612 poprawnych wierszy. Pokrycie faktyczne wszystkich pól, sędziów/absencji oraz źródłowe definicje wymaga próbki na 9 zakresach.
- [Kursy](https://soccer-data.co/docs/reference/odds/prematch): Bet365, Paddy Power, BetMGM UK, Pinnacle i Betfair Exchange (zależnie od meczu), starsze przeważnie tylko kursy zamknięcia od jednego operatora, opening od 2026/27. Brak potwierdzenia Superbet.pl/STS; nie uznawać ceny zamknięcia za cenę znaną dawniej niż faktyczny cutoff. 
- [Warunki](https://soccer-data.co/terms): dozwolone prywatne przechowywanie i pochodne analizy/model outputs przy spełnieniu warunków; zakaz redystrybucji surowych danych. Zachowanie i dalsze wykorzystanie po zakończeniu opłaconego planu zależy od utrzymania otwartego konta; zamknięcie konta kończy licencję. Przed hurtowym pobraniem potwierdzić warunki treningu, prywatnego backupu i długotrwałego użycia; do publicznego GitHub wyłącznie agregaty/pochodne i bez surowych danych. Źródło nie zostało jeszcze przetestowane ani niezależnie zweryfikowane.

**Wniosek:** Pro jest najciekawszym tanim kandydatem na dodatkowe źródło Ekstraklasy, sędziów, absencji i historycznych statystyk. Właściciel zgłosił posiadanie dostępu; pilot po lokalnym teście i uzgodnieniu budżetu, nie zastępować PitchAPI bez porównania jakości.

### C. Sportmonks — rozbudowane, ale droższe

- [Cennik](https://www.sportmonks.com/football-api/plans-pricing/): Starter 29 EUR/mies. 5 lig, Growth 99 EUR/mies. 30 lig (79 EUR/mies. przy rocznym rozliczeniu); można sprawdzić koszt dodatkowych lig, historyczny dodatek od 29 EUR jednorazowo za dostęp sprzed standardowego trzysezonowego okna. [xG Basic](https://www.sportmonks.com/football-api/xg-data/) 15 EUR/mies. w rozliczeniu rocznym, xG po meczu wystarcza do naszych prognoz prematch; Advanced 159 EUR/mies. w rozliczeniu rocznym niepotrzebny. Wszystko przed VAT; dokładny koszt konfiguracji 9 zakresów w koszyku, bez sumowania miesięcznych i rocznych stawek jako jednolitej oferty. Trial 14 dni ma automatyczne obciążenie po terminie jeśli nie anulowany.
- Dane meczowe, sędziowie, kontuzje, zawieszenia, składy, zawodnicy. **[Lista xG](https://docs.sportmonks.com/v3/tutorials-and-guides/tutorials/expected/coverage) nie wymienia Ekstraklasy**, a strona xG deklaruje historię od 2024. Nie założyć, że zakup doda xG POL lub wcześniejsze sezony. Potwierdzić dostęp per liga/season.
- [Premium historical odds](https://docs.sportmonks.com/v3/endpoints-and-entities/endpoints/premium-odds-feed/premium-pre-match-odds/get-all-historical-odds) retencja tylko do 7 dni po rozpoczęciu; nie zastąpi wielosezonowego archiwum. Przed zakupem zweryfikować listę bukmacherów i rynków.

### D. Pozostali

- [API-Football](https://www.api-football.com/pricing) Pro 16 USD/mies. + VAT, 7500 req/dzień; statystyki, wydarzenia, składy i kontuzje, lecz nie potwierdzono odpowiedniego xG, pokrycia/definicji w naszych ligach ani PIT. [Dokumentacja](https://www.api-football.com/documentation-v3) deklaruje jedynie 7 dni historii kursów przedmeczowych. W KB3 wcześniej wycofany jako główne źródło — ewentualnie ponowna ocena celowego dodatku, bez automatycznego powrotu.
- [Sportradar Soccer Extended](https://developer.sportradar.com/soccer/docs/soccer-api-vs-soccer-extended-api) / [pokrycie per sezon](https://developer.sportradar.com/soccer/docs/soccer-ig-data-coverage-tiers): rozbudowane dane zdarzeń (w tym xG), ale warstwy pokrycia i wycena indywidualnie; nie uzasadniono kosztu w prywatnym projekcie.
- [Opta/Stats Perform](https://www.statsperform.com/faqs/stats-perform-faqs-betting/) standardy zdarzeń, zaawansowane dane i produkty B2B. Oferta indywidualna; nie jest źródłem gwarantowanych cen Superbet/STS (provider nie publikuje kursów). Nie kupować bez pisemnie potwierdzonego zakresu i kosztu.

### E. OddsPapi — istniejący w MultiModelu

[Dokumentacja cen historycznych](https://oddspapi.io/en/docs/get-historical-odds), [FAQ](https://oddspapi.io/en/faq), [katalog](https://oddspapi.io/en/coverage). Oficjalna FAQ deklaruje historyczne ceny również na Free, niezużywające kwoty; **sprawdzić rzeczywiste konto/kontrakt, wersję endpointu, daty i bukmacherów, nie omijać istniejących limitów 200/250 i nie wykonywać dodatkowych wywołań bez zgody**. Superbet PL istnieje w aktualnym MultiModelu; STS nie potwierdzono. Najpierw legalne współdzielenie już zamrożonych danych oraz mapowanie identycznej tożsamości rynku. Nie traktować kursu z innego bukmachera jako ceny Superbet.

## 5. Kryterium zakupu/pilotażu (wymaga odrębnej decyzji)

1. Sprawdzić aktualny plan PitchAPI i wspólną kwotę konta; zweryfikować istniejący cache, braki per liga/rynek i definicje. **Nie kupować innego API, jeśli to samo źródło uzupełni braki.**
2. Soccer Data Pro — właściciel potwierdził posiadanie dostępu; uzgodnić budżet pilotażu i zweryfikować warunki odnowienia, licencję i limity. PitchAPI Data pozostaje opcją, jeśli główny problem to masowy eksport.
3. Reprezentatywna próbka 9 zakresów, priorytet POL 2023/24 i 2024/25, zaległe mecze A8/A9 z aktualnej prywatnej kolejki oraz wspólne kontrolne mecze PitchAPI: zachować oryginalne chronologiczne dowody; dokładne porównanie home/away, 90 min vs dodatkowy czas, status, czas, goals, faule, rożne, kartki (druga żółta, ławka), strzały ogółem i celne oraz xG (różny model dostawcy), składy/absencje/sędziowie. Przy rozbieżności kwarantanna, nie uśredniać i nie nadpisywać.
4. Sprawdzić rzeczywisty moment pierwszej publikacji wartości i wersje/korekty; jeśli brak pierwotnego PIT, tylko retrospektywne badania. Historyczny referee career/absencje/lineup snapshot nie mogą zdradzać przyszłości. Zapis nowych obserwacji przed kickoff w osobnym prywatnym archiwum. 
5. Raport kosztu: przyrost poprawnych unikatowych meczów, pokrycie 90 min i last5/10, liczba możliwych rozliczeń, koszt pozyskania, liczba wywołań, zakres uprawnień, dostęp po zakończeniu planu. Kontynuacja tylko dla realnej wartości względem istniejących danych, w dalszej kolejności test nowego modelu/cechy na rzeczywistych, porównywalnych prognozach. 

**Decyzja robocza (aktualizacja):** rozpocząć bez kolejnych zakupów. Zweryfikować istniejące PitchAPI i zgłoszony dostęp Soccer Data Pro, najpierw lokalnym testem i kontrolowanym pilotem, zwłaszcza dla brakujących sezonów Ekstraklasy i sędziów/absencji. Nadal potrzebne odrębne zweryfikowane kursy Superbet/STS. Nie potwierdzono jednego API zapewniającego wszystkie wymagane dane, ich historyczny PIT, rynki i operatorów w każdej lidze.
