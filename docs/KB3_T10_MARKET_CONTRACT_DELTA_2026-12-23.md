# T10 — delta kontraktu rynków i semantyki rozliczenia, 23.12.2026

**T10_CONTRACT_AUDIT_COMPLETE_READ_ONLY_OPERATOR_EQUIVALENCE_BLOCKED.** Zadanie wykonane w zakresie audytu dokumentacji, kodu i już odebranych dowodów. Nie jest to aktywacja operatora, odbiór realnego pakietu ani certyfikacja bukmacherskiego rozliczenia. Nie ponowiono A6/A7/Step17 ani lokalnego odczytu prywatnej bazy. Punkt odniesienia: main `902f4788736b89b0055989b38fca55921705f7cc`. P0/R13 pozostają nietknięte, nowe wywołania sport API = 0, bez dispatch, zmiany modeli/fitów, budżetów lub ENG TEST.

## 1. Reuse poprzednich odbiorów

- [Audyt źródeł P2 i decyzja A z 01.12](KB3_P2_02_SOURCE_AUDIT_AND_NEXT_STEPS_2026-11-27.md) już identyfikuje definicje, ograniczenia i rozdzielenie native/operatora. Nie powtarzać audytu 7592 par, wcześniejszego audytu kartkowego ani odczytu szyfrogramów.
- [T04 — rzeczywisty wynik właściciela](KB3_T04_A7_LOCAL_RECEIPT_DELTA_2026-12-23.md): A6/A7 7329 wspólnych rekordów EXACT_REUSE, zgodne identity/values/receipts, zero konfliktów. 75 DB_ONLY (21 starszych, 54 sezon 26/27) z kompletem 4 pól obu stron, lecz bez dowodu A6 okresów dla tych ID. Pozostawić poza zamrożonym A7; nadal brak certyfikacji first-publication strict PIT i operatora.
- A6 7329/7335 to istniejący odbiór natywnego okresu (All i obie połowy), nie automatycznie zgodność z definicją operatora. R13 ostatnio zweryfikowane 7 rzeczywistych natywnych rozliczeń na 26 wpisów; to migawka właściciela z 23.12 11:53 CET, nie bieżący odczyt i nie rozliczenia Superbet. POL 306/306 zgodnych sum połów dla total_shots to odrębne źródło, nie dowód operatora.

## 2. Stan kontraktu w kodzie

| Target | Natywny klucz / adapter | Stan i pozostający dowód |
|---|---|---|
| fouls_called | fouls | Dane A6/A7; potrzebny dowód czy pole wyklucza advantage, przypięty do rewizji i wersji rynku. |
| corners_taken | corners | Dane A6/A7; udowodnić liczenie wykonanych, nie jedynie przyznanych rożnych. |
| total_shots | total_shots | Dane A6/A7; potrzebna dokładna klasyfikacja prób/bloków/samobójów po stronie operatora oraz powiązanie z kluczem i okresem. |
| shots_on_target | ShotsOnTarget | Dane A6/A7; potrzebne rozstrzygnięcie bloków/wybić z linii w definicji obu stron. Nie zastępować polem shots.is_on_target. |
| yellow_cards | uporządkowane zdarzenia | Nie mylić żółtych ze zbiorczymi jednostkami. Brakuje zaakceptowanego adaptera uczestników/okresów i dowodu operatora. |
| straight_red_cards | zdarzenia straight_red | Odróżnić od wskazanej drugiej żółtej; nie wnioskować tylko z kolejności wcześniejszych żółtych. |
| second_yellow_dismissals | zdarzenia second_yellow | Potrzebny jawny rodzaj zdarzenia i pełna tożsamość. |
| card_units | jednostki liczone z potwierdzonych zdarzeń | Odrębny licznik, nie punkty karne 10/25 ani proste sumowanie wszystkich surowych zdarzeń. |

`src/kb3_p2_source_contract.py` (blob ac7ac811daa7f5f6af196f9dee83c2c756a8da28) ma 8 targetów, niezależną tożsamość meczu, rewizję, źródłowy host proof, jawną definicję 90 min oraz wartości home/away/total i UNKNOWN/QUARANTINE. `src/kb3_p2_count_research.py` (71d6dbd15840b784dcd4a7d5522765d37b8c8978) dopuszcza 5 rynków, w tym yellow_cards, a pozostałe trzy liczniki kartkowe są tylko targetami źródłowymi. Domyślne definitions są puste. `config/kb3_operational_market_pins.json` (151a1f6fbb4b61b906862d6e6141d6a3d356c31c) nadal ma entries=[]: 0 rzeczywistych zatwierdzonych pakietów, 0/5 aktywowanych rynków w tym rejestrze. Nie tworzyć pinów z samych zasad publicznych.

Natywny moduł `src/kb3_p2_native_forward.py` (bdaa2c0f955e7455fb4befb3d008cc5b595536de) umyślnie używa PITCHAPI_NATIVE_RESEARCH, NATIVE_ALL_TWO_HALVES, sumy obu drużyn, OVER i linii połówkowych. Nie przypisywać mu operatora/VOID. Klucz rynku native nie jest ID oferty operatora. Native pozostaje bez zmian.

| Przypadek | Istniejące zachowanie / wymaganie |
|---|---|
| Linie | Count wymaga kanonicznej linii całkowitej lub x.5 w zapisie string x.0/x.5; native wyłącznie x.5. Połówkowa linia nie oznacza rynku pierwszej/drugiej połowy. x.25/x.75, azjatyckie pół-wygrane/zwroty i interwały poza kontraktem. |
| Strona i wybór | Operator, market ID, market_version, target, side, period, line, OVER/UNDER muszą być dokładne. Nie zastępować innej strony, linii ani operatora. |
| Okres | REGULAR_90_MINUTES po odbiorze rewizji (2×45 i czas doliczony); dogrywka/karne odrębne. FirstHalf/SecondHalf w A6 to dowód arytmetyczny, nie zatwierdzenie rynku połówkowego. |
| PUSH | Dla całkowitej linii i równej wartości oddzielna klasa, nie LOSS; przy x.5 niemożliwy. |
| VOID | `OperatorVoid` tylko dla dokładnego rynku, dowodu hosta i dojrzałego meczu; brak lub spóźniony wynik = pending, nie VOID. Wykluczony z metryk. |
| Korekty | `src/kb3_p2_count_ledger.py` (843c6476370cfd766862b3caf3297c97d968a3b7) blokuje drugi settlement dla freeze. Nie ma w tej ścieżce zweryfikowanego protokołu późniejszej korekty operatora. Nie nadpisywać wyników: zdarzenie korekty z odniesieniem do oryginału, wersją i dowodem musi otrzymać osobną specyfikację/testy zanim będzie aktywowane; do tego czasu rozbieżności kwarantanna i wyłączenie z wniosków. |
| Kursy/ROI | T17: rzeczywisty kurs Superbet, dokładna tożsamość oferty, niezależny snapshot przed freeze, zasady wersjonowane. Bez dowodu kursu brak ROI. |

## 3. Weryfikacja dokumentacji publicznej 23.12

- [Superbet, komunikat 06/2022](https://superbet.pl/wiki/oficjalny-komunikat-nr-06-2022-z-dnia-18-11-2024-r): treść podaje wejście w życie 16.12.2025; URL zawiera starszą datę. Weryfikowano aktualnie widoczną treść, nie przypisywano jej wstecz do wszystkich historycznych meczów. Zakres: wyłącznie odgwizdane faule, advantage wyłączone; wykonane rożne; dla łącznego licznika kartkowego pierwsza żółta 1, bezpośrednia czerwona 2, wykluczenie za dwie żółte 3. Kartki sztabu/rezerwowych i po końcowym gwizdku pomijane, przerwa warunkowo zależna od udziału w drugiej połowie. Punkty karne odrębne.
- [Superbet, komunikat 42/2026](https://superbet.pl/wiki/oficjalny-komunikat-nr-42-2026-z-dnia-18-06-2026r): reguły interwałowe od 18.06.2026 potwierdzają moment wykonania rożnego i pokazania kartki oraz przyporządkowanie czasu doliczonego. Nie rozszerzać automatycznie do prognoz interwałowych; poza obecnym zakresem.
- [Superbet, opis rzutów rożnych](https://superbet.pl/wiki/zaklady-na-rzuty-rozne) — pomocnicze wyjaśnienie, nie dowód market_id lub rzeczywistego settlement.
- [PitchAPI metrics](https://pitchapi.dev/docs/metrics), [shots](https://pitchapi.dev/docs/shots), [API reference](https://pitchapi.dev/docs): dokumentacja aktualnego API nie dowodzi historycznych rewizji natywnego pola ani zasad operatora. Rozróżnienie flagi strzału i pola team stats już w audycie P2. Nie znaleziono w odczytanych materiałach dokładnej wersjonowanej definicji obu drużyn dla rynków strzałów Superbet, mappera market ID ani oryginalnego operator settlement receipt. Nie twierdzimy, że takie materiały nie istnieją.

## 4. Lokalna regresja offline

W izolowanym katalogu tymczasowym pobrano tylko pliki z przypiętego main i sprawdzono Git blob SHA każdego pliku przed wykonaniem. Uruchomiono istniejące testy:
- `tests/test_kb3_p2_source_contract.py` (c2839dae226e02117e8dded50546c9a92de32f32) — 19;
- `tests/test_kb3_p2_count_research.py` (a60c4b212aa7ff914cfbcc0189daf66070e5fda5) — 18.

`PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -q`: **Ran 37 tests, OK**. Obejmują m.in. niezatwierdzone definicje, oddzielenie origins, niepoprawne linie/okresy/strony, braki, konflikt dowodu, maturity/cutoff, PUSH/VOID, unikalność i append-only. Syntetyczne przypadki testowe potwierdzają zachowanie kodu, nie zastępują rzeczywistych danych Superbet. Nie uruchomiono pełnego CI ani żadnego live workflow; nie zmieniono pliku wykonywalnego.

## 5. Odbiór i dalsza praca

T10 zamknięty w zakresie kontraktu i jawnych luk; operator **BLOCKED_NO_APPROVED_MARKET_PACKET**, rzeczywista równoważność 0/5 zatwierdzonych. Działające natywne badania nie są blokowane tym brakiem, nie promować ich jako bukmacherskich. T17 przejmuje dowody operatora: korzystać z już istniejących legalnych snapshotów/receipts, exact fixture/operator/market ID/side/line/period/version + reguła oraz wynik z niezależnym znacznikiem czasu, uzgodnienie z natywnym provider payload. Najpierw rożne i strzały ogółem, następnie faule i celne; cards osobno. Potrzebne odrębne przykłady graniczne i sprawdzenie rozbieżności oraz procedura korekt; nie przedstawiać dowodów syntetycznych jako realnych. Brak rzeczywistego źródła = nadal BLOCKED; bez nowych zapytań API bez decyzji. STS nie jest warunkiem.

**Następny wykonalny krok T11**: audyt istniejących mapowań cech V3-R/Step17/A7 i research train-forward, dokładne last-N (5/10/15), jednostki i kolejność, home/away, odpoczynek, siła rywala, clock przed cutoff; sprawdzić powtórki, przełożenia i brakujące poprzedniki, bez fitu i dostępu do ENG TEST. Wykorzystać istniejące testy, uzupełnić wyłącznie luki. Nie rozpoczynać T13 na podstawie tego audytu bez kontraktu T11 i niezależnego protokołu. Gate16/17 pozostają PENDING, formalnie 15/29, decyzja 7 tygodni dla Step17 nie zmienia odrębnego protokołu R13/count.
