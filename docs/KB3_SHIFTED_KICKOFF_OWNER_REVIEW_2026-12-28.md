# KB3 T16.4 N4 — przegląd mapowania właściciela i terminów, 28.12.2026 (Europe/Warsaw)

**OWNER_MAPPING_PASS (dowód terminalowy właściciela) / PUBLIC_OFFICIAL_CROSSCHECK 3 PLAYED + 2 FUTURE / NO_SETTLEMENT / NO_FIT.**

Kontynuacja [N4 fazy 2](KB3_T16_4_REPAIR_PHASE2_2026-12-28.md). Właściciel uruchomił w UserLAnd przypięty launcher commit `9d80c9c0c88212d4eabe7a864f79f77b18f3ea73`, blob `a8dfd373a67e4d9049e4946a241c19aea89bbca9`, plan SHA256 `b19fcb2c50d2407de0a6fdcf8461bfb8659d33306b4ec1526dd12d47737fb5b0`. Zrzut pokazuje `SHIFTED_OWNER_INVENTORY_PASS 5 BUNDLES 5 CASES` i `SHIFTED_OWNER_NATIVE_MAPPING_PASS 5 NO_SETTLEMENT NO_RESULT_LABEL_SELECTED`. Dla wszystkich pięciu `original_and_revised_identity_verified=true`, `official_result_verified=false`, `automatic_settlement_permitted=false`. Nie jest to niezależnie odtworzony w środowisku roboczym podpisany receipt. Nie pobrano prywatnego klucza.

## Przegląd pięciu przypadków

| Liga | Native match | Gospodarz – gość | Pierwotny UTC | Zmieniony UTC | Minimalny odstęp capture/proof przed wcześniejszym kickoff (pełne min) | Zewnętrzny status |
|---|---|---|---|---|---:|---|
| FRA | `m_1ronn6` | Auxerre – Paris FC | 2026-11-07T16:15:00Z | 2026-11-07T18:00:00.000000Z | 4411 | Oficjalny raport rozegranego meczu zgodny z wcześniejszym cross-check; review |
| FRA | `m_264TKg` | Paris Saint-Germain – Troyes | 2026-11-07T19:45:00Z | 2026-11-07T20:05:00.000000Z | 4621 | Oficjalny raport rozegranego meczu zgodny z wcześniejszym cross-check; review |
| NED | `m_26fCsN` | FC Twente – Sparta Rotterdam | 2026-12-12T19:00:00Z | 2027-02-05T17:45:00.000000Z | 9567 | Przyszły termin; bez wyniku |
| NED | `m_4fc4dD` | ADO Den Haag – Excelsior | 2026-12-06T15:45:00Z | 2027-02-05T20:00:00.000000Z | 8777 | Przyszły termin; bez wyniku |
| POL | `m_4dpQ5H` | Radomiak Radom – Wisła Kraków | 2026-11-21T19:15:00Z | 2026-11-21T19:45:00.000000Z | 8585 | Oficjalny raport rozegranego meczu zgodny z wcześniejszym cross-check; review |

Pierwotne forecast ID, chain, zegary, source pins i poprzedni snapshot z artifactu 18013958582 identyfikują wyłącznie badany przypadek, nie nowy snapshot. Wszystkie 5 spełnia arytmetyczny cutoff 90 min względem wcześniejszego kickoff. Nie oznacza to automatycznej akceptacji po zmianie terminu.

Oficjalne źródła publiczne, odczyt 28.12.2026: [LFP — oba terminy](https://www.lfp.fr/article/les-coups-d-envoi-de-aj-auxerre-paris-fc-et-psg-estac-troyes-decales), [Ligue 1 — raport kolejki](https://ligue1.com/en/articles/l1_article_6054-j10-les-enseignements-du-week-end-ligue-1-2026-2027), [Ekstraklasa — karta](https://ekstraklasa.org/mecz/3141ed0a-7da2-482a-8126-065afd29c91d/radomiak-radom-wisla-krakow/przeglad/) oraz [relacja z przebiegu meczu](https://ekstraklasa.org/mecz/3141ed0a-7da2-482a-8126-065afd29c91d/radomiak-radom-wisla-krakow/relacja/), [KNVB — Twente/Sparta](https://www.knvb.nl/nieuws/betaald-voetbal/competitiezaken/72702/speelrondes-22-tot-en-met-32-vriendenloterij-eredivisie), [KNVB — ADO/Excelsior](https://www.knvb.nl/nieuws/betaald-voetbal/vriendenloterij-eredivisie/72685/ado-den-haag-excelsior-naar-5-februari). Trzy historyczne wyniki z wcześniejszego cross-check 24.11 (blob `a40484caa0c93455b9ca916c30e8af8ed0a060e1`) są zgodne z oficjalnymi relacjami, które opisują rzeczywiste rozegranie, nie samą decyzję o walkowerze. Nie powtarzamy indywidualnych etykiet w nowym dokumencie, nie nadpisujemy poprzedniego audytu i nie twierdzimy, że źródła wykluczają każdą przyszłą decyzję administracyjną. Dwa NED mają datę 05.02.2027, dojrzałość wg zmienionego clock dopiero odpowiednio 20:45 i 23:00 UTC, jeśli termin się nie zmieni. Żaden wynik nie został wybrany z chronionego ledgeru.

## Decyzja i dalsza procedura

- 5/5 owner-reported native identity; 3/5 zgodne oficjalne relacje meczów historycznych, 2/5 przyszłe terminy. Usunięto jedną blokadę dowodową, nie kwarantannę.
- **0 nowych rozliczeń, 0 nowych TRAIN, 0 EVAL.** T16.4 nadal nie ma dowodu gotowości (ostatni zweryfikowany stan 0/8). Nie doliczać tych trzech już oglądanych meczów do niezależnego przyszłego TRAIN/EVAL. Brak nowego snapshotu liczbowego w tym przeglądzie.
- Oddzielny audytowalny proces ręcznego rozliczenia wymaga autentycznego receipt, aktualnego czasu odczytu wyniku (bez wstecznego datowania), porównania na aktualnym ledgerze, deduplikacji, ID-only ochrony HOLDOUT50/ENG i overlap, testów atomowości/idempotencji oraz oddzielnej zgody na zapis append-only. Bez obchodzenia guardu mismatched kickoff. Nie modyfikować oryginalnego freeze, wersji prognozy lub wcześniej zapisanych rozliczeń. Brak dowodu/zgody = nie rozliczać. NED nie rozliczać przed rzeczywistą dojrzałością.
- Wynik strukturalny: [review JSON](../data/audits/KB3_SHIFTED_KICKOFF_OWNER_OFFICIAL_REVIEW_2026-12-28.json). Nie wykonano dodatkowego sport API, dispatch/rerun, fit/promocji, zmian produkcyjnych danych, kodu, rejestru #201, budżetów ani P0/R13.
- T15.6C z górnej części zrzutu to odrębne wcześniej zarejestrowane badanie; NO_GO promocji i brak PIT pozostają aktualne, bez ponawiania.

