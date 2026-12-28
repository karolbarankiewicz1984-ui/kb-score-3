# T16.4 — odbiór prac naprawczych 28.12.2026

Gałąź `research/t16-4-append-only` od `81de2d2a422345a6467f688914f7c40901127131`. Kod i testy w `e8088538d98140db48c01fa30efce66897a4c654`. [Zapis dowodów](../research/t16/evidence/repair-2026-12-28.json)

## Trzy historyczne rozliczenia

Właściciel 28.12.2026 lokalnie podpisał nową obserwację i uzyskał `OWNER_PUBLIC_OBSERVATION_SIGNED` oraz `OWNER_PUBLIC_OBSERVATION_SIGNATURE_VERIFIED` dla manifestu SHA256 `31ef09271e1d0b7a38743d71b39ddbf335eca7b384d966c4e08f7174d69b1c96`. Źródłem informacji o podpisie jest zgłoszony w rozmowie zrzut terminala właściciela. W tym środowisku zweryfikowano treść manifestu i czterech powiązanych plików. Sam plik podpisu nie był dostępny do niezależnego replayu. Domena `T16.4/public-result-observation/v1` ma zakres publicznego potwierdzenia rezultatu. Rozliczenie używa odrębnej domeny `T16.4/shifted-official-review/v2`. [Manifest](../research/t16/evidence/public-observation-2026-12-28T181732Z/public-observation-manifest.json) · [Procedura podpisu](KB3_T16_4_PUBLIC_RESULT_OBSERVATION_2026-12-28.md)

| Liga i native ID | Wynik z obserwacji | Najwcześniejszy cutoff UTC | Dojrzałość wg zmienionego terminu UTC | Status |
|---|---:|---|---|---|
| FRA `m_1ronn6` | 0:1 | 07.11.2026 14:45 | 07.11.2026 21:00 | Kwarantanna |
| FRA `m_264TKg` | 1:0 | 07.11.2026 18:15 | 07.11.2026 23:05 | Kwarantanna |
| POL `m_4dpQ5H` | 0:0 | 21.11.2026 17:45 | 21.11.2026 22:45 | Kwarantanna |

Odczytowy preflight zweryfikował trzy oczekujące, niezablokowane prognozy w kopii M0 o SHA256 `7338dcde5134bce1fe83657be4417db02efcfa8c510015e4cf98a1ee5c1f08e0`, dowody hosta przed właściwym cutoffem oraz piny pięciu paczek źródłowych, receipts i łańcuchów. Wcześniejszy odbiór właściciela potwierdził lokalnie mapowanie oryginalnego i zmienionego terminu oraz kolejność stron. Pierwszy czas publikacji wyniku pozostaje nieustalony. [Odczytowy preflight](../data/audits/KB3_T16_4_SHIFTED_OFFLINE_PREFLIGHT_2026-12-28.json) · [Mapowanie właściciela](../data/audits/KB3_SHIFTED_KICKOFF_OWNER_OFFICIAL_REVIEW_2026-12-28.json)

W dostępnym materiale są 0/3 oryginalne `.capture` i brak odrębnego podpisanego `owner-review.json`. Bieżące `main` przy odczycie wskazywało `1ce080cfd7be82ece8429dc989c0fc324d28510a`. Git blob ledgera M0 `8d9b6b353654e0e4154045028594e59dac1943be` różni się od `15608c7f2c93bcc0655454664b486015d9a52d0a` w kopii badawczej. Sprawdzono tylko metadane aktualnego pliku. Guard zapisu wymaga po odzyskaniu oryginałów ponownego odczytowego preflightu na aktualnym snapshotcie i dopasowanego podpisanego odbioru. Oryginałów nie odtwarzano. Przyrost ledgera badawczego i produkcyjnego wynosi 0. [Warunki zapisu append-only](../research/t16/shifted_kickoff_append.py)

## Odbiór izolacji konsumentów

Test tworzy kopie zweryfikowanych źródeł Python i dodaje checkpointy do 65 rzeczywistych punktów wejścia. Zakres obejmuje M0-720 i starszy M0, odczyty kalibracji, post-fit, Step17 challengery i native xG, P1, V3-R, #201 TRAIN i EVAL, P0, R13 oraz ledger badań rynków. Właściwy cykl R13 pobrano do izolowanej kopii źródeł z rewizji `5a53ee364d81d228243b444db399519e1db5656c` i sprawdzono jego Git blob oraz zależności. Zaufany launcher określa zakres meczu i poprzedników, osobne gniazdo i przypięty kod. Broker sam rozwiązuje ID w katalogu, sprawdza aktualny head, rolę, pełny zakres wejścia i reguły bramki, zanim udostępni etykiety. Trasy TRAIN i EVAL używają odrębnych gniazd. EVAL wymaga też pinu kandydata z manifestu. [Kod punktów integracji](../research/t16/isolated_consumers.py) · [Projekt i wykaz odbiorców](KB3_T16_4_PROSPECTIVE_ACCESS_DESIGN_2026-12-28.md)

- Macierz sprawdziła 72 kombinacje punktu i roli konkurencyjnej. Zwykłe ID dopuszczono do pierwszej instrukcji oryginalnego ciała funkcji. Odmowy zatrzymały je przed tą instrukcją, także przed pobraniem, freeze, dołączeniem etykiet, odczytem historii i eksportem. Przypadki obejmowały alternatywny forecast ID, alias drugiego dostawcy z potwierdzonym crosswalkiem, mieszane paczki, TRAIN, EVAL, HOLDOUT50, ENG TEST i znane ID poza przyznanym widokiem.
- Pełną ścieżkę zapisu M0 wykonano na jednej syntetycznej prognozie. Podmienione natywne ID zatrzymało zapis przed otwarciem bazy. V3-R wykonał odczyt jednego wiersza w syntetycznym widoku SQLite podmontowanym tylko do odczytu. Odmowy brokera nie uruchomiły loadera etykiet.
- Przestrzenie nazw montowania, PID, użytkownika i sieci różniły się od hosta. Pracownicy widzieli wyłącznie loopback i własne gniazdo. Sprawdzono odmowę otwarcia surowej etykiety, plików historii cech, eksportu, cache, head, kopii SQLite, WAL/SHM, Git, obcych gniazd oraz syntetycznych magazynów HOLDOUT50 i ENG TEST. Wyścig odczytu i zmiany head przeszedł na wspólnej blokadzie.

Rzeczywiste aktywne tożsamości procesów, uprawnienia do dostawców, prywatne eksporty oraz pełne przepływy wszystkich odbiorców pozostają do odbioru. W szczególności M0, Step17 i P1 współdzielą dziś ścieżkę freeze. Ich wywołania w przyszłym środowisku muszą dostać osobne udokumentowane widoki i granicę procesu. Szeroki feed sezonowy lub SQLite dostępne obok brokera pozostają przeszkodą. Test kopiowanych entrypointów dowodzi miejsca odmowy i działania izolacji w środowisku syntetycznym. Aktualne uprawnienia działających P0/R13 wymagają osobnego dowodu rozłączności. Żadna trasa nie została włączona w środowisku produkcyjnym.

## Diagnostyka 456 wystąpień R13

Dwa przypięte katalogi dostarczyły 531 tożsamości M0-720 i 211 tożsamości Step17, w tym 20 par liga–native ID spoza M0. Zachowany eksport zawiera 806 wystąpień, 302 różne pary liga–native ID i 456 wystąpień nierozpoznanych względem M0. Odbiór właściciela potwierdził 361/445 po Step17 oraz 429/377 po A7. [Rejestr odbioru](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#t164--odbiór-diagnostyki-tożsamości-r13-w-userland-28122026)

### Ponowne uzgodnienie z archiwum #249

- Runner w drugiej sesji UserLAnd wybiera zachowany eksport z `15:29:23.041762 UTC` także wtedy, gdy istnieje nowszy. Sprawdza liczebności eksportu, oryginalny crosswalk M0 i odtwarza bazę 350 → 361 → 429 oraz końcowe braki per liga. A7 czyta ze wskazania `private_cohort` w `A89_P0_CONFIG.json`. Sprawdza kanoniczny SHA kohorty, SHA raportu A7 i zgodność receipt kohorty. [Runner i piny](../research/t16/run_r13_metadata_userland.sh)
- Ścieżki wejść #249 pochodzą z `scripts/kb3_r13_shadow_cycle_userland.sh` w rewizji `5a53ee364d81d228243b444db399519e1db5656c`, SHA256 `d2d19237b0457a3cb09229158138452a2e2faf87122e25b42d73e80beb54b2a6`. Odczyt wymaga po jednej kopii `r13-review.*/r13-report.json`, `r13-reuse.*/r13-reuse.json`, `r13-result.*/report.json` z sąsiednim szyfrogramem i `r13-verified.*/receipt.zip`. Oryginalne `verify_archive`, `prepare_plan` i `replay` sprawdzają piny i receipts. Wywołania diagnostyki ograniczają się do tych funkcji i projekcji tożsamości. [Oryginalny replay](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/5a53ee364d81d228243b444db399519e1db5656c/scripts/kb3_r13_received_review.py)
- T04 sprawdza istniejący SHA256 i wybiera kolumny tożsamości z indeksu i obserwacji SQLite w trybie `ro&immutable`. Wybór ogranicza się do natywnych ID z eksportu i jawnych lig. Cache przegląda istniejące pary ZIP i metadanych w `r13-shadow-v1/source-cache` oraz w `source-cache` stanu ze wskazania konfiguracji. Sprawdza SHA lokalnych receipts ZIP, odtwarza łańcuchy oryginalnych ośmioligowych paczek Step17 i wybiera tylko tożsamości z pasujących indeksów. Duplikaty weryfikowanych archiwów, członków ZIP i świadków nie zwiększają pokrycia. Cache bez kopii albo z odrzuconymi receipts ma osobny status. [Odbiór T04](KB3_T04_A7_LOCAL_RECEIPT_DELTA_2026-12-23.md#odbiór-rzeczywisty--23122026-1126-cet)
- Przejścia względem 429/377 są w `delta_against_429_377`. `newly_confirmed` i `lost_to_conflict` składają się na `net_confirmed`. Konflikty ligi, stron i kickoffu są liczone niezależnie, więc te liczniki mogą się pokrywać. Raport obejmuje pozostałe nierozpoznane przypadki i braki dowodu jako agregaty. Prywatne identyfikatory i wartości pozostają w procesie lokalnym. 57 A7 reuse nie nalicza się ponownie. [Diagnostyka](../research/t16/r13_metadata_reconciliation.py)
- Testy rozszerzenia przeszły offline. 31 testów objęło uzgodnienie R13, inwentarz i overlap. Dwie dodatkowe próby syntetyczne sprawdziły pełny przebieg od 806 wystąpień przez oryginalną weryfikację 173 wierszy oraz oryginalne odtworzenie cache z zachowanym receipt. Odrzucono zmieniony szyfrogram, ZIP z niezgodnym SHA i zdublowane kopie nie zwiększyły pokrycia. Sprawdzono pobranie z lokalnych obiektów Git wyłącznie przypiętych plików oraz odmowę runnera przy braku prywatnych wejść. Runner używa istniejącego środowiska `laliga-venv-128` z Pythonem 3.11+ i `cryptography`. Odczyt prywatnych danych oczekuje na uruchomienie na urządzeniu właściciela.

## Pozyskiwanie przyszłych rozłącznych prób

1. Dla każdej ligi osobno prerejestruj źródło, sezon, okres, kolejkę kwalifikacji i referencyjną konfigurację M0. Stosuj kolejność chronologiczną i stałą regułę liczebności. Wyklucz 28 już audytowanych kandydatów, trzy historyczne przypadki kwarantanny, FIT100, HOLDOUT50, ENG TEST i wszelkie wcześniejsze użycie. Policz najwyżej jeden rekord na kanoniczną tożsamość meczu.
2. Przed pierwszym konkurencyjnym freeze, pobraniem lub odczytem etykiety zweryfikuj roster, alternatywne ID i pochodzenie cech. Ustal listę odbiorców oraz ich feedy, poprzedników, archiwa, eksporty, cache i kopie baz. Uzyskaj dowody hosta dla czasu i egzekwowania dostępu na właściwych tożsamościach. Partie kolidujące z działającymi P0/R13 odłóż. Rozszerzenie dopuszczaj dopiero po dowodzie rozłączności obejmującym także późniejsze użycie jako cechy.
3. Po odrębnej decyzji właściciela podpisuj kolejne partie metadanych i wiąż je z aktualnym snapshotem oraz poprzednim manifestem w chronionym rejestrze. Prognozę referencyjną zamrażaj z dowodem hosta do wcześniejszego kickoffu minus 90 minut. Wynik przyjmuj najwcześniej trzy godziny po zweryfikowanym terminie i wyłącznie z autentycznym rozliczeniem. Zachowuj braki, przesunięcia i kwarantannę w ewidencji pokrycia.
4. W każdej lidze do TRAIN zaliczaj wszystkie dopuszczone chronologicznie mecze, aż zgromadzisz co najmniej 80 niezależnych wyników i co najmniej 20 w każdej klasie 1/X/2. Jeżeli przy N=80 którejś klasy brakuje, kontynuuj chronologiczny nabór w tej lidze. Zachowaj wcześniej zatwierdzone przypisania i receipts.
5. Oddzielnym dowodem hosta zamroź kandydata danej ligi po dojrzałości ostatniej użytej etykiety TRAIN. Dopiero późniejsze, oddzielnie zarezerwowane prognozy tworzą EVAL dla tej wersji kandydata. Odbierz minimum 100 niezależnych par referencja–kandydat w co najmniej siedmiu tygodniach ISO (UTC) w danej lidze. Gdy osiągnięto 100 przed siódmym tygodniem, kontynuuj nabór według tej samej reguły. Raportuj pokrycie, braki i obie metryki parowane Brier/log loss według wcześniej przypiętej polityki. Po otwarciu EVAL ta wersja kandydata pozostaje zamrożona.
6. Osobno odbieraj każdą ligę. Dowód techniczny i progi liczebności są warunkami dopuszczenia. Kalibracja i ewentualna promocja wymagają odrębnej decyzji.

| Liga | TRAIN80 | EVAL100 |
|---|---|---|
| BEL | Nie kwalifikuje się | Nie kwalifikuje się |
| ESP | Nie kwalifikuje się | Nie kwalifikuje się |
| FRA | Nie kwalifikuje się | Nie kwalifikuje się |
| GER | Nie kwalifikuje się | Nie kwalifikuje się |
| ITA | Nie kwalifikuje się | Nie kwalifikuje się |
| NED | Nie kwalifikuje się | Nie kwalifikuje się |
| POL | Nie kwalifikuje się | Nie kwalifikuje się |
| TUR | Nie kwalifikuje się | Nie kwalifikuje się |

## Testy i publikacja

- **Wykonane z wynikiem pozytywnym: 313.** 23 testy integracyjne i negatywne na granicy Linux oraz 290 testów jednostkowych i regresyjnych offline, w tym 7 dla diagnostyki R13. Oddzielnie przeszły odczytowy preflight 3/3, weryfikacja treści manifestu 3/3, odczyt przypiętych metadanych katalogów, kompilacja zmienionych modułów i `git diff --check`.
- **Pominięte: 52.** Wyłączono 42 testy uruchamiające syntetyczne ścieżki dopasowania, treningu, promocji lub pełnego cyklu P0, 7 testów opartych na wcześniejszych 28 propozycjach i 2 testy czytające realny ledger etykiet. Jeden test P1 pominięto z powodu braku przypiętego artefaktu wymaganego przez jego zestaw CI. Prywatne dane i tożsamości właściciela pozostają poza środowiskiem odbioru.
- **Nieudane w końcowym przebiegu: 0.** Dwie wcześniejsze próby testu V3-R zatrzymały się na niekompletnym wierszu syntetycznym i zapisie zegara bez wymaganego `Z`. Skorygowano dane testowe i powtórzono pełny odbiór Linux.
- Procedura publikacji sprawdza triggery 153 plików workflow na aktualizowanej gałęzi. Żaden trigger `push` nie dopasowuje nazwy gałęzi. Sprawdzono otwarte PR z tej gałęzi. Oba commity mają `[skip ci]`. Publikacja obejmuje wyłącznie fast-forward istniejącej gałęzi badawczej.
