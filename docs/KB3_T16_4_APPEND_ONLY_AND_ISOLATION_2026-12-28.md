# KB3 T16.4 — rozliczenia historyczne, izolacja prób i odbiór z 28.12.2026

**Preflight FRA/POL 3/3, kwarantanna nadal aktywna. TRAIN 0/8, niezależne EVAL 0/8.** Podstawa odczytu `main` to `16ed5b7420d7da826b2a0f63fb3428d9b580a8fc`. Kontynuacja [przeglądu właściciela](KB3_SHIFTED_KICKOFF_OWNER_REVIEW_2026-12-28.md) oraz [fazy 2](KB3_T16_4_REPAIR_PHASE2_2026-12-28.md).

## Pięć pakietów i trzy historyczne przypadki

Zweryfikowano SHA256 obu ZIP i SQLite oraz zgodność 15 plików w obu ZIP z repozytorium. Sprawdzono Git blob, długość, canonical SHA256 receipts, chain, zegary i ciphertext SHA256 ze źródeł przypiętych w planie `b19fcb2c50d2407de0a6fdcf8461bfb8659d33306b4ec1526dd12d47737fb5b0`. Z historycznych commitów `612ddba33930d126ed5251215d9dfbcdb76dc43a` (FRA) oraz `53668c3c69b93615a17094a6903cd0e25f8945b3` (POL) odczytano wyłącznie trzy zamrożone prognozy i ponownie obliczono ich canonical SHA256. W aktualnej kopii `main` potwierdzono identyczność prognoz, parę natywnych ID drużyn, przypięty proof hosta, stan pending oraz brak rozliczenia także po natywnym ID. Odczyt HOLDOUT50/FIT100 ograniczono do ID i hashy członkostwa. Chronionego ENG TEST nie otwierano.

| Liga i mecz | Pierwotny → zmieniony UTC | Cutoff względem wcześniejszej godziny | Proof przed cutoffem, pełne minuty | Dojrzałość wg zmienionego terminu |
|---|---|---|---:|---|
| FRA `m_1ronn6`, Auxerre – Paris FC | 07.11 16:15 → 18:00 | 07.11 14:45 | 4321 | 07.11 21:00 |
| FRA `m_264TKg`, Paris Saint-Germain – Troyes | 07.11 19:45 → 20:05 | 07.11 18:15 | 4531 | 07.11 23:05 |
| POL `m_4dpQ5H`, Radomiak Radom – Wisła Kraków | 21.11 19:15 → 19:45 | 21.11 17:45 | 8495 | 21.11 22:45 |

Odstęp proof od kickoffu wynosi odpowiednio 4411, 4621 i 8585 pełnych minut. Próg dojrzałości to zmieniony kickoff + 3 godziny. Jest spełniony na obu odczytach z 28.12. Zachowane proof rekordy `actions-artifact:13335635297` i `actions-artifact:14177479404` mają prawidłowe hash, chronologię i spójność z zamrożeniami. Pobranie tych dwóch pierwotnych ZIP z GitHub zwraca HTTP 404. Bajty prognoz porównano z zachowanymi Git blobami i późniejszymi zweryfikowanymi archiwami. [Metadane preflight z hashami](../data/audits/KB3_T16_4_SHIFTED_OFFLINE_PREFLIGHT_2026-12-28.json).

Publiczne źródła ligowe odczytano **28.12.2026, 09:47:14–09:47:15 UTC**. Koniec przedziału jest konserwatywnym czasem naszej obserwacji. Wszystkie trzy rezultaty regulaminowe są zgodne z przypiętym odczytem z 24.11. Odczyt zachowano jako znormalizowane fakty z renderu. Godzina pierwszego upublicznienia wyników pozostaje nieustalona. W powiązanych decyzjach LFP znaleziono sankcję wobec asystenta Auxerre i sankcję dotyczącą trybuny PSG, bez zmiany wyniku. W sprawdzonych źródłach dla POL nie znaleziono decyzji zastępującej rezultat. [Komunikat LFP o zmianie terminów](https://www.lfp.fr/article/les-coups-d-envoi-de-aj-auxerre-paris-fc-et-psg-estac-troyes-decales), [relacja Ligue 1](https://ligue1.com/en/articles/l1_article_6054-j10-les-enseignements-du-week-end-ligue-1-2026-2027), [decyzje LFP z 12 listopada](https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-12-novembre-2026), [decyzje LFP z 18 listopada](https://www.lfp.fr/article/commission-de-discipline-les-decisions-du-18-novembre-2026), [pierwotny terminarz Ekstraklasy](https://ekstraklasa.org/aktualnosci/terminarz-15-kolejki-202627/), [relacja Ekstraklasy](https://ekstraklasa.org/mecz/3141ed0a-7da2-482a-8126-065afd29c91d/radomiak-radom-wisla-krakow/relacja/).

Publiczne wyniki, SHA i zegar obserwacji są dostępne do przeglądu w roboczym pakiecie. Maszynowe uwierzytelnienie natywnego mapowania na potrzeby rozliczenia nadal należy wykonać lokalnie z właściwym kluczem. W tej sesji nie użyto klucza. Wcześniejszy zrzut terminala pozostaje dowodem zgłoszonym przez właściciela. Dwa NED pozostają poza zakresem rozliczenia do czasu rzeczywistej dojrzałości i dowodów.

## Procedura rozliczenia

1. Ustalić bieżącą rewizję `main` przez odczyt Git. Sprawdzić SHA256 istniejącego artefaktu ZIP z metadanymi GitHub oraz bajty SQLite z bazą przypiętego commita. Uruchomić preflight na kopii odczytowej z rzeczywistym czasem publikacji snapshotu w UTC.

   ```bash
   python -m research.t16.shifted_kickoff_append \
     --db /path/to/verified.sqlite \
     --db-sha256 7338dcde5134bce1fe83657be4417db02efcfa8c510015e4cf98a1ee5c1f08e0 \
     --snapshot-as-of 2026-12-28T02:23:07Z
   ```

   Powyższe piny służą do reprodukcji tego audytu. Przy późniejszym odbiorze użyć bieżących, niezależnie zweryfikowanych wartości. Preflight sprawdza dowody tożsamości i czasu, stan pending, HOLDOUT50/FIT100 po metadanych i istniejące rozliczenia po obu kluczach.

2. Na maszynie właściciela zweryfikować roboczy pakiet i uwierzytelnić jego ostateczną postać. Pakiet ma zawierać bieżący pin snapshotu, tożsamość w kolejności gospodarz–gość, rzeczywisty początek i koniec obserwacji UTC, źródło ligowe i SHA256 pliku `<sha256>.capture`, rezultat po 90 minutach z doliczonym czasem, status rozegrania, wynik sprawdzenia decyzji administracyjnych i opis wykrytego użycia przez innych odbiorców. Godzinę pierwszej publikacji podać tylko przy dostępności odrębnego dowodu. Kontrola ENG dotyczy zakresu tożsamości FRA/POL. Wymagać udokumentowanego rozstrzygnięcia rozbieżności, szczególnie gdy obecny wynik różni się od publicznego dowodu z 24.11. Finalny pakiet ma mieć schemat `KB3_T16_4_SHIFTED_OFFICIAL_REVIEW_V1`, rzeczywiste `reviewed_at_utc`, identyfikator recenzenta oraz wartości z walidatora w kodzie. Zapisać hash finalnych bajtów w osobnym uwierzytelnionym zapisie. Samodzielnie obliczony hash z tego samego katalogu sprawdza integralność bajtów. Roboczy pakiet zawiera jawne pola oczekujące na odbiór.

3. Na tym samym preflight dodać `--owner-key`, `--review-packet` i `--review-packet-sha256`. Podać lokalną ścieżkę klucza. Narzędzie sprawdza odcisk właściciela i uruchamia istniejący odczyt zapieczętowanych źródeł, porównuje wynik review z przypiętym cross-checkiem, sprawdza hashe plików i kolejność zegarów. W trybie odczytowym zwraca wyłącznie hashe zdarzeń. Klucz oraz pliki z wynikami pozostają w prywatnym katalogu.

4. Opcjonalny zapis badawczy wymaga jawnego `--stage-research-journal /private/shifted.t16-4-research.sqlite` i `--current-main-revision <rzeczywisty SHA>` odpowiadającego świeżo pobranemu `origin/main`. Narzędzie porównuje bajty snapshotu z Git blobem bieżącej rewizji, odrzuca obcą bazę i alias, a następnie dopisuje całą paczkę w izolowanej transakcji SQLite. Blokada zapisu serializuje równoległe próby. Unikalność według forecast ID i `(source, league, season, native_match_id)` odrzuca zmianę istniejącego przypadku. Identyczny replay zwraca 0 dopisków. Każda sprzeczność anuluje transakcję. Triggery badawczego SQLite blokują UPDATE, DELETE i bezpośredni REPLACE. Zegar stagingu jest osobny od zegarów wyniku oraz zamrożenia. Wszystkie trzy zdarzenia mają zakaz wejścia do nowego niezależnego TRAIN/EVAL.

5. Zapis produkcyjny wymaga odrębnej decyzji właściciela i zatwierdzonego trybu pisania. Na etapie decyzji ponownie sprawdzić bieżący ledger i odbiorców w warunkach wyłączności istniejącej ścieżki zapisu. Ponowić kontrolę duplikatów po obu kluczach oraz porównać pin oryginalnego freeze, receipts i autoryzowanego wyniku. Przy jakiejkolwiek różnicy pozostawić kwarantannę. Integracja musi dopisać odrębne zdarzenie rozliczenia atomowo, z jego identyfikatorem, zegarem rejestracji i pinami. Po commicie porównać stare frozen i settlement piny z poprzednim stanem i powtórzyć identyczne żądanie z oczekiwanym wynikiem 0. Obecny kod jest badawczy. Wykonanie tej procedury nie wymaga zmian pętli P0/R13.

## Odczyt istniejących runów

| Tor | Najnowszy istniejący run | Artefakt i zweryfikowany wynik |
|---|---|---|
| M0-720, schedule | [52207339591](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/52207339591), 28.12 02:09 UTC, SUCCESS | 18013958582, SHA256 ZIP `a8ee40119e26b4e7ec84729d329ecb78d37e2ef31fe5d59b1d9bf114beb8b176`, SQLite `e53bbde25f749cb1db7368d476980ff4207dcbc424c5352267409dc8e24e9961`. 519 prognoz, 498 rozliczeń, 21 pending, godzina rozliczenia 02:10:51 UTC. |
| M0-720, istniejący dispatch | [52208821755](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/52208821755), 28.12 02:21 UTC, SUCCESS | 18015197434, SHA256 ZIP `45b018d49a2be78cf6c1d0ad6be23182990ed1a304b857c518ea2ce914690ff9`, SQLite `7338dcde5134bce1fe83657be4417db02efcfa8c510015e4cf98a1ee5c1f08e0`. 531 prognoz, 498 rozliczeń, 33 pending, 519 proof. +12 prognoz względem planowego settle, identyczne wcześniejsze metadane/proof i piny rozliczeń. Najświeższy snapshot z 02:23:07 UTC jest identyczny z bazą z `16ed5b7`. |
| HOLDOUT50, schedule | [52216430256](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/52216430256), 28.12 03:22 UTC, FAILURE | Krok regresji zakończony błędem przed audytem, upload pominięty, 0 artefaktów. Head `cfdec7c` sprzed `078ab9d`. Pięć ostatnich runów 24–28.12 zatrzymało się na tym kroku. Dla 26–28.12 rejestr potwierdza stary test 8 tygodni. Ostatni pomyślny run [51239808930](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51239808930) z 23.12 ma artifact 17623247639, SHA256 wg GitHub `323ad139461f515524c965a34c32d3c38ec441039a5ac1a540c94b296a749210`. Sprawdzono wyłącznie jego metadane. Odbiór planowego runu po poprawce nadal oczekuje. |
| Operational Offline, schedule | [51060004882](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51060004882), 22.12 12:41 UTC, SUCCESS | 17547633133, przeliczony SHA256 `adea631130ac30e441b3d1e19fc90c289b42b32f63d5da240a84e6c00ebe58e3`. Receipt 503 frozen/proof oraz 489 settled. Run zarejestrował istniejący kandydat TRAIN276 jako STAGED. |
| Operational Offline, najnowszy refresh | [52207581398](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/52207581398), 28.12 02:11 UTC, SUCCESS (`workflow_run`) | 18013848751, przeliczony SHA256 `7f4300011e59606c6f4f6473f686ce713dac19bcbbb3ea3d6a26b366fcc1619b`. Receipt 519 frozen/proof, 498 settled, 16 przyszłych fixture, `train=null`. Obie ocenione wersje wskazują KEEP_ACTIVE i nie mają CI95. Stan #201 `8717ae0155002c2d9a6101b148b7eff52b0096b8`. |

## Konflikty 28 kandydatów i warunek rzeczywistej izolacji

| Liga | Propozycja | Proof M0 / brak | Zamrożenia w każdej z 3 wersji #201 | Step17 i P1, osobno | V3-R |
|---|---:|---:|---:|---:|---:|
| ESP | 9 | 5 / 4 | 5 | 9 | 5 |
| FRA | 9 | 5 / 4 | 5 | 9 | 5 |
| ITA | 10 | 6 / 4 | 6 | 10 | 6 |
| **Razem** | **28** | **16 / 12** | **16** | **28** | **16** |

- W Step17 wszystkie 28 mają dwie prognozy challengera, Elo-only i CatBoost no-xG. W P1 wszystkie 28 mają zamrożenie sześciu cech. W obu tabelach proof hosta przypada na 4 przypadki w tym snapshotcie (ESP 2, FRA 0, ITA 2). To powiązania po tożsamości, także przy innych ID prognoz. V3-R obejmuje te same 16 tożsamości co #201. Zero kandydatów figuruje w sprawdzonych rozliczeniach lub TRAIN/evaluation #201, FIT100, HOLDOUT50 oraz jako rozliczenie M0-720. Zero odpowiedników w sprawdzonym M0 trzy ligi i w tabeli obserwacji native xG. Na 02:23:07 UTC wszystkie 28 pozostawało przed terminem, a snapshot poprzedza utworzenie propozycji. [Wynik dla każdego ID i źródła](../data/audits/KB3_T16_4_COHORT_CONFLICT_REVIEW_2026-12-28.json).
- Dla #201 porównano klucze z `models[version].freezes`, `settlements` i `members` trzech przypiętych manifestów oraz obecność proof. Step17 i P1 sprawdzono w tabelach zamrożeń i proof z M0-720, według parent ID oraz pary liga/native ID. V3-R sprawdzono po przypiętej ścieżce zamrożenia `data/v3r_shadow/forecasts/<liga>/<native>.json`. M0 trzy ligi porównano po kluczach fixture z tabeli prognoz i obecności wpisu settlement. Żaden z tych odczytów nie wymagał etykiet HOLDOUT50 lub ENG TEST.
- Działający Operational Offline wykonuje `settle` i `evaluate` po naturalnym odświeżeniu. Post-fit, porównania Step17/P1 i pozostałe badania mogą użyć tego samego meczu po dojrzałości. Nie ma poświadczonego wykluczenia w każdej z tych ścieżek przed cutoffem 02.01.2027 10:00 UTC. Nie ma pełnych aktualnych ID-only inwentarzy prywatnego P0/R13 i wszystkich cross-provider consumerów. Filtrowanie wyłącznie w T16.4 nie chroni przed użyciem poza T16.4. Żadna z 28 pozycji nie jest zarezerwowana ani kwalifikowana. Dostępny bezpieczny wariant to przyszły strumień z uprzednio udowodnioną izolacją wszystkich właściwych odbiorców, bez zmian istniejących chronionych zakresów i działających pętli.
- Naprawiony guard sprawdza kanoniczny klucz przy innym forecast ID również w bieżącym audycie propozycji. Odrzuca nieuzgodnioną przestrzeń ID lub sprzeczne mapowanie. Historyczny raport baseline odtworzono co do bajtu.

## Platt per liga

| Liga | Non-HOLD, arytmetyczny górny limit | Zweryfikowany niezależny TRAIN | Potwierdzone klasy 1/X/2 | EVAL po freeze, pary / tygodnie ISO |
|---|---:|---:|---|---|
| BEL | 57 | 0 | 0/0/0 | 0/0 |
| ESP | 66 | 0 | 0/0/0 | 0/0 |
| FRA | 45 | 0 | 0/0/0 | 0/0 |
| GER | 55 | 0 | 0/0/0 | 0/0 |
| ITA | 63 | 0 | 0/0/0 | 0/0 |
| NED | 53 | 0 | 0/0/0 | 0/0 |
| POL | 49 | 0 | 0/0/0 | 0/0 |
| TUR | 60 | 0 | 0/0/0 | 0/0 |

W każdej lidze brakuje udokumentowanej podstawy 80 TRAIN z co najmniej 20 w każdej klasie. Po ewentualnym niezależnym fit i rzeczywistym freeze kandydata trzeba zebrać co najmniej 100 oddzielnych par w przynajmniej 7 tygodniach ISO na ligę. Kolumna Non-HOLD zawiera wcześniej użyty materiał i nawet jako górne ograniczenie nie dochodzi do 80. Badawczy screening odrzuca teraz duplikaty wewnątrz zbioru, mieszanie lig i EVAL, którego zamrożenie przypada przed lub w tym samym czasie co freeze kandydata. Formalne bramki i polityka [TRAIN80](KB3_T16_4_TRAIN80_POLICY_2026-12-23.md) zachowują dotychczasowe progi.

## Testy i stan zmian

Kod i testy w commicie `1bceb00f4e8e5c66d135b7953aa70025deebe647`. **156/156 lokalnych testów PASS** w Pythonie 3.12, z zależnościami `config/step16_ci_requirements.txt` i istniejącymi binariami modeli. W tym 85 T16, 36 regresji używanych w HOLDOUT50 oraz 35 dla Operational Offline, M0-720, Step17 i P1. Self-test HOLDOUT50 oraz kompilacja T16 PASS. Testy offline obejmują replay bez zmiany bajtów bazy badawczej, równoległy zapis, rollback całej paczki po konflikcie, UPDATE/DELETE/REPLACE, pin pakietu i treści, brak dowodów, zamianę stron, nieprawidłowy okres, sprzeczny wynik, obserwację przed dojrzałością, zły crosswalk oraz granice TRAIN79/80, klasy 19/20, EVAL99/100 i 6/7 tygodni. Dwa odczyty rzeczywistego preflight zwróciły identyczne bajty o SHA256 `9e91a1dd598283e3e426c81a66b406928c59a1fd3f94e1029103e52f77a622da`. Próba założenia dziennika dla rzeczywistych przypadków bez wymaganego dowodu została zablokowana przed utworzeniem pliku. Hashe źródeł przed i po odczycie są identyczne. Osobny odbiór z lokalnym kluczem i autoryzowanym pakietem nadal oczekuje.

0 nowych wywołań sportowego API, uruchomień lub powtórzeń workflow, dopisków rzeczywistych, aktywacji rezerwacji, rzeczywistych fitów i promocji. Zakres zmian ogranicza się do diagnostyki, testów i dokumentacji na lokalnej gałęzi badawczej. Produkcja, konfiguracja modeli i zabezpieczeń, budżety, HOLDOUT50, ENG TEST, P0 i R13 pozostają poza zmianą.
