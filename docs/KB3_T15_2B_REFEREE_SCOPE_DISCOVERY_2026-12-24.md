# T15.2B0 — Soccer Data Pro: siedem lig / niezależny audit A (24.12.2026)

**PUBLIC IDS VERIFIED / OFFLINE CACHE INVENTORY 5/5 PASS / OWNER B0 READ-ONLY RUN PENDING.** A zrealizowane 4/4 ID, 3 różne osoby, 5 HTTP z 5 (właściciel 01:15 CET), 7 historycznych meczów POL z ID łącznie z poprzednim pilotem. B0 niezależnie weryfikuje zachowany plan/receipt/raw/fixture/stats/kwoty i zgodność 4/3 z terminalem, bez ponawiania live. Nie przyznaje PIT ani model readiness.

## Publiczny katalog dostawcy (21.12 aktualizacja katalogu, odczyt 24.12)

Katalog [Soccer Data](https://soccer-data.co/competitions) i indywidualne strony krajowe podają identyfikatory oraz zasięg historyczny. Wszystkie siedem ma pokrycie statystyk 2023/24–2025/26 wg dostawcy. To nie jest potwierdzenie konkretnego uprawnienia, sędziego ani pełnych statystyk okresowych.

| Scope | Native Soccer Data competition ID | Finished wg publicznej tabeli 23/24; 24/25; 25/26 | Źródło |
|---|---|---|---|
| BEL | competition_e9jx9l3sjb54 | 320; 320; 321 | [Pro League](https://soccer-data.co/competitions/pro-league) |
| ESP | competition_ozwhqjc3z9ic | 380; 380; 380 | [LaLiga](https://soccer-data.co/competitions/laliga) |
| FRA | competition_7x8p84ket95z | 310; 310; 309 z 310 | [Ligue 1](https://soccer-data.co/competitions/ligue-1) |
| GER | competition_897d0j7x1ypu | 308; 308; 308 | [Bundesliga](https://soccer-data.co/competitions/bundesliga) |
| ITA | competition_oerg2ei7clgj | 380; 380; 380 | [Serie A](https://soccer-data.co/competitions/serie-a) |
| NED | competition_0ysw495fluac | 321; 321; 321 | [Eredivisie](https://soccer-data.co/competitions/eredivisie) |
| TUR | competition_2jvfa40madhe | 379; 342; 306 | [Trendyol Süper Lig](https://soccer-data.co/competitions/trendyol-super-lig) |

Różnice liczebności w BEL/FRA/GER/NED/TUR względem istniejącego zakresu PitchAPI są jawną bramką scope i potencjalnie różnego sposobu liczenia faz. Nie wnioskować o błędzie ani o tożsamości meczów z agregatów. Nie przenosić ID między providerami. ENG TEST nie należy do zakresu; żadnych fixture/raw ENG.

## B0 — odczyt bez API

Nowe `research/t15/kb3_t15_2b_cache_inventory.py` blob 0c5ae2dd103e253612c8a78d5745353099da62eb, runner `research/t15/run_t15_2b_cache_inventory.sh` 30f24f682621e2b3f41c46e4dd50c262681f452c, test `tests/test_t15_2b_cache_inventory.py` 53274226dcc0345fcb51d6f229b49c2a00e98d37. 5/5 offline tests (unique ids, season_map, conflict, exact scope list metadata, empty cache); bash -n PASS. Weryfikacja z prywatnego `approval.json` i bazy SQLite mode=ro/query_only; jawne zamknięcie połączenia. Wyłącznie weryfikacja A i metadata coverage/list `attempts/receipts/checkpoints` dla siedmiu exact competition IDs lub season IDs z accepted coverage; nie wnioskuje o kompletności przy alternatywnej ścieżce/nieznanych season IDs. Nie odczytuje klucza, nie zmienia ledgeru, nie wysyła raw danych ani identyfikatorów prywatnych. Oczekiwany `T15_2A_INDEPENDENT_READ_ONLY_AUDIT_PASS` + `T15_2B_CACHE_INVENTORY_PASS NO_PROVIDER_CALLS NO_TRAINING NO_PIT_CERTIFICATION`, lokalne rezerwacje i brak pending. Odbiór właściciela pending.

## B1/B2/B3 — propozycja kolejności po B0

1. B1: brakujące, dokładnie zmapowane coverage endpoints `/v1/coverage/leagues/{competition_id}` — maks. 7 +1 świeży quota probe (max 8 HTTP, jeśli wszystkie nieobecne; tylko po wyniku B0 i przypięciu planu); bez pobierania duplikatów, zachować istniejące guardy 800/30 i provider quotas 1000/60, lock i shared ledger, stop na błąd bez retries. Na podstawie [kontraktu coverage](https://soccer-data.co/docs/reference/coverage/league) zweryfikować sezonowe ID, historyczne pokrycie i zakres meczów. Nie trzeba odpytywać ogólnego katalogu competitions, IDs już publicznie potwierdzone.
2. B2: deterministyczny wybór max 3 unikalnych nowych meczów na ligę (21 łącznie), spośród jawnie dopuszczonych sezonów 23/24–25/26 i zgodnego zakresu 90 minut, na podstawie zaakceptowanych list. Przed pobieraniem przypiąć konkretne parametry i limit list HTTP po B1. Ustalić scope faz, nie wybierać po rezultacie albo statystyce; brak właściwego kandydata = jawny BLOCKED, nie uzupełniać arbitralnie. Jeśli stats Soccer Data nie istnieją, osobna decyzja o małej partii brakujących stats; PitchAPI match ID lub dane nie są automatycznie zgodne z Soccer Data. Nie obniżać kryteriów kwalifikacji.
3. B3: dopiero po zweryfikowaniu list, statystyk i niepowtarzanych targetów — maks. 21 detail GET + quota według osobnego, dokładnego planu; nie pobierać lineups/career/odds. Sprawdzić referee ID per league, weryfikację semantyki, identyfikacji i okresów. Próbki nie wystarczą do trenowania; T15.3 wymaga szerszych historycznych par, chronologicznych cutoff i odrębnego dowodu obsady przedmeczowej (T15.7).

W tej aktualizacji 0 nowych sport API (po 5 wcześniejszych A), bez fit, zmian P0/R13/Step17/Watchdog, budżetów, modeli, formalne 15/29.

## Odbiór właściciela 26.12.2026

**26.12.2026 — T15.2A niezależny audit PASS i T15.2B0 OWNER READ-ONLY PASS (zrzut terminala 05:10 CET).** 5/5 testów, 5 attempts A, 4 accepted details, 4 native referee ID, 3 distinct, 0 name-only/missing; ostatni receipt 995/55 to historyczny stan quota. B0: BEL/ESP/FRA/GER/ITA/NED/TUR wszystkie 7 pól inventory = 0 (w sprawdzanym zakresie metadata). Local binding True, day/minute reservations i pending 0, latest attempt/probe 200, provider UNKNOWN_NO_FRESH_PROBE. R13 PID 21260 działał w chwili odczytu; brak nowego dowodu P0/panelu i rozliczeń R13. Nie ponawiać A/B0. Asystent nie ma bezpośrednio prywatnych bytes; terminal potwierdza wynik runnera. T15.2B1: właściciel „Wykonuj następny krok”; przypięty plan max 8 HTTP (1 quota + 7 coverage), zero retry, bez list/stats/details/odds. [Plan i runner](KB3_T15_2B1_COVERAGE_2026-12-26.md). 53/53 offline testów PASS; realny UserLAnd run PENDING, wykonania sport API w tej aktualizacji 0. Bez zmian modeli/produkcji, formalnych bramek i pętli.
