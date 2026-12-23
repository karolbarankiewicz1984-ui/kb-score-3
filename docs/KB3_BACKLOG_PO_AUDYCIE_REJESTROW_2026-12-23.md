# KB3 — szczegółowa lista pozostałych prac i audyt braku duplikacji
**Data: 23.12.2026 (Europe/Warsaw). Status: PLAN_ROBOCZY_PO_AUDYCIE_REJESTRÓW.** Dokument porządkuje istniejące zadania; nie jest nowym formalnym planem 29 kroków, odbiorem GATE ani dyspozycją uruchamiania workflow. Właściciel prosi o listę, sprawdzenie dotychczasowych prac oraz proponowane kolejne kroki z celem. Żadne stare badanie nie ma być powtarzane bez jawnie nowego pytania i nowego dowodu.

**Aktualizacja decyzji właściciela 23.12.2026:** [Step17/T06: 7 zamiast 8 niezależnych tygodni ISO](KB3_T06_STEP17_SEVEN_WEEK_POLICY_2026-12-23.md). Minimum 100 wspólnych meczów, realne parowane CI95, zgodność prognoz/freeze, Gate16 i pełny benchmark pięciu silników oraz zakaz automatycznej promocji pozostają. Historyczne wpisy 8 tygodni dokumentują dawną politykę; nie stosować ich jako aktualnej instrukcji. Odrębne protokoły R13 i rynków count pozostają bez zmian.

## 1. Metoda i przypięte źródła
Odczytano aktualne rejestry z domyślnej gałęzi GitHub, formalny plan, specyfikację, dziennik zmian, raport P2, macierz oraz metadane PR i issues. Blob SHA przypina treść w chwili przeglądu, nie jest SHA danych prywatnych. Dodatkowo odczytano otwarte #181/#188/#190; ich starsze liczby zastępują nowsze rzeczywiste migawki, nie zamykać issues automatycznie.
| Dokument | Blob Git |
|---|---|
| [Plan formalny](PLAN.md) | `8e7ee86f933c61638e29555ae9212bfe5e535b8c` |
| [Rejestr rozbudowy](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md) | `2085a9ac51472ac87efc1b90536927ba67540261` |
| [Rejestr operacyjny](KB3_ACTIVE_STATUS_AND_NEXT_ACTIONS_2026-11-24.md) | `0bf8719ce9e0013d7ebe1592fa7d08beb2f0a50e` |
| [Dziennik zmian](ZMIANY.md) | `17b105242bbb16c829270de2bcc2241539fc1364` |
| [Specyfikacja modelu](MODEL.md) | `93eb8822f0b2d2336a015eef06b8232275b0ba3f` |
| [Macierz 16.12/23.12](KB3_R01_R11_COVERAGE_MATRIX_2026-12-23.md) | `b5288a24a7f10265e3d2facb87f22aeb0c4cf81b` |
| [P2: audyt rzeczywisty 24.11](../data/audits/KB3_P2_NON_GOAL_COVERAGE_VERIFIED_2026-11-24.json) | `3151f4092a028a65c52ec6bdbc789c49d4b1d3df` |
| [P2: inwentaryzacja pól](KB3_P2_NON_GOAL_MARKET_FIELD_INVENTORY_2026-11-24.md) | `dc2b707be5b311df21f0da22c9517920a5f13c40` |
Weryfikacja obejmuje rejestry i opisane dowody, nie niezależne powtórzenie każdego historycznego CI, prywatnego fitu lub rozliczenia. Brak dostępu do bieżącego telefonu i jego prywatnych ledgerów; najnowsze liczby w planie są datowanymi dowodami, nie telemetrią na żywo. Search kodu dla Dixon–Coles/LightGBM/XGBoost znalazł deklaracje planu, nie potwierdził implementacji; brak wyników wyszukania nie jest dowodem nieistnienia. Część zapytań dotyczących PDF/handicap zwróciła błąd; status UNKNOWN do odczytu istniejącego kodu, nie założenie o braku.

### Statusy
- FORMAL_PASS: zaliczenie określonej bramki; zachować dokładny zakres.
- DONE_RESEARCH / DONE_TECH: wykonany eksperyment/budowa lub odbiór techniczny; nie to samo co przewaga i produkcja.
- ACTIVE / WAITING: działa lub zbiera niezależne obserwacje; nie powtarzać startów.
- PARTIAL: wykorzystać istniejące elementy; tylko konkretna luka.
- BLOCKED / NO_GO: brak wymaganych dowodów / negatywny rezultat. Brak = null + reason.
- UNKNOWN: dowodu jeszcze nie odczytano; nie oznacza „nie napisano”.
- PLANNED: propozycja po spełnieniu zależności.

## 2. Lista bazowa — pierwotny plan 29 etapów po sprawdzeniu
**Formalny wynik: 15/29, 01–15 zaliczone w obowiązującym zakresie.** GATE14-B PASS (720 TRAIN, 374 VALID, model M1-R, 85 cech); oryginalny historyczny first-publication strict PIT nadal PENDING. GATE15 PASS (374 VALID, 22 rynki, 748 spójnych prognoz, 132 przeliczone metryki; M0 lepszy w LL/Brier 22/22). Formalne 16/17 PENDING. Etapy 19–29 w planie formalnym niezaliczone mimo częściowego wcześniejszego wykonania funkcjonalności. Nie dublować numeracji R00–R14 z 29 bramkami.
| Nr formalny | Zakres | Stan i decyzja o pozostałej pracy |
|---:|---|---|
| 01 | Konta/dostęp | FORMAL_PASS — utrzymywać dostęp; nie tworzyć kont od nowa. |
| 02 | Repo | FORMAL_PASS — istniejące środowisko; bez nowego repo. |
| 03 | Sekrety i budżet | FORMAL_PASS — kontrola kwot przed oddzielną nową kampanią; bez pozyskiwania sekretów i zmiany budżetu. |
| 04 | Dokumentacja | FORMAL_PASS — aktualizacja rejestrów (nie mylić z roboczym krokiem 04 R01/R11). |
| 05 | Audyt API-Football | FORMAL_PASS — historyczny; dostawca wyłączony jako główne źródło, nie przywracać automatycznie. |
| 06 | Audyt PitchAPI | FORMAL_PASS — nowy zakres/definicja tylko na dowód luki. |
| 07 | Crosswalk ID | FORMAL_PASS — nowy provider/konflikt wymaga weryfikacji, nie budowy od początku. |
| 08 | SQLite, archiwizacja | FORMAL_PASS — w tym backup/restore; migracje Android i aktywacja M0 już odebrane, nie ponawiać. |
| 09 | Historia | FORMAL_PASS — rozszerzać wyłącznie braki uzasadnione przyszłym eksperymentem. |
| 10 | Jakość i chronologia | FORMAL_PASS w pierwotnym zakresie (10 679 indeksów, 30 liga×sezon, wyjątki). Nie nadaje historycznego PIT. |
| 11 | Cechy | FORMAL_PASS pierwotnego kontraktu; wspólne rolling/venue/Elo i znaczniki już istnieją. |
| 12 | Podział TRAIN/VALID/TEST | FORMAL_PASS metodologii; nie otwierać chronionego ENG TEST. |
| 13 | M0 Elo + Poisson | FORMAL_PASS pierwotnego zakresu; porównać challengera tylko w nowym pytaniu. |
| 14 | CatBoost | FORMAL_PASS wariantu B; strict PIT PENDING; nie trenować ponownie M1-R na tym samym holdoucie. |
| 15 | Gole, 1X2, BTTS, O/U, double chance, team totals | FORMAL_PASS; 22 rynki w odbiorze. Nie tworzyć ponownie. Handicap jako odrębna linia do sprawdzenia zakresu i reguły push/half. |
| 16 | Kalibracja | ACTIVE: FIT100/HOLDOUT50 istnieje, T=0,7; potrzebny odbiór późniejszej próby według obecnego protokołu, nie nowy fit na starych danych. |
| 17 | Porównanie modeli | ACTIVE: 3-modelowy paired scorer i tygodniowy bootstrap istnieją. 15.12: 249 wspólnych, 6 tygodni; aktualna decyzja 23.12: 7+ tygodni oraz rzeczywiste CI (307/7 zweryfikowane), zależność GATE16. |
| 18 | Champion | BLOCKED zależnością #17; decyzja GO/NO-GO właściciela, fallback i możliwość odtworzenia. |
| 19 | Kursy | PARTIAL: archiwum badawcze #129, adapter #201, MultiModel/OddsPapi; brak odbioru prawdziwych cen Superbet i ich cutoff. |
| 20 | Ranking jakości/TOP | PARTIAL/PLANNED: istniejący panel nie dowodzi zweryfikowanego ratingu, kursu, filtrów. |
| 21 | Freeze | DONE_TECH/PARTIAL formalnie: M0 i A8/A9, R13 rzeczywiście zapisują freeze; zakres pełnej decyzji TOP/odporności na korekty i zależności formalne niezaliczone. |
| 22 | Settlement | ACTIVE/PARTIAL formalnie: automatyczne rozliczenia działają, braki i kwarantanna jawne; ciągłość i definicje rynku do odbioru. |
| 23 | Trzy PDF | UNKNOWN implementacja KB3; formalnie otwarte. Najpierw inwentaryzacja istniejącego raportu właściciela #201 i ewentualnego generatora przed kodowaniem. |
| 24 | Harmonogram | PARTIAL — istnieją Step17/watchdog/runner, 48 h nieodebrane; formalnie raportowy harmonogram po #23. |
| 25 | Wysyłka/alert | UNKNOWN pełny odbiór KB3; test dostarczenia i awarii po raportach, nie automatyzować wysyłki bez zgody. |
| 26 | Champion–Challenger | PARTIAL: trening offline #201, 47 par i NO_NEW_DATA po powtórce, ledger; odbiór forward, kontrolowana promocja i rollback. |
| 27 | Monitoring jakości | PARTIAL: istniejące kontrole źródła, błędów, calibration i drift; jawne progi, alarmy i odbiór end-to-end do uzupełnienia. |
| 28 | Rynki pozabramkowe | PARTIAL: A5–A7 zakończone, A8/A9 działają, R13 prospektywny; reguły kartek/Superbet oraz niezależna przewaga nadal otwarte. |
| 29 | Panel mobilny | PARTIAL: realny lokalny panel M0/A8/A9, wersja mobilna i nazwy; pełny odbiór audytu/TOP/dostępności po zależnościach. |

## 3. Dowody wcześniejszych prac — bez powtarzania
### 3.1 Dane i modele
- #191 + [checkpoint prawdziwego audytu](../data/audits/KB3_P2_NON_GOAL_COVERAGE_VERIFIED_2026-11-24.json) (24.11): 7592 znormalizowane obserwacje, 9 zakresów. Pełne pary 7592 dla fauli, czerwonych, rożnych i obu typów strzałów; 5805/7592 dla żółtych (1787 niepełnych); 9 testów; **brak oryginalnego dowodu 90 min/PIT i reguł operatora**.
- #194: 210 zweryfikowanych zaszyfrowanych pakietów, 1434 kontrole kartek, 86 konfliktów, 0 first-publication. Nie powtarzać skanowania surowych archiwów dla tych samych pytań. #204 A6: 7329/7335 okres/suma połów, 6 wyjątków. #205 A7: właściciel 05.12 odebrał lokalny raport 7329=5133 TRAIN, 1096 VALID, 1100 EVALUATION, 32 fity 8 lig × 4 pola: faule, rożne, strzały ogółem, strzały celne. Nie tworzyć powtórnego podstawowego fitu A7 dla NED/BEL/TUR ani pozostałych lig.
- #141 i #161: ablacje xG5/CatBoost i żółtych kartek, identyczne wspólne próby (m.in. 683/256, kompletny xG 196/74); nie powtarzać bez nowej hipotezy. #181/#183: V3-R 70 faktycznie zamrożonych przedmeczowo, 4555 TRAIN/1864 VALID, braki opcjonalne NaN, fallback M0. #162 priorytety realnych domknięć last5; #163 NED/POL do 30 kandydatów na źródłowy strict crosswalk; #129 native NED/BEL i archiwum cen; #186 brak TUR w katalogu obsłużony. Nie zlecać tych napraw ponownie.
- POL: R11d–f na Soccer Data Pro, #228/#230/#231 otwarte PR badawcze, ale rzeczywiste wykonanie offline i 305 ocenionych meczów (35 tygodni) potwierdzone. P calibrated total shots 24.5 nominowany; LL .6087 vs .6168, Brier .4174 vs .4249 w konwencji raportu, nie produkcja. Żółte NB nierozstrzygnięte. 306/306 receipts i sum połów sezonu 25/26 potwierdzone 23.12; nie mieszać źródeł.
- ESP #232: 1X2 CatBoost last5/10/15 i Elo, zakończony retrospektywny, Elo odniesieniem; cały HOLDOUT był w V3-R. #233 ESP, #235 GER, #236 FRA, #237 ITA: zakończone retrospektywne count z kwalifikacją okresu; nie powtarzać holdoutu. Używać zachowanych pins i nominacji, niezależnie od tego, że PR badawcze nie zostały scalone.
- ENG #242: 1140/1140 historycznych (cztery native All), #243 zakończony NO-GO (wszystkie główne CI obejmują zero). Archiwum stage dotyczy ID, nie rzeczywistego original period; scope-evidence i manifest brak. Brak dowodu A7 90 min i historycznego PIT. Nie pobierać 1140 ponownie, nie używać ENG TEST.
- #249: 173 nowe verified source pairs +57 A7 reuse, 230/230. Osiem badawczych konfiguracji ESP (P15 faule, total shots, celne), GER (NB15 faule, P15 total shots), FRA (P15 faule, NB5 rożne), ITA (P15 faule). Start 20.12, autentyczne 26 wierszy/12 spotkań. 22.12 7 wierszy z 4 meczów rozliczone, 19 nie w cache z 8 meczów, kolejny cykl 0 nowych = bez duplikatów. Nie liczyć siedmiu wierszy jako siedmiu meczów; nie czytać metryk przed review.
- POL faza A 23.12: 2 rzeczywiste próby, 2 receipts match, 2 kwalifikowane fixtures; Radomiak – GKS Katowice 29.01.2027 kickoff 17 UTC, cutoff 15:30 UTC, maturity 20 UTC. A PASS tylko discovery, B/C nie wykonane i wymagają osobnej decyzji; nie uruchamiać teraz.
### 3.2 Operacje, audyty i UI
- #189/#198: read-only GATE16/GATE17, FIT100/HOLDOUT50 spójne, paired 3 models, CI i oddzielny strict post-review. 15.12 [M0 receipt](../data/pit_sidecar/m0_720_eight/2026-12-15/settle-051022411962/RECEIPT.json): 494 poświadczone /431 settled /63 pending, 166 strict-after-review, 249 wspólnych/6 tygodni; warunkowy odbiór opisowy nie formalny PASS. W rejestrze 20.12 inna migawka M0 total=184 z [run 50565044575](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50565044575), nie sumować ani odejmować od 431 bez potwierdzenia tożsamości ksiąg. Najnowszy stan GATE wymaga świeżego nieinwazyjnego raportu, nie zakładać że liczniki z 15.12 są aktualne.
- #201: trening offline, 47 par, NO_NEW_DATA po powtórce, 13 shadow freeze wg 30.11, prywatny raport; istniejący adapter pakietów kursów, brak odbioru prawdziwych cen.
- #207/209/216/226/227: A8/A9, ścisły ledger, archiwum/retry, ciągłość diagnostyczna, UserLAnd migracja, rezerwacja UTC, cap 33 i fresh queue; M0 private storage aktywowany 16.12 (450 features/172 freeze/169 settled/3 pending w określonym magazynie). Nie ponawiać seed, backup/migracji, wdrożenia #226, #227; odbiór zachowania historii z 16.12 i panel/nazwy z 22.12.
- Ostatni faktyczny odczyt A8/A9 22.12: 748 wierszy frozen, 676 settled, 72 pending; 64 finished without stats, 4 finish unconfirmed, 4 future. Słownik 148/148 nazw poprawny. 1 complete cycle/0 sec według zrzutu, ciągłość INSUFFICIENT_OBSERVATION. P0 i R13 osobne księgi, nie sumować. R13/Step17 [run 51083292626](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51083292626) 33/33; Watchdog 51101039654 provider=0 dispatch=false (22.12).
- #208/#213/#215/#217: istniejący wspólny panel, audyt, kalibracja, nawigacja, historia, filtry mobilne, 320/390/1280; #217 MERGED. 22.12 potwierdzone nazwy, lokalny HTTP z wymaganym nagłówkiem. Brak odbioru kompletnego TOP i audytu wszystkich rynków, prywatnego transportu poza loopback; nie restartować writera dla UI.
- Decyzja 02.12 w rejestrze operacyjnym: Superbet wyłącznie dla A6–A9/D, STS nie blokuje; starsze wzmianki STS nie są obowiązkowym zadaniem. 03.12 dozwolone badawcze dopasowanie wartości native PitchAPI bez potwierdzenia reguł operatora; nie mylić z rynkiem bukmacherskim.

## 4. Macierz rozbudowy R00–R14 (odjęte prace wykonane)
| ID / krok roboczy | Istniejące | Pozostała faktyczna luka / decyzja |
|---|---|---|
| R00 / 01 | Migracja/backup, działające write/settle, pierwsze real R13, panel/nazwy | ACTIVE: 48h P0 i rzeczywisty przyrost, odczyt aktualnego M0 bez mieszania; usuwanie tylko nowych błędów. |
| R01 / 04 | #191 7592, A6/A7 7329, macierz 16.12 7688 obserwacji | PARTIAL: audyt różnic istniejących źródeł, nie pełen od podstaw; lista braków per scope/season/field/period/window/clock i wcześniejsze użycie. |
| R02 / 05 | GATE11/12, V3-R, exact-last5, rolling5/10/15, Elo, venue | PARTIAL: zgodność wersji, zasada czasu i identyczny train/forward; jedynie brakujące cechy/adapter. |
| R03 / 15 | Istniejący panel owner, filtry, audyt; lokalne names 148/148 | PARTIAL: raporty R13 i status walidacji osobno, ceny/TOP po kontrakcie, rzeczywiste oceny, brak kursu = nie kwalifikować. |
| R04 / 06 | GATE15 Poisson bramki; M0 i #232 1X2 | PLANNED warunkowy challenger Dixon–Coles/bivariate wyłącznie jako nowe pytanie o korelację i remisy; kod nieudowodniony, nie tworzyć rynków od nowa. |
| R05 / 08 | A7 32 fitted, #233/235–237/243 rolling + shrinkage, POL R11e/f adjusted ridge, #249 R13 aktywny | REUSE dotychczasowe mechanizmy; potencjalnie nowa tylko wspólna hierarchia między ligami, DEFERRED. Zob. T13. |
| R06 / 09 | T14: #144 12 fitów, #141/#161/#232 i T06; 3167 zapisów ponownie ocenionych, 740 checks PASS | REUSE / DEFERRED: LGBM/XGB fit niepotwierdzony w badanym zakresie; max jeden przyszły LightGBM no-xG z real parity i nową niezależną próbą. |
| R07 / 07 | Elo wielosezonowe, Elo-only i baseline | PLANNED warunkowo: jawny nowy wariant decay/awans/home/away po sprawdzeniu istniejącego Elo. |
| R08 / 12 | #115/#198 prototype/scorer i #201 kontrolowany registry | PARTIAL: rzeczywiście sparowane nowe freeze i wagi TRAIN/VALID; ensemble tylko jeśli przewaga nad najlepszym pojedynczym. |
| R09 / 11 | FIT100/HOLDOUT50, T=.7, R11e/f kalibracja, osobny #201 | ACTIVE: niezależny odbiór i per rynek/coverage, Platt/izotonika tylko przy uzasadnionej próbie i nowym protokole. |
| R10 / 13 | Source drift, leakage guards, CI, statusy, audyt reliability | PARTIAL: monitoring błędów, alarmy, abstention i drift per zakres; test awarii bez zmian aktywnych modeli. |
| R11 / 02/03/10 | PitchAPI + Soccer Data Pro, ENG/POL historia, xG, receipts | BLOCKED ENG period; POL A PASS B/C WAITING; składy/sędziowie/absencje tylko po teście timestamp; żółte oddzielny kontrakt. |
| R12 / 14 | MultiModel OddsPapi, #129 archive, #201 importer/adapter | PARTIAL: dowód realnych cen Superbet, zlecenie oddzielne od modeli; nie wymagać STS w A6–A9/D. |
| R13 / 16 | #249 rzeczywista kohorta czterech lig, 8 konfiguracji, 7 settlement rows | ACTIVE: zachować start/16 tygodni +7 dni, obserwować tylko operacje; dopiero review przy 50 różnych meczach i 8 tygodniach per liga/rynek wg istniejącego protokołu, nie zmieniać progów. |
| R14 / 17 | Registry, fallback, prototyp CHALLENGER | BLOCKED: formalne GATE16/17/18, niezależny dowód konkretnego rynku, osobna zgoda, kontrolowany rollout i rollback. |

## 5. Dane — czego konkretnie NIE pobierać ponownie
Macierz z 16.12 dla trzech zamkniętych sezonów, statystyki / zindeksowane mecze, niekoniecznie komplet terminarza. POL i ENG osobno; 7592 (24.11), 7688 (16.12) i 7329 (A7) to różne snapshoty/selekcje; nie sumować.
| Zakres | Statystyki/indeks | xG zweryfikowane (PitchAPI) | Co sprawdzić, nie przebudować |
|---|---:|---:|---|
| ESP | 1138/1139 (oczekiwane 1140) | 1029 | Dwa rodzaje luki (indeks i stats), nie ponawiać #232/233; nowe kwalifikowane cele. |
| GER | 917/917 (oczekiwane 918) | 819 | Jeden brak indeksu, #235 komplet badawczy. |
| FRA | 918/918 | 803 | Dwa wyjątki 90min kwarantanna, #236 zakończony. |
| ITA | 1095/1140 | 983 | 45 starych braków 23/24; tylko jeśli wpływają na nowy cel; #237 wykonany. |
| NED | 927/927 | 814 | A7 już wykonany. Sprawdzić format sezonu/baraże, konkretne zidentyfikowane braki pola/clock; bez pobierania 927. |
| TUR | 1026/1026 | 915 | A7 już wykonany; różne formaty sezonu; stare błędy katalogu naprawione; nie ponawiać importu. |
| BEL | 700/936 | 626 | A7 wykonany; 236 luk z 23/24, koszt tylko gdy uzasadniony zamknięciem okna. |
| UCL | 282/503 | 238 | 221 luk historycznych; oddzielna specyfika faz/90min, nie priorytet przed kompletnymi zakresami. |
| ENG | 1140/1140 (native All, #242) | — | Zakończony #243; brak niezależnego period; BLOCKED, nie czytać TEST. |
| POL | 917/918 stat checkpointów Soccer Data | — | 305/306/306 w sezonach; 306 sum halves total shots w 25/26; B/C odrębnie, nie powtórzyć R11f i discovery. |
Priorytet nie jest wyłącznie funkcją liczby brakujących meczów: liczyć unikatowe brakujące poprzedniki, rzeczywisty przyrost potrzebnych okien, wymagania konkretnego rynku, zgodność kontraktu. Żółte niezależnie: druga żółta, ławka, punkty kartkowe; nie zamieniać null na 0.

## 6. Wykonawcza lista pozostałych zadań (kolejność po odjęciu powtórek)
Numer T to lokalne identyfikatory backlogu, nie nowe GATE ani nowe issues. Krok niezależny może trwać równolegle z WAITING, ale nowy eksperyment tylko jeden naraz. Stan nowych danych i ewentualna zgoda każdorazowo osobno.
| ID | Priorytet, stan | Co zrobić i po co | Kryterium odbioru, zależność / limit |
|---|---|---|---|
| T01 | P0 READY, owner read-only | W drugiej sesji UserLAnd sprawdzić R13 pojedynczy proces, P0 worker, latest artifact/time, dzisiejszą kolejkę UTC, planowy Step17 i Watchdog, freeze/settled/pending, continuity. Po co: wykluczyć ukryty zastój. | Rzeczywisty odczyt, obie pętle pozostają; jeśli busy poczekać do naturalnego IDLE. 0 dodatkowych sport GET, bez restartu lub dispatch. |
| T02 | P0 ACTIVE / WAITING | Odebrać 48h P0 według istniejącej diagnostyki, daty naturalnych cykli, max gap 75 min, porównać wcześniejsze freeze/settle hash/inventory i jawne pending. Po co: niezawodność na Androidzie. | OBSERVED_48H, >=172800 s, brak resetu i nieobserwowanych przerw, poprawny przyrost kiedy wynik dostępny. Nie skracać, nie wymuszać cyklu. Zależny T01. |
| T03 | P0 READY dokumentacyjnie / prywatny odczyt gdy potrzebny | Uzgodnić oddzielne ledger M0-720 8 lig, mały M0, A8/A9 i R13; aktualny read-only M0 receipt, pending by reason, wyjaśnić których dawnych TUR/kickoff kwarantann nadal dotyczy. Po co: urealnić dashboard i liczniki. | Tożsamość wersji, link/host/time, odrębne liczniki; tylko nowe dowody, bez dostępu do klucza czy raw poza właścicielem. Nie powtarzać starego #189/seed. |
| T04 | P1 READY, następny krok offline | Uzgodnić raport #191, #194, #204, A7/#205, 16.12 rolling, #233/235–237/243, istniejące zakresy #129/#162/#163/#186. Zbudować tabelę różnic A7→nowszy stan: field/league/season/window/period/clock/split/source. Po co: kończyć realne luki, zwłaszcza NED/TUR już z A7. | Odnośnik do zachowanego źródła dla każdej pozycji, VERIFIED/UNKNOWN/BLOCKED, unikatowe prywatne ID tylko lokalnie i agregaty w repo; udokumentowana decyzja czy nowy wariant ma sens. Bez API, treningu i protected TEST. |
| T05 | P1 READY po T03, nie re-fit | Odczytać istniejący audyt M0 FIT100/HOLDOUT50 i aktualne strict post-review, raport raw/calibrated per liga/tydzień. Po co: formalna Gate16, kalibracja a nie samo hit-rate. | Aktualny niezależny zbiór, daty, P/Brier/LL/ECE i n zgodnie z zamrożonym protokołem; osobny odbiór GATE16, bez zmiany T=.7 i bez ENG TEST. Jeśli brak dowodu, WAITING. |
| T06 | P1 ACTIVE zależny T05 | Uzupełnić istniejący paired GATE17 na M0/Elo/CatBoost no-xG, stosować 7+ niezależnych tygodni i faktyczne CI95 (307/7 i CI95 odtworzone offline 23.12). Po co: wybór silnika na wspólnych fixture/horizon, nie każdy osobno. | Prawdziwy sparowany raport, wartości niepewności, coverage, wersje i decyzja NO_GO/GO; formalnie po GATE16. Stare 249/6 to nie aktualny stan, nie dopisywać fikcyjnych tygodni. |
| T07 | P1 ACTIVE, bez metryk | Kontynuować #249: naturalne freeze i settlement, brak dupli, missing status; niezależna obserwacja czterech lig. Po co: test 8 nominacji z retrospektyw bez wpływu na produkcję. | Review po istniejącym terminie (16 tygodni do 11.04.2027, 7 dni do 18.04.2027); min 50 różn. rozliczonych spotkań i 8 tygodni na liga/rynek. Bez przedwczesnego LL/Brier i retuningu. |
| T08 | P1 WAITING | POL faza B: przed cutoff 29.01 16:30 CET zweryfikować termin, nowy details, pin i plan pojedynczego freeze; faza C po 21:00 CET, rzeczywiste stats/settlement. Po co: zweryfikować forward kontrakt Soccer Data. | Odrębne decyzje dla B/C, godzinę potwierdzić przy świeżym źródle; w razie przesunięcia STOP, nigdy freeze po cutoff. A nie ponawiać; nie używać innych meczów wstecz. |
| T09 | P1 BLOCKED, tylko gdy dowód się pojawi | ENG: sprawdzić czy rzeczywiście istnieje oryginalny zaakceptowany payload z 90min/halves i identity, bez czytania TEST. Po co: rozstrzygnąć konkretne pole dla niezależnej przyszłej hipotezy. | Źródło/clock/side/period, sumy obu połów, brak dogrywki; jeśli brak dowodu pozostawić BLOCKED. Nie powtórzyć 1140 GET/NO-GO benchmark. Nowa próbka API osobno uzgodniona. |
| T10 | P2 AUDIT COMPLETE / OPERATOR BLOCKED | [Delta kontraktu 23.12](KB3_T10_MARKET_CONTRACT_DELTA_2026-12-23.md): reuse A6/A7 i 37/37 testów source/count; zasady Superbet, osobno native i cards, linia/strona/okres/push/void/korekty. | 0/5 zatwierdzonych pakietów, 75 DB_ONLY bez dowodu A6 okresu. Realne dowody operatora przejmuje T17; brak zgody na aktywację. Native niezależny. |
| T11 | P2 TECHNICAL AUDIT COMPLETE / REAL PARITY PENDING | [T11](KB3_T11_FEATURE_PARITY_AUDIT_2026-12-23.md): reuse manifest V3 87, V3-R 14/18, dodano osobny exact-last-N diagnostic, 36/36 testów, 8 rzeczywistych zapisów z poprawnymi hashami lecz 6/14 cech. | Pełny realny train-forward, kompletność indeksu i source clocks nadal PENDING; nie dopuszczać fitów na podstawie syntetycznych testów. |
| T12 | P2 INVENTORY COMPLETE / MATH PASS / PROTOCOL PROPOSED / FORWARD NOT STARTED | [T12](KB3_T12_DIXON_COLES_RESEARCH_2026-12-23.md): istniejące M0/Elo/Step15, poprzedni benchmark 374; nowy izolowany low-score DC rho=-.05, 14 nowych/39 wszystkich testów PASS. | Brak nowych real freeze/settlement/metrics; protokół do akceptacji, osobna kohorta 100+, 7 pełnych ISO tygodni proponowane z przedłużeniem wg n, CI95, bez promocji. Zero fitu i dispatch. Nie modyfikować Step17 ani GATE16/17. |
| T13 | P2 AUDIT COMPLETE / REUSE / CROSS-LEAGUE DEFERRED | [T13](KB3_T13_COUNT_POOLING_REUSE_AUDIT_2026-12-23.md): potwierdzony wcześniejszy fixed shrink 5, for/against, venue, rolling oraz R11e/f ridge/Elo/efekty drużyn; R13 ten sam wzór. 4/4 AST, 96/96 syntetyczne parity. | Nie ponawiać fitów #233/235–237/243/#229/#230 ani nie zmieniać R13. Jedynie wspólna estymacja między ligami potencjalnie nowa; odłożyć do dowodu parity/time i osobnej akceptacji. |
| T14 | P2 AUDIT COMPLETE / RESCORE PASS / DEFERRED | [T14](KB3_T14_ML_REUSE_AUDIT_2026-12-23.md): potwierdzono archiwalne #144 12 fits, 3167 ID, 740 checks PASS, 942 wspólne VALID, CI strat obejmują zero. #198 istniejący ensemble scorer. | Zero nowych fitów. Nie powtarzać #141/#161/#232/T06, nie użyć ich jako nowy TEST. LGBM/XGB brak potwierdzenia fitu; max jeden przyszły LightGBM no-xG po parity i nowej próbie. |
| T15 | P2 SOURCE/REUSE AND LOCAL POL AUDIT COMPLETE | [T15](KB3_T15_CONTEXT_FEATURE_INVENTORY_2026-12-23.md): 12/12 rest fits; 13/13 tests; rzeczywisty UserLAnd PASS 918/918 fixtures, 12/12 stron, 3 detail/referee i 3 played XI, 915 brakujących każdego typu, brak ref IDs w listach i PIT. | Bez nowego fitu, promocji i API. Ewentualny osobny referee-only pilot nowych ID, potem prospektywny assignment; max jedna cecha, żadnych powtórzeń danych. |
| T16 | P2 REAL REPLAY PASS / COUNT REUSE / ENSEMBLE DEFERRED | [T16](KB3_T16_CALIBRATION_REUSE_AUDIT_2026-12-23.md): pinned registry 3 versions T=.7 (47/207/276 TRAIN), all hashes/member pins, 166 commitments and 146 settlements reverified; actual Brier .602939→.597512, LL 1.008387→1.001090, ECE10 .043200→.028885, 4 tygodnie; 83/146 old eval in latest TRAIN. R11f reuse, #198 prototype. | KEEP M0, bez nowego fitu i promocji; nie sumować z T05/T06, nie retunować historycznego review. Ensemble/Platt/izotonika deferred do odrębnych kwalifikowanych danych. T17 READY. |
| T17 | P1/P2 READY READ-ONLY, T10/T16 | Odczytać istniejące pakiety kursowe MultiModel/OddsPapi/adapter #201, audytowalne mapowanie Superbet. Po co: zweryfikować realne ceny dla TOP. | Operator, market ID, exact line, selection, period, snapshot przed freeze, brak ceny null, brak zastępowania innym operatorem lub closing price. STS nie obowiązkowy. Dodatkowe płatne wywołania osobna decyzja. |
| T18 | P2 PARTIAL, po T17/T05 | Rozszerzyć istniejący panel read-only: rozdzielenie champion/research shadow, świeżość i audyt, osobne views/filtry H+score+P, brakujące odds/results, polskie nazwy. Po co: wiarygodna użyteczność. | Rzeczywisty odczyt telefonu, spójny ledger, min 1.20 rzeczywisty kurs, rating >=67 wyłącznie po definicji/walidacji, max 3 wpisy/mecz i kontrola korelacji; bez pretendowania rekomendacji. Bez restartu writera. |
| T19 | P2 PARTIAL | Monitoring drift/coverage, logi stale sources, alerty o braku cyklu, kwarantannie i brakach; wykorzystać istniejący watchdog/diagnostykę. Po co: przewidywalna eksploatacja. | Testy celowych błędów na syntetykach, zero podwójnego dispatch/settle, próg i reakcja, odrębna zgoda live. |
| T20 | P3 UNKNOWN/PLANNED po TOP | Sprawdzić istniejący owner-report i generator 3 PDF (dzisiaj/jutro/pojutrze); uzupełnić tylko brakujące elementy. Po co: czytelna dostawa wyników/quality do telefonu. | 3 realne dokumenty z datami/polskimi znakami oraz jawne WATCH przy słabym pokryciu; żadnej wymyślonej ceny. Formalny #23 zależny #20–22. |
| T21 | P3 PARTIAL/PLANNED po T20 | Odebrać harmonogram raportów, powiadomienia i fail-safe (nie ruszać istniejącego Step17). Po co: niezawodne dostarczanie bez ręcznych odczytów. | Jednorazowy rzeczywisty test raportowej publikacji i błędu, kontrola dupów; 09:30 CET/CEST zgodnie z planem formalnym tylko po odbiorze #24 i akceptacji kanału. Bez wysyłania prywatnych danych poza uprawnienia. |
| T22 | P3 BLOCKED | Po GATE16/17 i dowodzie konkretnego rynku przygotować wybór championa, dokładną wersję/model card, fallback, shadow->ograniczony rollout, rollback. Po co: bezpieczne wdrożenie, a nie automatyczne przełączanie. | Pisemna decyzja właściciela GO/NO_GO, test odtworzenia/rollback i porównanie na prawdziwej niezależnej próbie; stare piny/ledger zachowane. |
| T23 | ciągłe | Po każdym odebranym zadaniu aktualizacja rejestru (źródła/liczby/status/nowość/koszt/ryzyka), formalne bramki tylko po udokumentowanym odbiorze. Po co: zapobiegać ponownemu wykonaniu. | Rejestr wskazuje jeden następny dozwolony krok; brak nowych issues dla #181/#188/#190; dowód commit/CI/receipt, nie samo DONE. |

## 7. Decyzja: co robić teraz
**Aktualizacja po T16 (23.12):** następny T17 — odczyt dowodów kursowych i kontraktu T10, bez nowych zapytań OddsPapi, bez aktywacji TOP. P0/R13 obserwacja niezależna. T16 nie jest promocją, formalne 15/29, Gate16/17 PENDING. Poniżej historyczny plan startowy audytu.
**P0:** tylko naturalny odczyt T01/T02, nie resetować działających pętli. Równolegle bez aktywnego eksperymentu **T04 — uzgodnienie istniejących raportów A7 z macierzą**, a potem nowy read-only odbiór T03/T05/GATE16–17 ze świeżych receiptów. Otwarty krok 04 to różnice dowodowe, nie ponowny audyt/trening 927 NED i 1026 TUR. A7 już objął obie ligi. Wystarczy istniejący odczyt jeśli dowody się pokrywają. Nie rezerwować nowych zapytań na POL A ani ENG.
- Kryterium zakończenia T04: lista wyjątków z identyfikowalnym źródłem i wskazaniem, czy rzeczywiście blokują daną hipotezę. Gdy kompletne historyczne dowody, nie rerun; brakujące jedynie pola/okresy/clock zapisać osobno. Jeżeli lokalne źródło prywatne potrzebne, podać właścicielowi wąskie polecenie tylko do odczytu w drugiej sesji, bez dostępu do sekretów.
- Następny nowy eksperyment wybierać po T04 i kontrakcie; propozycja T12 lub T13 wymaga potwierdzenia, że to realnie nowe pytanie. Nie równolegle trenować wielu challengerów. Najpierw wykorzystać prostą metodę jeśli daje porównywalne wyniki.
- R13 kontrola operacyjna trwa, niezależne metryki dopiero w istniejącym terminie. POL B/C styczeń warunkowo; ENG zawieszony do odpowiedniego dowodu; nie blokują całej rozbudowy.
- Limity: aktywny Step17 cap 33; POL wcześniej fakt 2 prób/998 pozostało w chwili fazy A, wewnętrzny cap 800/dobę i 30/ruchomą min, dostawca 1000/dobę i 60/min z uprzednich dowodów, saldo na przyszły moment nieznane. Bez nowych sport API, zakupów, budżetów, workflow dispatch, zmian modeli/prod/TEST w tym audycie. Zgoda właściciela na koszty nie przekłada się automatycznie na nieograniczoną kampanię.
- Standard dokumentacyjny: evidence ID, data warszawska+UTC, zakres/field/period/model, status przed/po, źródło+SHA, liczby mecze vs wiersze, typ testu, koszt i quota per provider, NO_GO/BLOCKED, PROD/TEST bez zmian, następny krok. Nie obniżać progów po wynikach.

**Wynik przeglądu**: DONE dokumentacyjnie — audyt rejestrów i lista zależności. Nie jest to PASS T01–T22 ani wykonanie ich zadań. Nie uruchomiono workflow, dodatkowych zapytań sportowych, żadnego modelu ani dostępu do prywatnego ENG TEST. Formalny 15/29 i działające procesy pozostają bez zmian. 
