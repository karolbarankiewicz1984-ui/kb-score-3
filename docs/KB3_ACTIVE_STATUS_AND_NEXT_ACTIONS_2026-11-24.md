# KB Score 3.0 — aktywny rejestr działań i zabezpieczenie przed duplikatami

## Bieżące zadania właściciela — aktualizacja 04.12.2026 (A–D)

**Decyzja właściciela 03.12:** trening i ocena na statystykach PitchAPI mogą być prowadzone bez odpowiedzi dostawcy i bez kursów. Nie oznacza to potwierdzenia zgodności z Superbet. Zakup API z kursami Superbet pozostaje do późniejszej decyzji właściciela; bez dodatkowych zakupów i zapytań. Ta decyzja zastępuje wcześniejszy wymóg odpowiedzi PitchAPI jako warunku rozpoczęcia A7.

**Decyzja właściciela 02.12:** wyłącznie Superbet jako operator w A6–A9 i D; STS pominięty, nie blokuje odbioru. PitchAPI pozostaje źródłem statystyk. Wcześniejsze wzmianki o STS są historyczne.

| Zadanie | Stan / następny krok |
| --- | --- |
| A — źródła pozabramkowe (#190) | A5 VALUE_CHECK_DONE; A6 PERIOD_LABELS_AND_ADDITIVITY_VERIFIED 7329/7335; ARCHIVE_HOST_BYTES_VERIFIED_ALL_210; PR #204 MERGED_AND_VERIFIED. Decyzja 03.12: rezygnacja z obowiązkowego potwierdzenia definicji przez PitchAPI przed A7. Zezwolenie na lokalny trening badawczy własnych wartości PitchAPI po eksporcie #204, osobne metryki RETRO (bez historycznego PIT). Superbet: zgodność wyników i reguł pozostaje niepotwierdzona; kontrola empiryczna równolegle, bez automatycznego zatwierdzania i bez pinów operacyjnych. A7: [PR #205](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/205) MERGED_AND_VERIFIED (60 testów PR PASS, main push PASS); CODE_IMPLEMENTED_AND_VERIFIED / OWNER_RUN_REQUIRED. Jeden lokalny przebieg #204 + native retro fit na 7329 z istniejącego A5 index/PEM, udostępnić tylko A7_REPORT. Realny fit jeszcze niewykonany; A8/A9: #206 foundation oraz [PR #207](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/207) CODE_INTEGRATED_AND_TESTED / OWNER_ACTIVATION_REQUIRED, 73/73 PR i main PASS. Adapter istniejącego Step17 encrypted source (33-call cap, ograniczone pokrycie), lokalny runner/ledger/retry, hash-only workflow host, kalibracja 100/50, refit candidate 30/50, instalator godz. Windows. Brak rzeczywistego host dispatch, local scheduler registration, live forecast/settle/calibration/refit. Po odzyskaniu PEM/index: A7, aktualizacja lokalnych skryptów, gh login, pierwszy realny cykl, rejestracja zadania. Nie wysyłać prywatnych danych do publicznego repo. **Blokada A7 — 04.12.2026, 10:21 Europe/Warsaw (informacja właściciela): brakuje klucza prywatnego PEM do odszyfrowania archiwów A5; A7 nie został uruchomiony na rzeczywistych danych. Status: WAITING_FOR_OWNER_KEY. Po odzyskaniu klucza lokalnie zweryfikować dostępność istniejącego indeksu A5, wykonać A7, następnie aktywować A8/A9. Nie wysyłać klucza do czatu ani repozytorium. Brak klucza nie blokuje niezależnych prac B/C nad interfejsem i prezentacją istniejących danych.** Nie zmieniać M0 ani TEST. Nie ponawiać kontaktu z PitchAPI, audytów, ZIP, staging, CI #204. |
| B — interfejs użytkownika | **W TRAKCIE — panel 0.4 w [draft PR #208](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/208).** Kod v0.3: oba CI SUCCESS (47314000063, 47313999991). V0.4: lokalny serwer read-only 127.0.0.1, jeden przycisk aktualizacji, opcjonalny start istniejącego generatora #201 --follow co 30 min, prywatny pakiet bez cache, kontrola Host/Origin i ścieżek. CI testów HTTP PASS (47315417442). Rzeczywisty odczyt zweryfikowanego ledgeru M0: 293 rozliczenia, przypięty main 1e23c43b, job 144980864324 PASS; bez publikacji wierszy. Browser CI 47315355287 FAIL przed testem (Playwright 1.51 nie obsługuje Ubuntu 26.04); naprawa acb93f51 pin Ubuntu 24.04, kolejny [run 47315545866](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/47315545866) SUCCESS — rzeczywisty Chromium desktop/mobile viewport (syntetyczne dane), odświeżanie, zachowanie danych po błędzie, statyczny cache offline; rzeczywisty ledger ponownie 293 PASS. UI offline 47315545828 SUCCESS. Nie oznacza odbioru na urządzeniach właściciela. [Instrukcja 0.4](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/ui/kb3-owner-panel-v1/docs/KB3_OWNER_UI_V4_2026-12-04.md). Brak rzeczywistego importu prywatnego raportu na urządzeniach, słownika, automatycznej synchronizacji Android, hostingu i merge. Następne: lokalny odbiór Windows, uprawniony słownik i prywatny transport/HTTPS Android; nie powtarzać zaliczonego testu Chromium bez zmiany kodu. Nie publikować danych. |
| C — graficzny audyt i kalibracja | **W TRAKCIE — C1/C2 kod częściowo gotowy w draft PR #208 v0.2.** Import istniejącego kb3-readonly-holdout-weekly-research-v1; trafność/Brier/log loss/ECE, per liga i tydzień, dokładnie parowane 3 modele, osobne FIT100/HOLDOUT50/strict post-review, raw/calibrated, reliability SVG i n, GATE16. Audyt ma odrębną migawkę; nie sumować kohort, nie utożsamiać ECE5 z ECE10, nie promować modeli. Brak rzeczywistego odbioru, pełnych danych wszystkich rynków, A7/A8/A9 i automatycznego transportu. Nie powtarzać silnika audytu. |
| D — rzeczywiste kursy | ODŁOŻONE — decyzja o API z kursami należy do właściciela. Po odrębnej zgodzie podłączyć zatwierdzone pakiety wyłącznie Superbet przez istniejący adapter #201, dokładna tożsamość rynku/okresu/strony/linii i dowód czasu. Minimum 1.20 włącznie wyłącznie dla rzeczywistych cen, brak ceny i ROI = null; bez dodatkowych płatnych zapytań lub zakupów. |

B oraz C1/C2 częściowo zaimplementowane w draft PR #208 v0.4, odczyt rzeczywistego ledgeru PASS, Chromium smoke PASS, bez odbioru prywatnego raportu na urządzeniach; D odłożone. Oddzielna weryfikacja naturalnych cykli samouczenia i HOLDOUT pozostaje zadaniem odbiorczym; nie tworzyć ponownie treningu. Formalny GATE17 pozostaje niezależny od warunkowego odbioru 167/3. Nie zmieniano harmonogramów, modeli, chronionego TEST ani zatwierdzeń.

## Bieżąca kolejka operacyjna · 30.11.2026 20:02 UTC

| Obszar | Ostatni pomiar | Następny dowód |
| --- | --- | --- |
| M0 + badawczy kalibrator | 359 M0 / 346 host proofs / 285 settle. Rzeczywisty fit osobnej wersji na 47 parach, 13 zamrożeń shadow. | Osobny host proof i naturalne wyniki dla tej wersji, parowane metryki i przedziały. Wskaźnik raportu pozostaje na M0. |
| P2 / P3 | Pięć niezależnych rynków ma nieodebrane reguły. xG 137 zweryfikowanych obserwacji, ostatnio +5, 0/7 pełnych par last5. | Przyjęte definicje operatora i dostawcy, źródłowe pakiety, dojrzałe wyniki P2. Dla P3 komplet konkretnych last5, piny TRAIN i niezależne publikacje. |
| Publikacja | Weryfikacja na realnej migawce, pierwszy prywatny raport 66 spotkań / 330 wierszy. | Prywatny czytnik odświeża dostępne przyszłe spotkania na podstawie bieżącego main i gałęzi stanu. |
| GATE14/16/17 i HOLDOUT | Formalne bramki otwarte, GATE17 opisowo 167/3. | Odnotować kolejny rzeczywisty naturalny run po #200. |

[Odbiór i polecenia](KB3_OPERATIONAL_ACCEPTANCE_2026-11-30.md) · [Rejestr zmian](ZMIANY.md)

## Decyzja właściciela — GATE17 warunkowy odbiór, 30.11.2026

Ta decyzja ma pierwszeństwo przed wcześniejszym wymogiem oczekiwania na 5 dalszych tygodni jako warunkiem kontynuacji projektu. **Odbiór opisowy warunkowy:** minimum 150 identycznych, rozliczonych i poświadczonych forward meczów trzech silników z minimum 3 ISO-tygodni. Ostatni niezależny audyt [P0–P4](KB3_ONE_PASS_ACCEPTANCE_REPORT_2026-11-30.md) potwierdził 167/3; kryterium opisowe spełnione. Nie wybierać Championa: CatBoost ma najwyższą trafność (58,68%), Elo-only najniższe Brier i log loss (0,56458/0,95249). Osiem tygodni pozostaje wyłącznie warunkiem wiarygodniejszej inferencji tygodniowej, a nie blokadą eksploatacji istniejących prognoz. CI95 do tego czasu pozostaje null; formalny GATE17 nadal PENDING, bez fałszywego PASS. Nie zmieniać historii ani 15/29.

Istniejące harmonogramy GitHub Actions zbierają dane, zamrażają prognozy, rozliczają i oceniają jakość w tle. Dopuszczone są wersjonowane eksperymenty i trening kandydatów na kwalifikujących się danych TRAIN, z niezależnym późniejszym audytem. Nie refitować na FIT/HOLDOUT jako niezależnym teście ani nie zmieniać automatycznie aktywnego modelu; brakujące dane P2/xG pozostają blokadą ich aktywacji, a nie działania M0. Nie uruchamiać dodatkowych płatnych zapytań i nie przywracać automatyzacji godzinowej ChatGPT. Zmiana raportowania statusu opisowego nie jest implementacją automatycznego retreningu.

## Kolejka po jednorazowym odbiorze P0–P4 · 30.11.2026

Obowiązująca kolejka wynika z [raportu odbioru](KB3_ONE_PASS_ACCEPTANCE_REPORT_2026-11-30.md) i ostatniego rzeczywistego settle ośmiu lig. Poniżej pozostaje historia wcześniejszych checkpointów. [ZMIANY.md](ZMIANY.md)

| Obszar | Stan po odbiorze | Następny wymagany dowód |
| --- | --- | --- |
| P0 HOLDOUT50 | Naprawa spójnego odczytu z rewizji settle. Odtworzono oba błędy wejściowe i przeprowadzono audyt read-only. | Pierwszy kolejny naturalny cykl istniejącego harmonogramu `NIEPOTWIERDZONY` do chwili pojawienia się jego logów. |
| P1 M0 / GATE16 | 285 rozliczonych i 346 poświadczeń. FIT 100, HOLDOUT 50, post-fit 138, strict post-review 20. `GATE16=PENDING`. | Większa niezależna kohorta zamrożona po 23.11 02:47:33 UTC, z dowodem przed cutoff i rozliczeniem po maturity. |
| P1 GATE17 | 167 identycznych meczów, 3/8 tygodni. `CI95=null`, `GATE17=PENDING`. | Pięć kolejnych niezależnych tygodni i rzeczywisty bootstrap tygodniowy na dokładnie wspólnych meczach. |
| P2 #190 | Kod Poisson/ujemny dwumianowy i append-only ledger w `main` przez #194. Osiem `UNKNOWN`. | Zatwierdzona semantyka 90 min oraz definicja operatora per rynek i rewizja, potem oryginalny dowód zamrożenia i wyniku. |
| P3 xG / ensemble | Prototyp badawczy. Ostatni pomiar źródeł 0/17 pełnych par last5, V3-R 0 nowych prognoz. | Uprawnione źródła as-of z obiema piątkami, przypięty TRAIN oraz poświadczone oryginalne zamrożenia bazowe i wcześniejsze wagi ensemble. |
| Trzy shifted / GATE14 strict / prywatny magazyn | Tożsamości natywne zachowane w kwarantannie. Brak dowodu pierwszej publikacji. Dostęp do magazynu `NIEPOTWIERDZONY`. | Lokalna weryfikacja obu stron i oficjalnego wyniku 90 min. Osobno potwierdzenie praw dostawcy i konfiguracji magazynu. |
| P4 automatyzacja | Podsumowanie jednorazowego odbioru. Harmonogramy natywne bez zmian, godzinowa automatyzacja ChatGPT pozostaje wyłączona. | Stan kolejnego audytu ustala rzeczywisty receipt i log istniejącego cyklu. |

Formalnie 15/29 według dotychczasowego rejestru. W najnowszym forecast jest 356 zamrożeń. Liczba dowodów hosta z ostatniego settle wynosi 346. Ledger legacy ma osobną populację. [Receipt settle](../data/pit_sidecar/m0_720_eight/2026-11-30/settle-032905190112/RECEIPT.json) · [Receipt forecast](../data/pit_sidecar/m0_720_eight/2026-11-30/forecast-034245232104/RECEIPT.json)

---

## Aktualizacja obowiązującej kolejki — 30.11.2026

Poniższa aktualizacja zastępuje nieaktualne statusy i liczniki historycznej migawki 24.11, która pozostaje niżej jako dokument dowodowy. Zawsze sprawdzać późniejsze wpisy [ZMIANY.md](ZMIANY.md) i rzeczywiste receipts. Nie ponawiać zadań zakończonych.

| Obszar | Stan 30.11 | Następna akcja |
| --- | --- | --- |
| ESP host proofs / TUR 9 / PR193/196/197 | ZAKOŃCZONE | Nie powtarzać napraw. Naturalny cykl 30.11: 346 poświadczonych, 285 rozliczonych; kolejny forecast +10 = 356 zamrożonych, nowych proofs nie zakładać. |
| P0 HOLDOUT50 | OTWARTE | Naprawić drift bazy względem settle receipt bez osłabiania guardów; rzeczywiste CI i niezależny review. |
| P1 audyt i GATE16 | CZĘŚCIOWO WYKONANE | Audyt 285 i per liga/bin zweryfikowany; 138 post-fit nie oznacza strict post-review, T=.7 nie zmieniać. |
| P1 GATE17 | ZBIERA DANE | 167 wspólnych, 3/8 tygodni; 5 dalszych bloków, CI95, pełne porównanie challengerów. |
| P2 issue #190 / PR194 | DRAFT, NOWE REGRESJE | Kod i 3 nowe testy w head 1cc14dc6f216f012af8d6074a55bd46052657cb2, CI niepotwierdzone. Osiem UNKNOWN; nie zatwierdzać bez dowodów. Następnie syntetyczny prototyp pozabramkowy i osobny ledger po odbiorze targetu. |
| P3 xG5/V3-R | AUDYT WYKONANY, BADANIA OTWARTE | Nie duplikować ablacji 1457/625. Przygotować niezależny forward challenger xG/ensemble na poświadczonych danych, bez auto-promocji. |
| 3 shifted / GATE14 strict / private store | ZABLOKOWANE DOWODEM | Lokalny dowód źródeł i zgodności; nie żądać sekretów, nie publikować plaintext, nie blokować innych prac. |
| P4 automatyzacja | GODZINOWA WYŁĄCZONA | Jednorazowy kompleksowy cykl Codex według [specyfikacji i kryteriów odbioru](KB3_CODEX_ONE_PASS_ACCEPTANCE_2026-11-30.md); istniejące harmonogramy GitHub Actions bez zmian. |

Formalnie 15/29. Bez dodatkowych płatnych zapytań, refitu, promocji i naruszania TEST. Szczegóły metryk i dowodów w wpisie KB3-P1-P4-AUDIT-AND-ACTIVE-QUEUE w ZMIANY.md.

---

**Checkpoint:** 24.11.2026, Europe/Warsaw. **Jedyny punkt odniesienia dla bieżących rekomendacji:** poniższa tabela *razem z najnowszym realnym M0 receipt*. Ten dokument jest migawką i **nie aktualizuje się automatycznie**. Przy następnych odpowiedziach najpierw odczytać najnowszy receipt i tę tabelę. Starsze liczby w issue #188 (60, 49 i 8) są wyłącznie historyczne.

**Zasada oznaczeń:** `WYKONANE` = działający kod/odbiór potwierdzony; `DZIAŁA — ZBIERA DANE` = mechanizm funkcjonuje, ale formalna jakość/nowa kohorta wciąż otwarte; `ZABLOKOWANE` = wymaga konkretnego dowodu lub rzeczywistego wyniku, nie powtarzać implementacji; `DO ZROBIENIA` = konkretna nowa praca, której dotąd nie zakończono. Statusy **nie** zastępują formalnych GATE.

## Najnowsza potwierdzona migawka M0, bez łączenia z innymi bazami

Źródło: [prawdziwy M0 720 eight-league settle RECEIPT z 24.11 godz. 06:05:29 UTC](../data/pit_sidecar/m0_720_eight/2026-11-24/settle-060525722082/RECEIPT.json), commit [182a5909](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/182a590980f644ca680d4532386b81efcd3833c4).

- **286** rzeczywiście zamrożonych/host-verified forward M0, **211** rozliczonych, **75** pending; `286 = 211 + 75` (PASS spójności tego reportu), w tym **+3 nowe rozliczenia**: POL `m_1P2k40`, ITA `m_08lkfg`, ESP `m_3jVoFq`.
- Dokładne uzasadnienie **75 pending w tej migawce**: **63** `RESULT_MATURITY_3H_NOT_REACHED` (czasowo niedojrzałe **w chwili tamtego runu**, nie wolno ekstrapolować na bieżącą godzinę); **9** `PROVIDER_RESULT_MISSING`, wyłącznie TUR: `m_0DtFS8`, `m_2Nqkzr`, `m_1J9qAA`, `m_4Nltap`, `m_42ahTy`, `m_0d0c1o`, `m_1lrxfA`, `m_053xJU`, `m_3tsGl4`; **3** `KICKOFF_CHANGED_REVIEW_REQUIRED`: FRA `m_1ronn6`, FRA `m_264TKg`, POL `m_4dpQ5H`. `63+9+3=75`.
- `post_fit_newly_created_settled_verified=64` w nowym raporcie M0 — to **nie** jest liczba zupełnie nowych prognoz po pierwszym przeglądzie HOLDOUT50. Pierwszy osobny [read-only HOLDOUT audyt GitHub Actions](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/45325304267) potwierdził FIT100+HOLDOUT50, ale wtedy `strictly_new_after_review_n=0`. Po +3 rozliczeniach potrzebny nowy taki sam audyt, zanim podamy liczbę kwalifikującą.
- Trzy porównywane silniki M0/Elo-only/CatBoost no-xG: **138 identycznych rozliczonych spotkań** w **trzech** ISO-tygodniach `2026-W45, W47, W48`, w tym tylko **3/8** wymaganych bloków; brak **5** niezależnych tygodni i rzeczywistych 95% CI. `GATE17=PENDING`.
- Odseparowany ledger `data/forward_m0/kb3_forward_m0.sqlite` z trzema ligami ma osobny prawdziwy [run 24.11 o 06:27 UTC](../data/pit_sidecar/m0_postmatch/2026-11-24/run-062753990778/M0_POSTMATCH_AND_CALIBRATION_REVIEW.json): 2 nowe rozliczenia i 79 łącznie. **Nie dodawać tego 79/2 do 211 M0 ośmioligowego**, bo zbiory i kryteria są odrębne. Dane `data/test_markets` również są odrębnym ledgerem.

## Rejestr bez ponawiania gotowych prac

| Priorytet | Obszar | Stan | Już zrobione — dowód | **Jedyna rzeczywista następna akcja** |
| --- | --- | --- | --- | --- |
| P0 | M0 forward freeze i settlement 8 lig | **DZIAŁA — ZBIERA DANE** | [run 24.11 +3](../data/pit_sidecar/m0_720_eight/2026-11-24/settle-060525722082/RECEIPT.json); [workflow](../.github/workflows/kb3-step16-m0-720-eight-forward.yml); [poprawki PR #189](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/189) MERGED | Czekać na następny **autentyczny** settle/receipt; nie przerabiać generatora ani ponownie zakładać automatyzacji |
| P0 | Wyniki TUR | **ZABLOKOWANE** w tych 9 meczach (inne ligi działają) | `9 PROVIDER_RESULT_MISSING` z 24.11; guard braku TUR w provider catalogue już naprawiony w [PR #186](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/186) | Gdy rzeczywisty provider ponownie poda poprawny final result, sprawdzić dokładny ID/teams/kickoff; nie wprowadzać fikcyjnych wyników i nie powtarzać naprawy katalogu |
| P0 | 3 zmienione kickoff | **ZABLOKOWANE** na końcowym manual review | [oficjalne terminy jako kandydaci](../data/audits/KB3_SHIFTED_KICKOFF_EXTERNAL_CROSSCHECK_2026-11-24.json); [czytnik źródeł w PR #189](../scripts/kb3_review_shifted_kickoff_source.py) | Bezpiecznie i **lokalnie** użyć istniejącego klucza **prywatnego właściciela** do odczytu oryginalnych nazw drużyn; porównać obie strony, final 90 min; dopiero wtedy osobna, audytowalna decyzja. Nie uploadować klucza ani nie rozliczać automatycznie |
| P0 | CI i kod po Codex | **WYKONANE** dla PR; osobny push CI wymaga identyfikatora | [5/5 realnych PR CI PASS](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/189); [merge 582a16fe](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/582a16fef755ea3e8414867d44f83fcff298b0c7); 24.11 live M0 settle po merge potwierdza działanie procesu | Ustalić identyfikator nowego *push* GitHub Actions i jego rezultat; nie przedstawiać PR PASS jako osobnego push PASS |
| P1 | GATE15: 1X2, double chance, O/U goli, BTTS, gole drużyn | **WYKONANE** w zakresie matematyki i rejestru rynkowego | [formalny GATE15 PASS](STEP_15_FINAL_ACCEPTANCE_2026-10-29.md), [ledger 28 wyborów/fixture](../src/kb3_test_market_ledger_v1.py), [21.11 audyt](../data/audits/KB3_FORWARD_MARKET_AND_V3R_AUDIT_2026-11-21.json) | **Nie tworzyć ponownie O/U i BTTS**. Oddzielnie doskonalić jakość i dostęp do rzeczywistych kursów, nie domniemywać ROI |
| P1 | GATE16 / kalibracja M0 | **DZIAŁA — ZBIERA DANE** | [100 FIT + 50 HOLDOUT, T=0.7, CI PASS](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/45325304267), [read-only review](../scripts/kb3_review_postfit_readonly.py) | Nowe rozliczone forecasty **zamrożone po pierwszym review HOLDOUT50**; Brier/logloss/ECE w kolejnych niezależnych próbach. Nie refitować T na HOLDOUT; `GATE16=PENDING` |
| P1 | GATE17 / benchmark trzech silników | **DZIAŁA — ZBIERA DANE** | [138 same-fixture / 3 ISO weeks](../data/pit_sidecar/m0_720_eight/2026-11-24/settle-060525722082/RECEIPT.json), [paired scorer](../src/kb3_step17_engine_comparison.py) | Zbierać następne **5 niezależnych ISO-tygodni** i rzeczywiste `cluster bootstrap ci95`; później badawczo przygotować zamrożone modele xG/ensemble — nie wystawiać zwycięzcy, `GATE17=PENDING` |
| P1 | Statystyki last5 (core5/xG i V3-R) | **DZIAŁA — ZBIERA DANE**, nie pełne modele rynkowe | [Issue #181](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/181), historyczne source snapshots, opcjonalne `NaN+reason` | Poszerzać tylko prawdziwe braki źródeł i mapowania; nie zastępować nieznanych wartości 0, nie mylić retrospektywnego core5 z formalnym PIT |
| P2 | Faule/kartki/rożne/strzały jako **nowe rynki** | **P2-01 WYKONANE (read-only coverage); P2-02 ZABLOKOWANE definicjami; P2-03/04 DO ZROBIENIA** | [Prawdziwy audyt 7592 rekordów z 9 rozgrywek](../data/audits/KB3_P2_NON_GOAL_COVERAGE_VERIFIED_2026-11-24.json), [PR #191 MERGED](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/191), [GitHub CI SUCCESS #45417378956](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/45417378956), 9/9 testów; 5805/7592 pełnych par żółtych kartek. To źródłowe nazwy statystyk, nie dowód 90min ani pregame PIT | [Issue #190](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/190): potwierdzić autentyczne period/events i definicje bukmacherskie; następnie oddzielne, forward-only model → freeze → settlement → kalibracja. Nie powtarzać GATE15 ani nie uznawać historycznych danych za gotowe typy |
| P2 | Historyczna pierwsza publikacja PitchAPI 2023–2025 | **ZABLOKOWANE dowodowo**; nie blokuje P0/P1 | [FORWARD FIRST 23.11](KB3_FORWARD_FIRST_HISTORY_PIT_POLICY_2026-11-23.md), `GATE14-B=PASS`, ściśle oryginalne `GATE14_STRICT=PENDING` | Ograniczony badawczy backfill raz/tydzień; jeśli provider nie ma dokumentu first publication, nie fałszować dat ani nie zatrzymywać forward M0 |

## Twarde kolejki i warunki zamknięcia

1. **Rozliczenia**: kontrola kolejnego prawdziwego M0 receipt i nowszych rzeczywistych wyników dla 63 czasowo niedojrzałych *w tamtym raporcie*, bez ręcznego nadpisania istniejących prediction/settlement. Dwa zbiory M0 nie są sumowane.
2. **TUR 9**: prawdziwy nowy wynik native provider + identyfikator i zgodność stron + status finished + 3h maturity; bez tego `PROVIDER_RESULT_MISSING` pozostaje.
3. **KICKOFF 3**: odszyfrowane lokalnie nazwy i natywne team-ID z immutable source oraz niezależny oficjalny wynik po 90min. Publiczne dokładne godziny i hipotetyczne nazwy **nie** są wystarczającym dowodem mapowania; `KICKOFF_CHANGED_REVIEW_REQUIRED` nadal trwa.
4. **GATE16**: wyłącznie obserwacje zamrożone po pierwszym `reviewed_at_utc` 23.11 02:47:33 UTC, odpowiednie nowe settlement i ocena per liga/tydzień; nie przeliczać FIT/HOLDOUT jako nowych testów jakości.
5. **GATE17**: 8+ niezależnych tygodni i autentyczne paired cluster-bootstrap CI95 na identycznych meczach, dla wymaganych trzech par i metryk; model z xG i ensemble dopiero na własnych prawdziwie zamrożonych wejściach, nie retro-pożyczone pary.
6. **Rynki pozabramkowe**: wydzielony #190, nie duplikować gotowego kroku 15 ani pomijać event/score/period definicji. Obecność statystyk last5 to etap danych, nie status `MARKET_PASS`.

## Granice zmian tej operacji

Ten nowy rejestr działań **nie modyfikuje** kodu prognoz, modeli, SQLite, starych prognoz, parametrów, GATE14/15/16/17, produkcji, Championa, chronionego ENG TEST i API keys; nie wywołuje PitchAPI. **Formalne kroki pozostają 15/29**. Nie traktować samego uporządkowania dokumentacji i issues jako certyfikacji ani nowych rozliczeń.

Utrzymanie: aktualizować powyższe liczby tylko po nowym rzeczywistym `RECEIPT`, wszystkie zmiany dokumentować append-only w [`ZMIANY.md`](ZMIANY.md), zadania w [#188](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/188) i [#190](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/190). Nie otwierać nowych issues dla już istniejących kroków bez weryfikacji statusu.
