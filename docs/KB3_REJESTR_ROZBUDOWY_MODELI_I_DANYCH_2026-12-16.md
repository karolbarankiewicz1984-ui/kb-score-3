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

### Powtórny odbiór PR #228 — 16.12.2026, head `fd96ef39712651ea6b7e16eaeac0f4a157875e71`

Draft/open; po poprawce parser coverage, fixture, stats i lineup używa udokumentowanej struktury, shotmap pozostaje jawnie zablokowany (definicje regulaminowe), istnieje offline `plan --from-private` z importem w pamięci, `import-legacy` wykrywa pliki R11b/c i zachowuje rzeczywiste parametry próbki. Codex raportuje 29+14 testów PASS, 0 GET, 13 plików i idempotencję w syntetycznych próbach; brak przebiegu Actions dla tego head podczas odczytu. Niezależnie uruchomiono 28 testów kolektora (pominięto test compare zależny od innych modułów repo) z dokładnego head w izolowanym katalogu tymczasowym z repo testowym: **28/28 PASS**; żadnego live call ani dostępu do realnych plików telefonu. Pierwsze uruchomienie harness miało dwa błędy środowiska (stdin dla multiprocessing i brak `.git`), oba ustąpiły po poprawieniu harness, kod nietknięty. **Zgoda wyłącznie na lokalny offline preview** — osobny sparse checkout, bez writerów/zmian produkcji/kluczy, `plan --from-private`, oczekiwane coverage_files_found=1, pilot_files_found=12, accepted_files=13, kwarantanna pusta. Nie uruchamiać importu trwałego ani collect przed zobaczeniem wyników. Przed live dodatkowo sprawdzić w `regulation_score` udokumentowane `score.after_extra_time` i `went_to_extra_time`/`went_to_penalties` oraz odrzucanie niepewnej dogrywki; obecny kod używa m.in. `extra_time` zamiast `after_extra_time`. Check zakresu POL i offline nie naraża danych; nie omijać zabezpieczeń. Odrębnie potwierdzić rzeczywiste salda/nagłówki i plan konta. Status R11d: **offline preview OPPO oczekuje, live nadal NO-GO**. Nie merge'owano PR.

### R11d — odbiór offline na OPPO, 16.12.2026 22:55 CET

Po stwierdzonym starym checkout (`--from-private` nierozpoznane, bez skutków dla danych) właściciel pobrał head `fd96ef39712651ea6b7e16eaeac0f4a157875e71` w osobnym `~/kb3-r11d` i uruchomił `plan --from-private`. Screenshot: `status=READY`, `mode=OFFLINE`, `coverage_files_found=1`, `pilot_files_found=12`, `accepted_files=13`, `new_receipts=13` **w pamięci**, `pilot_import.quarantine={}`, `quarantine={}`, `lifetime_attempts=0`. POL 23/24: 306 finished, 305 deklarowanych stats; POL 24/25: 306 finished, 306 stats; po jednym zaimportowanym meczu z każdego. Koszt górny: 4 listy +305 stats/sezon, razem 618 prób podstawowych; all_stages_upper_bound=2450 obejmuje hipotetyczną zablokowaną fazę shotmap, nie budżet do realizacji. Wynik potwierdza zgodność parsera z 13 prywatnymi plikami, nie jest dowodem nowego pobrania ani zapisu na dysku. **OFFLINE PREVIEW PASS.** Kolejny krok lokalnie `import-legacy`, a następnie powtórzenie importu z oczekiwanym `new_receipts=0`, pusta kwarantanna, zero API. Przed live nadal wymagane osobne potwierdzenie quota/warunków i korekta guardów dogrywki; bez merge, bez ingerencji w writer A8/A9, bez hurtowego pobierania.

### R11d — trwały import PASS, 16.12.2026 22:57 CET

Zrzut właściciela: `import-legacy` na head `fd96ef39712651ea6b7e16eaeac0f4a157875e71`, 1 katalog +12 plików, `accepted_files=13`, `new_receipts=13`, `status=READY`, `mode=OFFLINE`, kwarantanna pusta. Ponowne identyczne polecenie: `accepted_files=13`, **`new_receipts=0`**, kwarantanna pusta, `lifetime_attempts=0`. Potwierdzony trwały zapis lokalnego SQLite i idempotencja na rzeczywistej paczce. Bez nowych zapytań API, bez modyfikacji produkcji. Nie powtarzać klonowania, autoryzacji, katalogu, pilota, planu lub importu bez uzasadnienia. R11d offline **PASS**; live nadal oczekuje. Następny krok: lokalnie sprawdzić pola `score.went_to_extra_time`, `score.went_to_penalties`, `score.after_extra_time` i `score.penalty_shootout` w istniejących list/detail (tylko wartości flag, nie surowe dane); nie uznawać nieznanej dogrywki za potwierdzone 90 min. Udokumentować rzeczywiste nagłówki limitów konta, jeden osobno świadomie uruchomiony GET do katalogu bez zapisu klucza (nie jest to wejście do collect ani zgoda na pobieranie hurtowe). Saldo minutowe jest chwilowe, wymaga aktualnego dowodu przed collect. Dokończyć guard i testy przed pierwszym kolektorem online; shotmap pozostaje zablokowany.

### R11d — potwierdzenie limitów konta, 17.12.2026 05:13 CET

Właściciel na OPPO wykonał odrębny pojedynczy GET do `/v1/competitions?per_page=1`. Zrzut: HTTP 200; `X-RateLimit-Limit=60`, `Remaining=59`, `Reset=1797480842` (05:14:02 CET); `X-Daily-Quota-Limit=1000`, `Remaining=999`, `Reset=1797552000` (18.12.2026 01:00 CET, północ UTC). Potwierdzone rzeczywiste limity konta i nazwy nagłówków, klucz nieujawniony. Salda to stan na moment testu, nie aktualna autoryzacja collect; pojedynczy GET poza księgą kolektora, uwzględnić w ocenie zużycia. Zachować konserwatywne lokalne limity 30/min, 800/dobę i maks. 50 prób pierwszego odbioru. Przed live: świeże potwierdzenie sald, warunków użycia i wyłączności konta podczas kolekcji, weryfikacja rzeczywistego kształtu flag czasu regulaminowego w istniejących prywatnych plikach oraz poprawka guardów z testami. R11d: **quota probe PASS; collect nadal NO-GO**. Nie ponawiać autoryzacji/importu, nie zmieniać produkcji ani uruchamiać hurtowego pobierania.

### R11d — weryfikacja czasu regulaminowego i poprawka, 17.12.2026 05:15 CET

Właściciel odczytał offline pola z 6 istniejących prywatnych odpowiedzi (list i detail dla 23/24, 24/25, 25/26). Wszystkie 6: `went_to_extra_time=False`, `went_to_penalties=False`, `after_extra_time=None`, `penalty_shootout=None`. Nie wykonano API, nie wypisano surowych danych ani klucza. Potwierdzony kształt i zgodność par oraz dowód regulaminowego zakresu tych trzech meczów. Nie uogólniać na całą historię bez walidacji.

Asystent poprawił bezpośrednio w draft PR #228 parser `regulation_score`: obie flagi muszą być jawnie bool False, oba udokumentowane segmenty muszą istnieć i mieć wartość null; brak/nieprawidłowy typ blokuje, sprzeczny lub niepusty segment oraz nie-null alias blokują. Zaktualizowano syntetyczne fixtures, dodano 2 testy (warianty braków, typów i sprzeczności oraz odrzucenie list/detail bez checkpointu). Wynik: **30/30 PASS offline** w izolowanym katalogu, 0 GET; nie uruchomiono jednego istniejącego testu compare (wymaga dalszych modułów repo). Weryfikacja zmiany: head `fb95a2540eb96f995567e34b8049d7968c594452`, dokładnie dwa zmienione pliki, branch `codex/r11d-soccer-data`, PR nadal draft/open. Nie zmieniano produkcji. Następny krok: pobranie dokładnego head na OPPO i offline `plan --from-private` (reparsing w pamięci, 13 plików/pusta kwarantanna), bez ponownego zapisu importu. Następnie osobna akceptacja właściciela licencji/prywatnego wykorzystania i braku równoległego użycia klucza oraz świeży dowód quota przed jedną rejestrowaną próbą listy. Nie uruchamiać hurtowego collect bez tego odbioru.

### R11d — odbiór poprawki na OPPO i przegląd licencji, 17.12.2026 05:20 CET

Zrzut: HEAD `fb95a25`, `plan --from-private`: READY, OFFLINE, 13 accepted, 1 coverage + 12 pilot, 13 new_receipts **w pamięci**, pusta kwarantanna, 0 lifetime_attempts, 618 base_upper_bound, 2450 all_stages_upper_bound (hipotetyczne, shotmap nadal zablokowany). Ostrzeżenie detached HEAD dotyczy płytkiej historii, checkout ukończony. Trwałej bazy nie nadpisano; nowa walidacja zaliczona na rzeczywistych plikach. **OFFLINE PASS.**

Przegląd publicznych [warunków Soccer Data](https://soccer-data.co/terms) w dniu 17.12.2026: wolno przechowywać dane we własnym systemie i tworzyć analizy przy zachowaniu ważnej licencji, bez udostępniania klucza czy odsprzedaży/redystrybucji surowych danych. Dostawca sam opisuje [budowę historycznych zestawów treningowych](https://soccer-data.co/blog/historical-football-data-for-machine-learning) na podstawie list i stats. Po zakończeniu płatnego planu można nadal używać pobranych danych zgodnie z warunkami, dopóki konto pozostaje otwarte; zamknięcie konta kończy licencję. Ustalenie dotyczy badań prywatnych i aktywnego konta, nie zgody na publiczny feed/bazę ani indywidualnych odmiennych warunków. Oczekuje wyłącznie potwierdzenie właściciela, że podczas kolekcji konto nie będzie używane równolegle, dane zostają prywatne i akceptuje próbę 1+1 (świeży GET salda + jeden rejestrowany GET listy). Po uzyskaniu zgody nie powtarzać wcześniejszych etapów, nie pobierać więcej przed odbiorem, 50 to pułap pierwszej akceptacji nie automatyczna zgoda. Produkcja, klucz i dane poza GitHub bez zmian.

### R11d — zgoda właściciela na pierwszą próbę, 17.12.2026

Właściciel odpowiedział „Potwierdzam” na pytanie o prywatność danych i brak równoległego użycia konta Soccer Data podczas kolekcji, w kontekście pierwszej kontrolowanej próby. Zgoda na **1+1**: nowy GET katalogu tylko dla świeżych nagłówków i maksymalnie jeden księgowany GET pierwszej brakującej strony listy. Nie jest to zgoda na 50 ani 618 prób. Na dokładnym head `fb95a2540eb96f995567e34b8049d7968c594452` polecenie lokalne sprawdza istniejący archiwum (618, lifetime_attempts=0, pusta kwarantanna), blokuje writer, czyta lokalny klucz, waliduje nagłówki limitów 1000/60, tworzy prywatny plik `r11d-first-approval.json` wyłącznie jednokrotnie, `max_attempts=1`; stosuje istniejący collect i wyświetla tylko wynik, saldo/pokwitowanie i plan. Nie odświeża automatycznie limitu ani nie ponawia wywołania. Test polecenia z syntetycznym transportem i lokalną bazą: dokładnie 2 symulowane GET, 1 próba w księdze, ACCEPTED, plan 617, powtórzenie blokowane przed GET. Zero rzeczywistych wywołań przez asystenta. Oczekuje na uruchomienie na OPPO i odczyt pokwitowania; nie kontynuować na podstawie samego testu syntetycznego. Produkcja, klucz i prywatna baza poza GitHub bez zmian.

### R11d — pierwszy rzeczywisty zapis PASS, 17.12.2026 05:25 CET

Na OPPO head `fb95a25`: przed kolektorem saldo day 998/1000, minute 59/60, oba reset podane (day=1797552000, minute=1797481550); `COLLECT: APPROVAL_LIMIT_REACHED, attempts=1`; pokwitowanie HTTP 200 / ACCEPTED, salda day 997/1000 i minute 58/60. `plan` READY, pusta kwarantanna, lifetime_attempts=1, base_upper_bound=617 (wcześniej 618), all_stages_upper_bound=2449, 3 brakujące listy 23/24 +4 listy 24/25; pierwszy checkpoint strony 100 meczów. Zero nowych statystyk w tym jednym wywołaniu. Dzisiaj 3 jawnie obserwowane wywołania konta: wcześniejszy GET limitu oraz dwie próby 1+1. Nie powtarzać pierwszej listy, klonowania ani importu. **Pierwszy kolektor live PASS**.

Kolejny proponowany odbiór: ręczne uruchomienie drugiej, jednokrotnej akceptacji na 20 prób (`first_pilot_reviewed=true`) i maks. jeden świeży GET salda. Przy komplecie powodzeń: 7 pozostałych stron listy +13 stats, 21 skumulowanych ACCEPTED w księdze, base_upper_bound=597. Nie ustawiono niezweryfikowanego automatycznego resetu minuty; dowolne zatrzymanie/niezgodność oznacza odczyt raportu, nie ponawiać w ciemno. Polecenie przetestowane z syntetycznym transportem: 2+21 symulowanych GET, 21 zaakceptowanych prób, 597, pusta kwarantanna i blokada ponownego uruchomienia. Nadal zero live GET asystenta. Produkcyjny KB3 pozostaje bez zmian. Po odbiorze stats należy rozważyć usprawnienie bezpiecznej obsługi kolejnych paczek z kontrolą budżetów i wznowień.

### R11d — druga paczka PASS i przygotowanie automatu, 17.12.2026 05:27 CET

Zrzut OPPO: `COLLECT: APPROVAL_LIMIT_REACHED, attempts=20`; `RECEIPTS: [(200,'ACCEPTED',21)]`, `plan` READY, dożywotnie próby 21, kwarantanna pusta. Komplet stron list obu sezonów (612 meczów): remaining list 0/0. Stats: 292 brakujących 23/24 +305 brakujących 24/25 = **597** (13 nowo pobranych plus 2 wcześniejsze piloty). all_stages_upper_bound=2429 (wlicza blokowany shotmap). Druga paczka zużyła 21 GET wraz z odczytem limitu; 24 jawnie rozliczone wywołania tego dnia (w tym 3 poza księgą collect), brak aktualnego salda na tym zrzucie. Nie mylić listy z kompletnymi stats. Odbiór rzeczywistych list i pierwszych stats **PASS**.

W tym samym draft PR #228 dodano niezależny moduł `scripts/kb3_soccer_data_autorun.py`, 7 testów i instrukcję `docs/KB3_R11D_AUTORUN_USERLAND.md`. Head `b2af9b275499de201146e751e03a6dce44ee3c4b`; 3 nowe pliki, obecny collector i produkcja nietknięte. Jedna jawna kampania tylko dla zaakceptowanego archiwum: `--execute --approve-stats 597 --approve-calls 650` **wymaga świadomego uruchomienia przez właściciela**, zastępuje ręczne zgody kolejnych paczek jedną ograniczoną zgodą, nie zmienia poprzednich akceptacji. Przewidywane 627 GET (597 stats + 30 probe), twardy budżet 650 wliczając rezerwacje prób nagłówków, do 20 prób na paczkę, co najmniej 61 s odstępu między paczkami, bez inferencji resetu, cap 800/dobę z salda konta i 30/ruchomą minutę. Automatyczny zapis prywatnego stanu/akceptacji, czyste wznowienie tym samym poleceniem, bez automatycznych ponowień błędów/nierozstrzygniętych rezerwacji i bez kasowania danych. Aktywna faza wyłącznie stats; details, lineups, shotmap, compare/trening nie są uruchamiane. Weryfikacja: **7/7 testów kampanii PASS** (627 syntetycznych GET, clean resume, brak duplikatów, błędy/limity, offline), 30/30 wykonanych testów kolektora PASS, jeden istniejący compare nie uruchomiony z powodu pozostałych zależności repo. 0 rzeczywistych GET asystenta. Oczekuje na zgodę przez uruchomienie na OPPO. Po zakończeniu audit jakości i kompletności, nie zakładać że wszystkie wartości są obecne; katalog dla 23/24 deklaruje 305/306 team_stats, możliwe zatrzymanie na brakującym meczu.

### R11d — automat rozpoczęty, zatrzymanie na kontroli quota, 17.12.2026 05:50 CET

Zrzut OPPO: checkout `b2af9b2`, właściciel uruchomił jawnie zatwierdzoną kampanię 597/650. Kolejne 7 paczek po 20 zakończone `APPROVAL_LIMIT_REACHED`: **140 stats zapisanych**, 457 brakujących, 147 wywołań kampanii przed kolejną próbą (140 stats +7 probe), odstępy 56–59 s przed następną paczką. Następnie `QUOTA_PROBE_REVIEW_REQUIRED`, powrót do promptu. Ósmy probe prawdopodobnie zarezerwowany (sprawdzić tabelę), brak dowodu na błąd samego meczu lub wyczerpanie planu. 155 zapisanych odpowiedzi stats w dwóch bazowych sezonach łącznie z 15 wcześniejszymi, dokładny stan i salda wymagają odczytu lokalnej księgi. Zatrzymanie działa zgodnie z fail-closed. **Nie powtarzać uruchomienia, nie kasować rezerwacji i nie zwiększać limitu**; najpierw krótkie zapytanie offline o `auto_probes` + `auto_probe_results`, status/decision/obs i ostatnie pokwitowanie collect, plan/attempts/quarantine. Po ustaleniu HTTP/diagnostyki zaplanować kontrolowaną korektę lub pojedyncze rozliczenie nieudanej próby, z zachowaniem budżetu i danych. Bez nowych rzeczywistych GET asystenta. Produkcyjny KB3 pozostaje niezależny.

### R11d — rozpoznanie próby 8 i kontrolowane wznowienie, 17.12.2026 05:54 CET

Odczyt offline na OPPO: `auto_probe_results` nr 8: `observed=1797482927.939541`, HTTP 200, **UNKNOWN_MINUTE_RESET**, quota=NULL. Nr 7: HTTP 200, ACCEPTED, day remaining=849, minute remaining=59, minute reset=1797482902; nr 6: HTTP 200 ACCEPTED, day remaining=870, minute remaining=59, minute reset=1797482817. Przyczyna to nierozpoznany zakres resetu minutowego (parser wymaga observed < reset <= observed+60); dokładnej wartości z próby 8 brak, wcześniej nie zapisywano surowych nagłówków. Nie twierdzić, że limit wykorzystany lub że dostawca zawinił. Potwierdzone 148 prób kampanii (140 stats +8 probe, w tym 1 odrzucony), nadal 457 brakujących stats; nie kasować probe 8. Błąd wpisania `-cd` nie zmienił bazy ani nie wykonał API.

Korekta asystenta w draft PR #228, head `051820be442ce8d884a61992c66141926586e038`: jawny `--review-probe 8` dla konkretnego ukończonego HTTP 200 / UNKNOWN_MINUTE_RESET, po co najmniej 61 s. Dopisuje odrębny niezmienny przegląd; nie zmienia oryginalnego wyniku ani nie nadaje mu salda. Nie odblokowuje HTTP 401/403/429, błędu transportu/niezakończonej rezerwacji lub nieudanej próby stats. Dolicza nieznany koszt po ostatnim poprawnym saldzie do limitu dobowego. Wszystkie nowe probe mają kontrolowane, liczbowe diagnostyczne nagłówki albo bezpieczny kod braku/błędu; nie przechowuje innych nagłówków/sekretów. Kolejna próba wymaga świeżego poprawnego salda, bez rozluźniania walidacji. Łączny budżet wciąż 650, pozostało 502 prób; oczekiwane 457 stats +23 probe =480 dodatkowych, 628 łącznie jeśli bez dalszych błędów. Weryfikacja offline: **12/12 testów kampanii PASS** (w tym odtworzenie 140+niepoprawny probe 8, dokończenie 457 bez duplikatów, zachowanie starego wyniku, migracja istniejącej bazy, odmowa innych błędów i cap), 30/30 wykonanych testów kolektora PASS, jeden compare nadal nieuruchomiony. 0 rzeczywistych GET asystenta. Oczekuje na świadome lokalne użycie opcji review i nowe saldo; produkcja bez zmian.

### R11d — wznowienie quota PASS, zatrzymanie stats 404, 17.12.2026 06:03 CET

OPPO head `051820b`: `--review-probe 8` prawidłowo przeszedł do `campaign_calls=148, stats_downloaded=140, remaining_stats=457`, następny probe przeszedł, paczka zatrzymała się na `HTTP_404`, potem `ATTEMPT_REVIEW_REQUIRED`. Liczba zaakceptowanych pozycji w tej paczce przed 404 nieznana; nie liczyć automatycznie całej paczki ani nie uznawać 404 za brak statystyk. Dane pozostały w prywatnym archiwum.

W [dokumentacji stats](https://soccer-data.co/docs/reference/matches/stats) potwierdzono dwa różne 404: STATS_NOT_AVAILABLE (nie zebrano statystyk) i NOT_FOUND (nieznany mecz/brak odpowiedzi); [format błędu](https://soccer-data.co/docs/concepts/errors) ma osobne `error.code` i `status_code`. Katalog wskazuje 305/306 team_stats 23/24, 306/306 24/25. Poprzedni kolektor zapisał status i hash, nie ciało błędu, więc faktyczny kod 404 nie jest jeszcze znany.

Poprawka asystenta w draft PR #228, head `996b4a98a787d4344e06c82baf1a7dc43d209473`: `--review-latest-stats-404` jawnie rozlicza tylko ostatni, jedyny niedookreślony HTTP_404 dla następnego znanego historycznego stats; po 61 s i świeżej quota jedna rejestrowana próba z budżetem 1. Przy HTTP200 standardowa walidacja; przy wyraźnym HTTPS 404, JSON error.code=STATS_NOT_AVAILABLE, int status_code=404, poprawnej quota, zweryfikowanej tożsamości i zgodności z deficytem sezonu osobny niezmienny marker `unavailable_stats` z pokwitowaniem. Bez checkpointu stats, bez zer/null imputowanych jako statystyki. NOT_FOUND lub inna niezgodność, nieznana quota, ponad deklarowany deficyt, nieudana rezerwacja – STOP. Niepowodzenia nadal wliczone do 650, nie kasować ani nie ponawiać niezweryfikowanej próby. Oddzielny raport liczby prób, zaakceptowanych statystyk i potwierdzonych braków; po zamknięciu nadal audit jakości. Symulacja pełnego przebiegu z probe 8 i starym 404 po 140 stats: 596 nowych odpowiedzi +1 potwierdzony brak, 631 wywołań łącznie, pusta kwarantanna dla zweryfikowanego braku, żadnego powtórzenia zaakceptowanych danych; odmowa NOT_FOUND i nadmiarowego braku. 15/15 testów automatu PASS (po dopasowaniu połączonego scenariusza ponownie uruchomiony test PASS), 30/30 wykonanych testów collect PASS; compare nadal oczekuje. 0 rzeczywistych GET asystenta. Oczekuje na świadome uruchomienie poprawki przez właściciela, nie zmieniono produkcji ani budżetów.

### R11d — rozstrzygnięcie typu 404 i jawne odłożenie jednego meczu, 17.12.2026 06:12 CET

OPPO head `996b4a9`: przed pojedynczym recheckiem `campaign_calls=167`, stats_downloaded=157, remaining_stats=440, stats_unavailable=0. Oznacza 17 dodatkowych zaakceptowanych stats w paczce po wznowieniu quota, razem 172 zapisane odpowiedzi w obu sezonach (15 poprzednich +157). Recheck `batch_cap=1`, `batch_status=HTTP_404_NOT_FOUND`, następnie `ATTEMPT_REVIEW_REQUIRED`. Poprawne rozróżnienie rzeczywistego kodu: NOT_FOUND, nie STATS_NOT_AVAILABLE. Jeden świeży probe i jeden GET recheck liczone w kampanii (oczekiwane 169 prób łącznie, do potwierdzenia planem). Nie jest to dowód trwałego braku czy deficytu katalogowego, nie nadawać checkpointu ani wartości zastępczych.

Asystent przygotował korektę w draft PR #228, head `3e41562043a555f572d218a50a7e0dd9b791d1d0`, 4 pliki: `--defer-latest-stats-not-found` jako świadoma zgoda właściciela na odłożenie pojedynczego, ostatniego, jawnie ponowionego 404/NOT_FOUND dla znanego historycznego meczu. Wymaga dwóch konkretnych prób, wcześniejszego przeglądu pierwszego 404, tożsamości następnego endpointu stats, braku accepted/unavailable i odczekania 61 s. Osobna niezmienna tabela `deferred_stats`, nie `unavailable_stats`; oba 404 w budżecie, nie wysyła trzeciego GET. Kontynuuje 439 innych pozycji z tym samym limitem 650. `stats_deferred` i `remaining_including_deferred` jawnie odróżnione, przy odłożonej pozycji status `PHASE_COMPLETE_WITH_DEFERRED_STATS`, details/lineups blokowane do odrębnego rozstrzygnięcia. Po kolekcji sprawdzić w odłożonym przypadku identyfikator/endpoint details i dostawcę, osobno sprawdzić kompletność statystyk; bez formalnego PIT ani integracji produkcyjnej.

Weryfikacja: **17/17 testów automatu PASS** (odtworzenie probe 8, 157 stats, 404 i NOT_FOUND, jawne odłożenie, 439 pozostałych, 630 symulowanych GET, 596 nowych stats i 1 odłożony, brak trzeciego GET i checkpointu dla niego, odmowa odłożenia niezweryfikowanego NOT_FOUND), 30/30 wykonanych testów collect PASS; compare nadal oczekuje. 0 rzeczywistych GET asystenta. Oczekuje na świadome uruchomienie na OPPO. Produkcyjny KB3 pozostaje niezależny.

### R11d — odłożenie PASS, udokumentowane zaokrąglenie resetu, 17.12.2026 06:32 CET

OPPO head `3e41562`: po jawnym odłożeniu NOT_FOUND: 169 prób kampanii, stats_downloaded 157, stats_deferred 1, remaining aktywne 439 / z odłożonym 440. Następne 6 paczek po 20 PASS, **277 nowych stats**; 295 prób kampanii przed probe 17, 319 aktywnych /320 łącznie z odłożonym; **292 zaakceptowane odpowiedzi stats** w dwóch bazowych sezonach (15 wcześniejszych +277). Probe 17 zatrzymał się na UNKNOWN_MINUTE_RESET, HTTP 200, observed `2026-12-17T05:27:53.782788Z` =1797485273.782788; bezpieczne nagłówki: day limit 1000, remaining 680, reset 1797552000; minute limit 60, remaining 59, reset **1797485334** (05:28:54Z), czyli **60.217212 s** po obserwacji. Potwierdzone nie jest wyczerpanie salda. Różnica zgodna z możliwym zaokrągleniem całkowitych sekund, mechanizm dostawcy nie jest udowodniony. 296 prób kampanii wliczając rezerwację probe 17, pozostały pułap 354.

W draft PR #228 head `992ed05938fa234b9d66bcbdc9876316a2403120` poprawiono wyłącznie warunek resetu minutowego na `observed < reset <= math.ceil(observed + 60)`, maksymalnie ułamkowa sekunda precyzji; zachowana oryginalna wartość integer, blokada resetu przeterminowanego i dalszego, dzienne okno UTC i wszystkie limity bez zmian. Nie oznacza retrospektywnego zaakceptowania probe 17; jawne `--review-probe 17` i nowe faktyczne saldo, zachowując koszt. Weryfikacja: 31/31 wykonanych testów collect PASS (nowa próba rzeczywistych nagłówków i negatywne wartości), 17/17 automatu PASS (w tym odtworzenie odłożonego meczu, kolejnego błędnego probe 17, poprawnego zaokrąglonego probe, dokończenie wszystkich 319 aktywnych, 631 symulowanych GET). Jeden istniejący compare nie uruchomiony. Zero rzeczywistych GET asystenta. Oczekuje wznowienie na telefonie, budżety 650/800/30 i brak automatycznego retry bez rozliczenia nadal obowiązują. Produkcja niezależna.

## R11d — wynik kampanii statystyk 17.12.2026, 07:14 CET

Potwierdzenie z terminala właściciela (OPPO / UserLAnd), etap bazowy zakończony jako `PHASE_COMPLETE_WITH_DEFERRED_STATS`. Ekstraklasa 2023/24 i 2024/25: 612 zakończonych spotkań, 611 zapisanych odpowiedzi stats (305/306 i 306/306; 99,84% pokrycia odpowiedzi, nie dowód kompletności poszczególnych pól), 1 odłożony przypadek 404 w sezonie 2023/24, 0 formalnie niedostępnych, 0 kwarantanny. W kampanii pobrano 596 odpowiedzi stats, 631/650 prób kampanii; 19 niewykorzystanych w limicie kampanii, nie saldo konta API. `lifetime_attempts=619`, `base_upper_bound=0`, `base_upper_bound_including_deferred=1`. Stan lokalny, `RETROSPECTIVE_RESEARCH`, `formal_pit=false`. Pozostałe fazy (details, lineups, shotmap) niezatwierdzone; `all_stages_upper_bound=1832` jest wyłącznie oszacowaniem, nie zleceniem pobrania. PR #228 nadal eksperymentalny.

Następny krok: audyt offline archiwum na telefonie, kompletność obu stron dla 7 pól (faule, rożne, żółte/czerwone kartki, strzały, strzały celne, xG), odróżnienie null od zero, integralność SQLite. Nie publikować prywatnych danych ani klucza. Dopiero po audycie ocenić potrzebę dalszych pobrań, porównania z PitchAPI i eksperymentów chronologicznych bez przecieku; sam zbiór retrospektywny nie stanowi formalnego PIT. Bez zmian działającego KB3 i bez kolejnych płatnych zapytań na tym etapie.

### R11d — audyt kompletności offline PASS, 17.12.2026 07:20 CET

Właściciel uruchomił odczyt lokalnego SQLite bez API. `PRAGMA quick_check` zwrócił `ok`. W obu sezonach każde z siedmiu pól (fouls, corner_kicks, yellow_cards, red_cards, total_shots, shots_on_target, expected_goals) ma obie strony nie-null: 305/305 (2023/24) i 306/306 (2024/25), łącznie 611/611 pobranych meczów oraz 8554 wartości stron; 1 mecz 2023/24 pozostaje odłożony. 100% kompletności pobranej próbki, 99,84% pokrycia całego terminarza. Nie jest to dowód semantyki, zgodności dostawców, poprawności wszystkich liczb ani historycznej dostępności przed kickoff. Nie uzupełniać odłożonego przypadku sztucznie.

Następny krok: zlokalizować istniejącą lokalną bazę PitchAPI `observations.sqlite`, `issue_rechecks.sqlite` i istniejące manifesty/crosswalk; porównać zakresy sezonów oraz wspólne mecze. W kolektorze `compare` wymaga sprawdzonego manifestu i mapowania, w razie braku wspólnego meczu nie deklarować zgodności. Dotychczasowy pilot wspólnego sezonu 2025/26 ma tylko jeden mecz. Osobno audyt definicji (zwłaszcza żółtych kartek, xG), bez nowych GET, bez nadpisywania danych i bez wdrożenia do modeli produkcyjnych.

### R11d — lokalne archiwa PitchAPI, 17.12.2026 07:27 CET

Zrzut właściciela potwierdza dwie lokalne kopie `observations.sqlite.gz` i manifestów oraz `issue_rechecks.sqlite` w drzewach `KB3/code/kb-score-3-3df6d5655ee5dbc963c55d51821d88327c1b7bc4` i `KB3/code/kb-score-3-81c37587ea886cfadd6cfd81ef551e74948e36b9`. Manifesty obu rewizji GitHub identyczne: 14 710 934 B gzip, 201 637 888 B SQLite, raw SHA256 `845e732325f63a547eb2a4d7d40a4706c297fcaeb2cc65e7afe421ed9647aa97`, gzip SHA256 `caecedcad11f98e52b0e182ac4dfecb60d88a27fa043b1f089b8b13b0c1ec048`. Manifest main jest nowszy (202 928 128 B SQLite, raw SHA `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`); nie pobierać go bez potrzeby, najpierw użyć obecnej kopii. Same lokalne bajty wymagają weryfikacji. Zaplanowano jedną prywatną odtworzoną kopię o nazwie z hashem, bez nadpisywania źródeł i bez GET, audyt SQLite oraz liczebności POL sezonów 23/24–25/26. Nie oznacza zweryfikowanego crosswalk Soccer Data/PitchAPI: odnalezione stare mapowania to oddzielne mechanizmy, wymagają oceny przydatności.

### R11d — odtworzone archiwum PitchAPI PASS, 17.12.2026 07:33 CET

Odtworzono prywatną kopię `~/KB3/private/pitch-history/observations-845e7323.sqlite`; po błędzie sprzątania katalogu tymczasowego UserLAnd (OSError 39) niezależny odczyt potwierdził zgodną SHA256 `845e732325f63a547eb2a4d7d40a4706c297fcaeb2cc65e7afe421ed9647aa97`, `PRAGMA quick_check=ok`, `PITCH_ARCHIVE_OK`. Brak API, nie usuwać pozostałości hardlink przed wyjaśnieniem PRoot. Obserwacje POL: 306 w 2025/26, 67 w 2026/27, brak 2023/24 i 2024/25 w tym źródłowym snapshot. Nowe 611 meczów Soccer Data z dwóch starszych sezonów stanowi rozszerzenie tych obserwacji, a łącznie 917 odpowiedzi statystycznych z trzech zakończonych sezonów (611+306, niekoniecznie komplet wszystkich pól PitchAPI), bieżące 67 osobno. Jednego wspólnego pilota Soccer Data 2025/26 nie dodawać jako nowy mecz. Najpierw lokalne wyszukanie kandydatów według czasu ±15 min i wyniku 90 min oraz dalszy niezależny przegląd obu ID drużyn. Odnalezione `step11_reviewed_pitch_fixture_crosswalk_20261026.json` dotyczy trzech spotkań ENG i nie jest crosswalk dla POL/Soccer Data; nie używać. Brak dowodu formalnego PIT i brak zgody na dalsze pobrania.

### R11d — identyfikacja kandydata wspólnego meczu, 17.12.2026 07:36 CET

Lokalny odczyt właściciela: w pilocie 2025/26 jest jeden mecz, 9 spotkań PitchAPI w tej samej porze (kolejka równoczesna), dokładnie 1 kandydat zgodny z wynikiem 90 min wśród nich. Sam czas i wynik nie potwierdzają tożsamości drużyn. Sprawdzić istniejący prywatny `~/KB3/private/team-map.json` (schema `kb3-owner-team-map-v1`, source `LOCAL_VERIFIED_STEP17_RECEIPTS_CACHE`, POL i oba native team IDs, brak aliasów fuzzy); jeśli nazw brak lub różnią się, wstrzymać mapowanie i poszukać niezależnego receipt. Żadnych identyfikatorów/prywatnych statystyk w publicznym rejestrze.

**Wykryta niezgodność R11d compare:** obecny warunek `pid.isdecimal()` w `scripts/kb3_soccer_data_collector.py` odrzuci rzeczywiste opaque PitchAPI match IDs z prefiksem `m_` (drużyny `t_`), mimo że test compare syntetyczny używa tylko liczb. Przed użyciem formalnego compare wymagany mały fix i testy na rzeczywistym kształcie ID (syntetyczne wartości, bez publikowania prywatnych danych); zachować ścisły crosswalk, definicje pól, nie zmieniać collector/limitów/produkcji. Porównanie pojedynczego meczu jest wyłącznie diagnostyczne, nie potwierdza zgodności całego źródła. Nie wykonywać dalszego API.

### R11d — identyfikacja wspólnego pilota PASS, 17.12.2026 07:40 CET

Zrzut właściciela: po ponownym uruchomieniu polecenia bez przypadkowego prefiksu `-`, niezależny lokalny słownik `team-map.json` z istniejących receiptów potwierdził obie nazwy (home i away) jedynego kandydata z jednakowym kickoff UTC i wynikiem 90 min w POL 2025/26. Tożsamość jednej pary potwierdzona na poziomie lokalnej diagnostyki; nie certyfikować definicji metryk, praw ani historycznej dostępności na tej podstawie. Następny krok: porównać obie strony 7 pól z oryginalnymi obserwacjami, z pomocą istniejącego `raw_stat` i osobnym traktowaniem xG (różny model dostawcy) oraz kartek; wynik wyłącznie diagnostyczny, bez automatycznych nakładek lub zmiany źródła. Formalny compare nadal wymaga naprawy opaque ID i testów oraz dowodów definicji. Bez GET i bez zmian produkcyjnych.

### R11d — porównanie diagnostyczne wspólnego pilota, 17.12.2026 07:51 CET

Potwierdzenie z lokalnego terminala: 5/7 pól zgodnych po obu stronach (faule, rożne, żółte, czerwone, strzały celne); strzały ogółem różnią się po jednej stronie, xG różni się po obu stronach. Dla statystyk licznikowych 11/12 wartości stron identycznych w tym jednym meczu; xG świadomie oddzielny model dostawcy. Nie publikować wartości ani ID dostawców. Jeden mecz nie daje podstaw do ogólnej zgodności definicji (szczególnie kartki, strzały), uśredniania, zastępowania lub wspólnej kalibracji. Wniosek: źródła oddzielne, zachować provenance i odrębne cechy; nie pobierać dodatkowych faz bez osobnego uzasadnienia.

Naprawiono wyłącznie warunek native opaque PitchAPI match ID w formalnym `compare` (dopuszcza `m_[A-Za-z0-9]{1,48}` i dotychczasowe ASCII decimal do 48 znaków; bez rozluźnienia crosswalk, duplikacji, semantyki, gate). Dodano testy pozytywne z syntetycznym opaque match/team ID i negatywne malformed/duplikaty oraz zachowano test legacy i nieznaną semantykę. [Draft PR #228](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/228) aktualny head `7e291e984952e4196a999fa253c24d680c2636cd`, 49/49 testów collector + autorun PASS lokalnie z prawdziwymi istniejącymi modułami gate, bez API, z potwierdzonymi blob SHA obu zmienionych plików. Nie merge'owano, nie uruchamiano poprawki na telefonie ani właściwego formalnego compare na realnych danych. Formalna zgodność definicji nadal otwarta.

### R11e — następne zadanie badawcze (Codex, offline)

1. Odczytać R01/R02/R05/R07/R09/R13 i istniejące A8/A9, V3-R, rolling 5/10/15, audyty i PR #228. Nie duplikować modeli. Oddzielny adapter read-only dla prywatnego SQLite Soccer Data, bez modyfikacji raw, obecnej bazy PitchAPI i bez przesyłania danych poza urządzenie; agregaty diagnostyczne, brak kluczy i raw w PR. Brakujące całe spotkanie zachować w chronologicznym indeksie, null != 0, nie zastępować wcześniejszym spotkaniem. Walidacja integralności receipt/fixture/score oraz rozkłady, wartości skrajne, shots_on_target <= total_shots (raport, nie korekta automatyczna).
2. Pierwszy eksperyment tylko źródło Soccer Data, POL 23/24 + 24/25 (611/612 mecze), odrębny od PitchAPI, bez sprzęgania xG/statystyk między źródłami ani identyfikatorów drużyn bez zweryfikowanego crosswalk. Przygotować chronologiczne last5/10/15, all i home/away, siłę rywala tylko z poprzednich zakończonych spotkań. Jawnie stosować hipotetyczny cutoff i opóźnienie dostępności poprzednika; zabronione bieżące statystyki, wynik, played składy lub xG celu jako cechy. RETROSPECTIVE_RESEARCH, formal_pit=false; nie dotykać chronionego TEST i nie twierdzić, że historyczne dane były dostępne w tym czasie.
3. Dwa źródłowo jednolite baseline'y Poisson/NB na faule, kartki, rożne, strzały i celne; porównanie z istniejącym mechanizmem A8/A9 na identycznych rekordach i predeklarowanych liniach (bez cen, bez ROI). Challenger oszczędny: regularizowane efekty drużyna/rywal, home/away, decay; tylko jeśli liczebność na to pozwala. Sezon 23/24 fit i wewnętrzna chronologiczna walidacja/kalibracja, 24/25 holdout jednokrotnego odczytu po zamrożeniu protokołu; żadnych zmian po wyniku bez nowego holdout. Raport match coverage, count log likelihood/MAE, Brier/LogLoss, calibration, CIs/niepewność per mecz, bez deklarowania wygranej na jednym polu. Gdy za mało danych, odnotować i nie promować.
4. Najpierw kod i syntetyczne testy offline w draft PR; właściciel uruchamia jedno polecenie lokalnie na OPPO po odbiorze. Brak API, brak kolejek GitHub Actions pobierających dane, brak zmian produkcyjnych modeli i TOP. Formalne dopuszczenie źródła, dalszy pobór details/lineups/shotmap i integracja TOP po osobnej decyzji oraz prospektywnych dowodach.

### R11e — odbiór kodu Codex, 17.12.2026

[Draft PR #229](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/229), base `codex/r11d-soccer-data` (7e291e9), head `a430a6193dda2fdb799f21396ba00e5b73e21d68`, 4 nowe pliki / 821 linii, bez zmian modeli produkcyjnych. Dokument `docs/KB3_R11E_SOCCER_DATA_EXPERIMENT_USERLAND.md`. Niezależnie od deklaracji Codex (6 + 105 testów PASS) pobrano dokładne źródła i zależności z tego head, wykonano 6/6 nowych testów offline PASS (syntetyczne archiwum 612 meczów; integralność receipt, brak/null, wyłączanie niespójnych strzałów, granice i brak przecieku, blokada ponownego raportu, temperatura). Nie uruchomiono ponownie 105 istniejących testów w tym odbiorze. Brak realnego API i dostępu do prywatnego SQLite użytkownika. R11e gotowy do **jednorazowego lokalnego eksperymentu badawczego**, nie wdrożenia.

Protokół: tylko Soccer Data, POL 23/24 (development: fit/calibration/validation) oraz 24/25 (parametry zamrożone przed odczytem stats holdout, krocząca historia aktualizowana z dojrzałych poprzedników); hipotetyczne cutoff/maturity, `RETROSPECTIVE_RESEARCH`, formal_pit=false. A8/A9 Poisson/NB i regularizowany challenger z Elo/siłą drużyn, home/away, last5/10/15, decay; xG jedynie w audycie, nie mieszane z PitchAPI. Pięć rynków licznikowych, progi z góry; raport coverage, Brier (sum po klasach), Log Loss, MAE, count NLL, calibration i orientacyjne bloki tygodniowe. Temperatura może pozostać niedopasowana przy niewystarczającej próbce. Nie wykonywać ponownego holdoutu po selekcji i nie usuwać raportu; nie utożsamiać retrospektywnego wyniku z prospektywną skutecznością.

UserLAnd: w istniejącym `~/kb3-r11d` pobrać przypięty head #229, checkout detached, rozszerzyć sparse checkout do `scripts src` (zależności modeli), uruchomić `"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11e_experiment`. Raport prywatny `~/KB3/private/soccer-data/r11e-report-v1.json`, sukces `R11E_COMPLETE_OFFLINE`. Nie uruchamiać collector/autorun, nie zatrzymywać produkcji; brak merge do main. Oczekuje wynik rzeczywistego lokalnego eksperymentu.

### R11e — wykonanie badania na OPPO PASS, 17.12.2026 09:29 CET

Zrzut właściciela potwierdza checkout `a430a61`, uruchomienie eksperymentu oraz `R11E_COMPLETE_OFFLINE` z prywatną ścieżką `~/KB3/private/soccer-data/r11e-report-v1.json` i powrót do promptu. Nie usuwać raportu, nie ponawiać holdoutu i nie stroić na jego wynikach. Kolejny krok: wyłącznie czytać agregaty raportu (n FIT/kalibracja/walidacja/holdout per rynek, Brier/Log Loss czterech wariantów, status temperatury i sparowane CI), ocenić wyniki i ograniczenia. Sam komunikat potwierdza ukończenie obliczeń, nie wykazuje przewagi żadnego modelu. Produkcja, API i rejestr prognoz niezmienione.

### R11e — pierwszy odczyt holdoutu, 17.12.2026 09:39 CET

Zrzut właściciela z odczytu istniejącego raportu. Wszystkie 5 pól: FIT/CAL/VAL = 144/106/55 meczów, HOLDOUT = 306, CAL=FITTED (to stan dopasowania temperatury, nie dowód jej przewagi). Cztery warianty, wartości `Brier (sum po klasach) / Log Loss / MAE` zaokrąglone jak w terminalu:

| Pole | Poisson | NB | Poisson + cechy | NB + cechy | CI95 LL NB minus Poisson (tygodniowe bloki) |
|---|---|---|---|---|---|
| Faule | .5738/.7711/4.748 | .5423/.7366/4.748 | .5690/.7990/5.011 | .5658/.7926/5.011 | [-.043454,-.0254] |
| Rożne | .4975/.6907/2.720 | .4989/.6921/2.720 | .5322/.7352/2.852 | .5322/.7352/2.852 | [-.000834,.003389] |
| Żółte kartki | .4951/.6883/1.829 | .4902/.6833/1.829 | .5196/.7149/1.893 | .5156/.7103/1.893 | [-.00761,-.002398] |
| Strzały | .4233/.6156/4.638 | .4291/.6216/4.638 | .4884/.6839/5.130 | .4884/.6839/5.130 | [.003128,.008729] |
| Strzały celne | .5088/.7020/2.507 | .5088/.7020/2.507 | .5285/.7261/2.604 | .5285/.7261/2.604 | [0,0] |

Diagnoza (nie decyzja o promocji): NB wypada lepiej w faulach i żółtych kartkach, Poisson w strzałach; rożne różnica niejednoznaczna wg CI, celne remis. Żaden skorygowany wariant nie pokonał najlepszego prostego wariantu jednocześnie w Brier i LL; nie przyjmować skomplikowania jako poprawy. W szczególności najlepszy LL fauli (.7366) i celnych (.7020) przekracza referencję stałego 50/50 ln(2)=.693147 (analogicznie Brier .5423/.5088 > .5 przy konwencji sum3). Referencja ta nie jest dopasowanym na FIT modelem częstości ani dowodem rentowności; raport bez kursów. Pojedynczy holdout, tylko Ekstraklasa i predeklarowane linie, CI eksploracyjne (wielokrotne porównania); żadnej zmiany champion, żadnego wyboru/ponownego strojenia na oglądanym holdoucie. Skorygowane parametry i temperatura wymagają niezależnej przyszłej weryfikacji. Następny krok: odczytać istniejące `temperature_candidate` i liczby OVER/UNDER; porównać metryki po kalibracji, nie przeliczać, nie usuwać raportu, nie pobierać API.

### R11e — odczyt kalibracji, 17.12.2026 09:42 CET

Właściciel odczytał istniejący raport, bez powtórzenia testu. Temperatura dopasowana wyłącznie na CAL 2023/24 poprawiła Brier i Log Loss we wszystkich 20 kombinacjach rynek × wariant na 306 meczach holdoutu 2024/25. Agregaty po kalibracji, Brier (sum po klasach) / Log Loss:

| Pole | OVER / UNDER | Poisson | NB | Poisson + cechy | NB + cechy |
|---|---:|---|---|---|---|
| Faule | 145/161 | .5206/.7140 | .5122/.7054 | .5034/.6975 | .5024/.6962 |
| Rożne | 168/138 | .4967/.6899 | .4985/.6916 | .5032/.6968 | .5032/.6968 |
| Żółte kartki | 118/188 | .4932/.6864 | .4867/.6798 | .5092/.7029 | .5111/.7051 |
| Strzały | 227/79 | .4142/.6060 | .4202/.6123 | .4775/.6698 | .4775/.6698 |
| Strzały celne | 153/153 | .5018/.6950 | .5018/.6950 | .5003/.6935 | .5003/.6935 |

Kandydaci diagnostyczni (nie promować): po kalibracji rożne/strzały Poisson, kartki NB, faule adjusted NB, celne obie adjusted identyczne; dwie ostatnie grupy nadal słabsze od stałej prognozy 50/50 (Brier=.5, LL=.693147). Kalibracja poprawia prawdopodobieństwa, lecz nie dowodzi wartości predykcyjnej cech, trafności, ROI ani skuteczności poza tą ligą/okresem. CI R11e dotyczą nieskalibrowanych prognoz; nie przenosić ich na wyniki temperatury. Dla strzałów asymetria 227/79 (74,2% OVER) podkreśla potrzebę benchmarku empirycznego uczonego tylko na danych wcześniejszych, nie na częstości holdoutu. Wynik wszystkich 20 wariantów ujawniony, dlatego 2024/25 nie jest już niezależnym holdoutem do późniejszego doboru. Nie stroić i nie powtarzać R11e; zachować raport.

### R11f — projekt kolejnego niezależnego benchmarku, do przygotowania przed dostępem do nowych danych

Proponowany odrębny holdout tego samego dostawcy (Soccer Data POL 2025/26), poza wcześniej obejrzanym wspólnym pilotem z 23.05.2026 (wykluczyć go z oceny; nie dodawać jako nowy niezależny dowód). Najpierw przygotować i zamrozić protokół/kod/wersje kandydatów przed pobieraniem statystyk; wykorzystać development 23/24–24/25 z rozdziałem fit/kalibracja, nie ponawiać oceny 24/25 jako holdout. Porównać co najmniej stałe 50/50, empiryczną częstość OVER/UNDER wyuczoną wyłącznie przed cutoffem, dotychczasowe proste Poisson/NB i z góry wybrane kalibrowane challengery; dopuszczalne zaplanowane testy rolling/regularizacji bez strojenia po wyniku. Raport sparowanych metryk i CI po kalibracji, calibration/reliability, pokrycie; jawna mała próbka/wiele testów, brak kursów/ROI, formal_pit=false. Wykorzystać istniejące narzędzia R11d/e, bez duplikatów, umieścić w osobnym draft PR. 

Nie pobierać samodzielnie dalszej historii: 2025/26 ma tylko 1 pilot Soccer Data; PitchAPI ma 306 obserwacji, ale definicje różnią się i nie można użyć ich jako same-source holdout. Oszacować po odczycie cache i coverage koszt listy+brakujących stats (około 305 stats oraz 4 strony listy przy 306 meczach, plus kontrola quota/ew. rezerwa). Osobna zgoda właściciela, zachować rzeczywisty limit konta 1000/d i wewnętrzny 800/d, 30/min oraz stary budżet kampanii 650 (nie rozszerzać samowolnie); po dzisiejszym poborze najbezpieczniej planować kolejny dzień po potwierdzonym reset UTC i aktualnym saldzie. Bez details/lineups/shotmap i bez zmian produkcyjnych.

### R11f — korekta kontekstu zadania dla Codex

Codex sporządził wstępny protokół z planu głównego i rejestru 24.11, ale nie odczytał tego nowszego rejestru ani draftów #228/#229; nie opublikował kodu R11f, deklaruje 0 API. Właściwe źródła: niniejszy dokument z main (co najmniej commit `e1c11b335ff62cdf82e4c3f14c7b74b69827d107`), R11d draft #228 head `7e291e984952e4196a999fa253c24d680c2636cd`, R11e draft #229 head `a430a6193dda2fdb799f21396ba00e5b73e21d68` (bazować w osobnej gałęzi na tym head). R11e kod `scripts/kb3_r11e_experiment.py`, `scripts/kb3_r11e_soccer_data.py`, dokument `docs/KB3_R11E_SOCCER_DATA_EXPERIMENT_USERLAND.md`. Raport prywatny `~/KB3/private/soccer-data/r11e-report-v1.json` i baza `~/KB3/private/soccer-data/history.sqlite` dostępne wyłącznie na telefonie, nie pobierać ani nie publikować raw/kluczy. Agregaty R11e są w tym rejestrze, do przygotowania kodu wystarczą one i syntetyczne testy.

Słuszna uwaga Codex: POL 2025/26 był używany w innych pracach KB3; 2025/26 nie można nazywać globalnie nietkniętym holdoutem całego KB3, nawet przy zmianie źródła. R11f ocenia tylko z góry zamrożone warianty Soccer Data, z dopasowaniem i kalibracją tylko na dopuszczonych wcześniejszych sezonach. Wykluczyć wspólny obejrzany pilot z oceny i jawnie śledzić wcześniejsze użycie, nie włączać porównania istniejących modeli uprzednio strojonych na 2025/26 jako niezależnego. Ewentualna wcześniejsza znajomość sezonu przez twórców jest ograniczeniem nawet przy osobnej kohorcie. To nadal rekonstrukcja retrospektywna, nie formalne PIT. Oddzielić od przyszłego zamrożonego prospektywnego benchmarku. Brak dowodu first-published nie uniemożliwia badania retrospektywnego przy rygorystycznym cutoff/maturity, ale blokuje deklarację formalnego PIT i produkcyjne dopuszczenie. Nie próbować uzyskać niezależności przez zamaskowanie danych lub tworzenie sztucznego historycznego first-published. Protokół R11f i kontrolowany collector plan najpierw offline, bez dostępu do nowych stats do zamrożenia i oddzielnej zgody.

### R11f — odbiór draftu #230, 17.12.2026 (wieczór)

[PR #230](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/230), draft, head `27a0c9e6b3e810619a570b9dd8818eb0a354efeb`, base R11e #229 `a430a6193dda2fdb799f21396ba00e5b73e21d68`; 5 plików (R11f experiment/plan, adapter R11e, testy, instrukcja). Codex deklaruje 117 testów PASS; niezależnie odtworzono 11/11 nowych i poprzednich testów R11e/f na syntetycznych archiwach (5 R11f + 6 R11e), wszystkie PASS. Nie powtarzano 106 pozostałych testów. Zero GET, brak dostępu do realnego SQLite i brak zmian produkcyjnych.

Odchylenie jawne w stosunku do R11e: pełny 23/24 jako FIT, 24/25 jako CAL, zamrożenie nowych parametrów i protokołu przed odczytem stats 25/26. Warianty nominowane wg już obejrzanego 24/25, osobne 50/50 i empiryczna częstość FIT z Laplace, log loss główna metryka, sparowane tygodniowe CI także dla skalibrowanych prognoz, ECE i reliability, wykluczenie obejrzanego pilota z oceny i statystyk historycznych (wynik i pozycja w terminarzu zachowane). `RETROSPECTIVE_RESEARCH`, formal_pit=false, whole_kb3_independent_holdout=false. Bez ROI i produkcji.

Dopuszczony **wyłącznie offline odbiór lokalny**: w istniejącym `~/kb3-r11d` pobrać przypięty head #230, `git sparse-checkout set scripts src`, `python -m scripts.kb3_r11f_experiment freeze` (prywatny `r11f-freeze-v1.json`, `R11F_FROZEN_OFFLINE`), następnie `plan` (agregaty cache/limitów, provider_remaining=null, authorized_attempts=0). Nie powtarzać i nie kasować freeze. Po planie ocenić 4 strony + ~305 stats + ~16 probe = szacunkowo 325 przed ponowieniami; liczby potwierdzić lokalnie. R11f nie rozszerzył kolektora live na 25/26: będzie potrzebny odrębny kontrolowany kod i osobna zgoda przed GET; stary limit kampanii nie przechodzi automatycznie. Nie uruchamiać benchmark przy brakach, nie merge'ować. Dokument `docs/KB3_R11F_SOCCER_DATA_BENCHMARK_USERLAND.md`.

### R11f — zamrożenie i plan lokalny PASS, 17.12.2026 19:54 CET

Zrzut właściciela: checkout #230 head `27a0c9e`, `R11F_FROZEN_OFFLINE` zapisany `~/KB3/private/soccer-data/r11f-freeze-v1.json`; `plan`: LIST_PAGES_REQUIRED, 306 zakończonych, deklarowane stats 306, obejrzany pilot wykluczony 1, kwalifikowane 305, 0 zweryfikowanych pełnych stron, 4 strony do pobrania, upper bound 305 stats, 0 GET, 16 planowanych probe, razem 325 przed ponowieniami. Budżet wykonawczy R11f=0; poprzednia zgoda R11d nie przechodzi. Stan lokalnych rezerwacji UTC 17.12: 652/800, 148 wolnych, minuta 0/30, 30 wolnych, provider_remaining=null. Nie pobierać teraz, nie usuwać freeze/raportu R11e. Najbezpieczniej dopiero po resecie UTC (18.12 o 01:00 CET) i świeżej weryfikacji salda dostawcy oraz odrębnej zgodzie.

Następny etap: zadanie Codex R11f acquisition, osobny draft na bazie head #230. Rozszerzenie istniejącego kolektora/autorun **wyłącznie** dla POL 25/26 w osobnej jawnie zatwierdzanej kampanii, tylko 4 strony list (per_page<=100) i brakujące stats (max 305, bez pilota), replan po listach. Reużyć parser/receipt/append-only/cache/locks i limitery R11d, zachować historyczny ledger i rzeczywiste próby ze wszystkich kampanii na wspólnym koncie, nie resetować salda sztucznie. Wymagać istniejącego poprawnego freeze oraz zweryfikowanego pilota, jawnej osobnej zgody na scope/budżet, aktualnego kwotowego probe po resecie; zero domyślnych GET. Maks. 20 danych/paczka, osobny probe, >=61 s odstępu, limit lokalny 800/dobę UTC i 30/rolling-min, limit konta 1000/dobę i 60/min z nagłówków, rezerwa i fail closed; uwzględnić wszystkie próby/probe/błędy, nie podwójnie zaliczać. Proponowany pułap do odrębnego zatwierdzenia po replanie: maks. 350 prób łącznie (325 szacunek + 25 margines), żadnego automatycznego rozszerzenia 650. Najpierw jedna strona i odbiór, potem kontrolowane wznowienie. 401/403/429 lub niejednoznaczne 404/kwota/konflikt = stop/review, brak wymyślania danych lub automatycznego deferral. Bez details/lineups/shotmap i odczytu holdoutu przed zakończeniem zbioru; nie zmieniać freeze ani kodu fit/protokołu R11f. Testy syntetyczne: izolacja sezonu, segregacja zgody, freeze/pilot required, replan, limity sumaryczne i przerwanie/wznowienie, brak podwójnych requestów, nieprawidłowe nagłówki, nieprzekraczalność budżetu; dostarczyć draft, testy i krótkie polecenie lokalnego planu bez GET. Nie wykonywać API na etapie implementacji ani merge/produkcyjnych zmian.

## R11f – odbiór kolektora kontrolowanego, 17.12.2026 (tylko plan offline)

- [PR #231](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/231) draft, head `867856ecccefaaa31b2aa4155d6f2c4172222534` (gałąź `codex/r11f-soccer-data-acquisition`), bazuje na zamrożonym R11f z PR #230. Nowy CLI `scripts.kb3_r11f_acquire`, wspólna księga prób/probe R11d i R11f, rozdzielone zgody, kontrola freeze/pilota, walidacja paginacji, para immutable approval/receipt, fail-closed dla niejasnych 404/429/nagłówków i przerwanych prób.
- Niezależnie uruchomiono w lokalnym odtworzonym drzewie źródeł 12 testów nowego kolektora, 49 testów kolektora/autorun oraz 11 testów eksperymentów R11e/R11f: 72/72 PASS. Pierwsze uruchomienie starszych testów w drzewie bez .git dało 1 błąd oczekiwanego komunikatu ochrony ścieżki; po odtworzeniu .git wszystkie 49 PASS. Symulacja pełnej kampanii 327 rezerwacji; to nie jest potwierdzenie działania na rzeczywistym koncie.
- Stan telefonu z wcześniejszego zrzutu: freeze utworzony, 306 zakończonych, 1 pilot wyłączony, 305 kwalifikujących się do próby wstępnej; 4 strony listy + 305 statystyk + 18 prób kwoty = 327 przewidywanych wywołań przed błędami (poprzedni szacunek 325 nie uwzględniał dodatkowych granic partii). Lokalnie 652/800 rezerwacji w dobie UTC, 148 pozostałych; saldo dostawcy nieznane. R11d ma 611/612 kompletów statystyk, 1 odłożony. Zachować źródła i rozdzielenie sezonów.
- Bodźcem do dalszych działań jest wyłącznie odczyt `python -m scripts.kb3_r11f_acquire plan` na telefonie po sprawdzeniu właściwego commita, bez klucza i bez GET. Nie wykonywać dzisiaj pobrania. Po resecie doby UTC (18.12 o 01:00 CET, o ile stan wspólnego konta i księgi się nie zmienił) i nowej jednoznacznej zgodzie właściciela: osobno pierwsza strona z limitem 2 rezerwacji (probe + GET), potem kontrola wyniku i osobna zgoda na kampanię z łącznym sufitem 350, max 305 statystyk. Sufit 350 nie jest zgodą na wykonanie; zgoda R11d nie przechodzi na R11f. Zachować 800/dobę i 30/60 s, do 20 danych/partię, min. 61 s między partiami i rezerwę względem limitu dostawcy 1000/dobę. Brak automatycznego ponowienia nierozstrzygniętej próby; rewizja po pierwszej stronie i po skompletowaniu list.
- Zero zapytań API w tym odbiorze. Brak merge, zmian produkcyjnych, kalibracji ponownie na holdout i publikacji prywatnych danych. R11f nie jest jeszcze benchmarkiem zakończonym; retrospektywna próba Soccer Data nie dowodzi niezależności od dotychczasowego KB3 ani formalnego PIT. Wdrożenie dopiero po ocenie frozen benchmarku i odpowiednich testach niezależności.

## Decyzja właściciela 17.12.2026 — najpierw zakończyć Ekstraklasę, potem kolejne ligi

**Zasada obowiązująca dla dalszych prac:** „Skończmy jedno i zabierzemy się za drugie”. Ekstraklasa jest ligą pilotażową, nie jedyną ligą docelową. Nie otwierać kampanii danych, modelowania ani integracji nowych lig równolegle z niezakończonym R11f. Kolejność poniżej zastępuje wcześniejszą propozycję równoległego rozszerzania; nie wstrzymuje istniejącej produkcyjnej obsługi innych lig.

### Najbliższe zadanie — domknięcie R11f (POL 2025/26)
- 17.12.2026 20:22 CET: właściciel potwierdził uruchomienie lokalnego planu nowego kolektora na OPPO/UserLAnd, head `867856e`, status `LIST_PAGES_REQUIRED`, mode `OFFLINE_PLAN`; 306 zakończonych, deklarowane stats 306, 1 pilot wykluczony, 305 kwalifikujących się wstępnie, 0 zweryfikowanych pełnych stron, 4 strony i maks. 305 stats pozostałe, 18 prób kwoty, 327 przewidywanych wywołań przed błędami. 652/800 lokalnych rezerwacji UTC, 148 wolnych; konto dostawcy nieodczytane (null); 0 rezerwacji i 0 autoryzowanych prób R11f; sufit techniczny 350. Freeze zachowany. Odbiór planu PASS, ale nie rozpoczęto pobierania.
- Po odnowieniu limitu UTC (18.12 o 01:00 CET, po ponownej weryfikacji stanu) i osobnej zgodzie właściciela: pierwsza strona z limitem 2, kontrola odpowiedzi/paginacji/kwoty; następnie osobna zgoda na resztę (sufit wspólny dla kampanii 350, max 305 stats), replan po listach. Zachować limity wspólnego konta, cache, fail-closed, 61 s między partiami i brak powtórzeń niejednoznacznych prób. Nie pobierać innych lig, details/lineups/shotmap w tym etapie.
- Po kompletności wymaganej przez protokół: uruchomić benchmark offline zamrożonych wariantów Poisson/NB i ich kalibracji, względem baseline częstości; wspólna próba, Brier, Log Loss, ECE, sparowane przedziały ufności. Nie dobierać ponownie wariantów na obejrzanym holdoucie, nie deklarować formalnego PIT. Zapisać wyniki, ograniczenia i decyzje (odrzucony / wymaga dalszej próby / kandydat do niezależnego przyszłego testu). Zamknąć etap na podstawie raportu i odbioru; nie utożsamiać zakończenia benchmarku z automatycznym wdrożeniem produkcyjnym.

### Backlog po odbiorze R11f — rozszerzenie wieloligowe (NIE ROZPOCZĘTE)
1. Inwentaryzacja danych już zapisanych w KB3 (PitchAPI i Soccer Data Pro), sprawdzenie wcześniejszych badań, braków per liga/sezon/cecha, mapowań identyfikatorów, definicji, dostępności przed kickoffem, licencji i kosztów. Pierwszeństwo dla wykorzystania posiadanych danych i API; nie kupować kolejnego API bez wykazanej potrzeby i osobnej decyzji. Nie zakładać, że pokrycie deklarowane jest równe rzeczywistemu.
2. Proponowana pierwsza grupa po POL: Premier League, Bundesliga, La Liga, Serie A, Ligue 1. Kolejność wewnątrz grupy do ustalenia wg pokrycia, istniejących danych, wyników pilota i kosztów; nie jest to zlecenie jednoczesnego pobrania. Rozpoczynać pojedyncze etapy dopiero po zamknięciu poprzedniego. Wstępny cel: do trzech pełnych sezonów na ligę, z chronologicznym podziałem FIT/kalibracja/walidacja i niezależnym przyszłym testem tam, gdzie poprzednie użycie ogranicza niezależność.
3. Orientacyjna skala dla sześciu lig łącznie z POL: 6174 meczów (PL/La Liga/Serie A po 1140, Bundesliga/Ligue 1/POL po 918) przy założeniu obecnych formatów przez trzy pełne sezony. To ilustracja, nie zweryfikowany katalog ani liczba potrzebnych wywołań API; faktyczne liczby przeliczyć z sezonów i cache przed każdą kampanią.
4. Porównać na identycznych próbach model globalny (wspólne dane), ligowy (oddzielny), hierarchiczny (wspólna baza i efekty ligowe), zwłaszcza dla fauli, kartek, rożnych i strzałów. Zbadać przenoszenie między ligami, kalibrację per rynek i liga, wpływ wielkości próby; kandydaci CatBoost (reuse istniejących prac), LightGBM, ensemble, regresja hierarchiczna — wyłącznie po inwentaryzacji R06 i wcześniejszych eksperymentów, bez duplikacji. Proste baseline'y obowiązkowe. Bez automatycznej zmiany champion; wymagana niezależna weryfikacja i ocena wdrożeniowa.
5. Następna proponowana grupa: Eredivisie, Liga Portugal, Championship, później pozostałe ligi rzeczywiście obsługiwane przez KB3. Każda nowa kampania osobny plan, jawna zgoda i kontrola wspólnych limitów; nie publikować raw ani kluczy. Lokalny Android/UserLAnd pozostaje docelowym środowiskiem obliczeń; sprawdzić czas, pamięć i miejsce przed rozszerzeniem.
6. Zachować docelowy cel dziennego TOP, audyt, niezawodność i kalibrację; większa baza nie jest gwarancją wzrostu skuteczności ani rentowności. Nie zmieniać działającego modelu na podstawie samej liczebności danych.

**Stan:** plan wieloligowy zapisany wyłącznie jako backlog. R11f pozostaje jedynym aktywnym etapem tej rozbudowy; bieżąca produkcja bez zmian. W tym wpisie wykonano 0 zapytań do Soccer Data Pro.

## R11f — odbiór pierwszej strony, 18.12.2026 07:06 CET

- Właściciel potwierdził zgodę na 2 zapytania. Po resecie UTC plan lokalny: 0/800 rezerwacji, 800 wolnych. Na OPPO/UserLAnd wykonano `scripts.kb3_r11f_acquire first-page --approve-calls 2 --confirm-account-reviewed` na head `867856e`.
- Probe #34: limit dostawcy 1000/dobę, 999 pozostałych po probe, 60/min i 59 pozostałych po probe. Następnie zaakceptowana pełna strona 1/4: 99 znanych kwalifikujących się meczów + wykluczony pilot, 3 strony pozostałe, 305 stats do uzupełnienia. R11f deferred/unavailable oba 0. Ogólny status partii `PHASE_COMPLETE_WITH_DEFERRED_STATS` odnosi się do wspólnego archiwum z wcześniejszym odłożonym przypadkiem R11d; nie jest nowym brakiem R11f.
- Zatrzymanie zgodnie z kontraktem: `R11F_FIRST_PAGE_REVIEW_REQUIRED`. Rezerwacje R11f=2, lokalnie 2/800, 798 wolnych; plan pozostałych 325 wywołań przed błędami (3 listy + 305 stats + 17 probe), 348 wolnych w łącznym suficie 350. Aktualne saldo dostawcy nie jest odczytane po stronie danych; kolejna próba kwoty wymagana automatycznie.
- Odbiór pierwszej strony PASS wg agregatów terminala. Dalsze pobieranie wstrzymane do osobnej wyraźnej zgody właściciela na kampanię R11f: łączny limit 350 z uwzględnieniem już wykonanych 2 (maks. 348 nowych rezerwacji), maks. 305 statystyk; bez innych endpointów/lig. Nie zmieniano freeze, produkcji ani modeli.

## R11f — kampania pobierania zakończona, 18.12.2026 07:51 CET

Właściciel odrębnie zatwierdził łączny limit 350 zapytań API oraz maks. 305 statystyk meczowych. Na OPPO/UserLAnd uruchomiono `scripts.kb3_r11f_acquire resume --approve-calls 350 --approve-stats 305 --confirm-account-reviewed --review-first-page` (head `867856e`). Zrzut z terminala potwierdza:

- `R11F_ACQUISITION_COMPLETE`, plan `READY_FOR_OFFLINE_BENCHMARK`.
- Ekstraklasa 2025/26: 306 spotkań zakończonych, 4/4 zweryfikowane strony listy, 1 wcześniej obejrzany pilot wykluczony, 305/305 kwalifikowanych meczów z checkpointami stats; 0 brakujących list, 0 pozostałych stats, 0 deferred i 0 unavailable w R11f. Status partii `PHASE_COMPLETE_WITH_DEFERRED_STATS` dotyczy wspólnej księgi z odłożonym przypadkiem R11d, nie braków nowej próby.
- Kampania R11f: 327/350 rezerwacji (4 listy + 305 stats + 18 kontroli limitów wg planu), 23 niewykorzystane w suficie. Lokalnie 327/800 w dobie UTC, 473 wolne. Ostatni probe #51 o 06:46:07 UTC: limit 1000/dobę, 678 pozostałych przed ostatnimi pięcioma statystykami; w końcowym planie provider_remaining=null (nie wykonywać kolejnego probe bez potrzeby).
- Dane zapisywane lokalnie; nie ujawniono raw ani klucza. 305/305 checkpointów nie dowodzi kompletności wszystkich pól ani liczebności ostatecznej próby per rynek.
- Następny krok: wyłącznie offline `"$HOME/KB3/venv/bin/python" -m scripts.kb3_r11f_experiment benchmark` w `~/kb3-r11d`. Kod i instrukcja sprawdzone na przypiętym head #231. Benchmark ponownie sprawdza istniejący freeze, otwiera bazę tylko do odczytu i zapisuje osobny prywatny `~/KB3/private/soccer-data/r11f-report-v1.json`; oczekiwany `R11F_COMPLETE_OFFLINE`. Nie usuwać ani nie nadpisywać istniejących raportów, nie wykonywać dodatkowych GET. Następnie odczytać metryki, liczebności i porównania sparowane, udokumentować decyzję. Wciąż retrospektywny benchmark, nie automatyczna promocja modelu. Żadna nowa liga przed odbiorem R11f.

## R11f — obliczenie benchmarku offline zakończone, 18.12.2026 07:54 CET

Zrzut właściciela potwierdza `R11F_COMPLETE_OFFLINE /home/userland/KB3/private/soccer-data/r11f-report-v1.json` po uruchomieniu `scripts.kb3_r11f_experiment benchmark` na head `867856e`. Raport istnieje wg komunikatu programu; bez ponownego pobierania danych i bez modyfikacji produkcji. Nie odczytano jeszcze wartości metryk ani prób per pole — **ocena wyników i domknięcie etapu pozostają otwarte**. Następny krok: odczytać z prywatnego raportu wyłącznie agregaty N/OVER/UNDER/tygodnie, LL/Brier/ECE referencji oraz wariantów raw/calibrated, sparowane 95% CI nominowanego wariantu vs empiryczna częstość oraz vs wersja raw. Nie dopasowywać ponownie ani nie wybierać champion na podstawie eksploracyjnego holdoutu; zachować raport i freeze. Bez nowych lig i GET do odbioru wyników.


## R11f — odbiór wyników i zamknięcie etapu badawczego POL, 18.12.2026 (08:05–08:06 CET)

Dwa zrzuty terminala właściciela z read-only odczytu `~/KB3/private/soccer-data/r11f-report-v1.json` na OPPO/UserLAnd: **305 ocenionych meczów w każdym z 5 pól, 35 tygodni**, pilot wykluczony. Próg każdego pola ustalony przed oceną: faule 24.5, rożne 9.5, żółte kartki 4.5, strzały 24.5, celne 8.5. Zapisano poniżej tylko agregaty, bez raw, kluczy i meczowych danych. Nie powtarzano benchmarku, nie wykonywano nowych GET.

Agregaty (Log Loss / Brier sum3 / ECE OVER; odczyt z terminala, zaokrąglenie do 4 miejsc). P = Poisson, NB = Negative Binomial, A = wariant z cechami. Strzałka oznacza raw → calibrated, temperatura zamrożona na 2024/25.

| Pole | OVER / UNDER | 50/50 | Empirical FIT | P | NB | A-P | A-NB |
|---|---:|---|---|---|---|---|---|
| Faule | 163/142 | .6931/.5000/.0344 | .6915/.4984/.0193 | .6961/.5029/.0513 → .6908/.4977/.0048 | .6923/.4991/.0273 → .6909/.4977/.0062 | .7199/.5214/.0941 → .6985/.5044/.0584 | .7142/.5171/.0895 → .6961/.5024/.0537 |
| Rożne | 149/156 | .6931/.5000/.0115 | .6977/.5045/.0489 | .6962/.5031/.0408 → .6986/.5054/.0533 | .6946/.5014/.0291 → .6956/.5024/.0366 | .7151/.5192/.1001 → .6955/.5022/.0380 | .7111/.5158/.0883 → .6947/.5014/.0343 |
| Żółte kartki | 120/185 | .6931/.5000/.1066 | .6800/.4868/.0691 | .6762/.4831/.0541 → .6724/.4793/.0319 | .6743/.4813/.0445 → .6710/.4780/.0184 | .6885/.4952/.0809 → .6885/.4952/.0809 | .6845/.4913/.0657 → .6845/.4913/.0657 |
| Strzały | 218/87 | .6931/.5000/.2148 | .6168/.4249/.0926 | .6249/.4326/.1114 → .6087/.4174/.0693 | .6313/.4387/.1245 → .6147/.4230/.0872 | .6829/.4900/.1594 → .6896/.4956/.1513 | .6829/.4900/.1594 → .6896/.4956/.1513 |
| Strzały celne | 146/159 | .6931/.5000/.0213 | .6923/.4991/.0031 | .6942/.5010/.0310 → .6923/.4991/.0025 | .6942/.5011/.0313 → .6923/.4991/.0027 | .7198/.5239/.0794 → .6948/.5016/.0244 | .7198/.5239/.0794 → .6948/.5016/.0244 |

Z góry nominowane warianty po kalibracji (candidate minus reference; wartości ujemne to poprawa, 600 sparowanych resampli tygodniowych; przedziały eksploracyjne, bez korekty wielokrotnych porównań):

| Pole / nominacja | ΔLL vs empirical FIT (z wartości zaokrąglonych) | CI95 LL vs FIT | CI95 Brier vs FIT | CI95 LL calibrated vs raw | CI95 Brier calibrated vs raw |
|---|---:|---|---|---|---|
| Faule / A-NB | +.0046 | [-.026719,.037492] | [-.025584,.03483] | [-.029683,-.007852] | [-.024171,-.006763] |
| Rożne / P | +.0009 | [-.000097,.001739] | [-.000096,.001728] | [-.000483,.004803] | [-.000481,.004779] |
| Żółte / NB | -.0090 | [-.021161,.003167] | [-.020830,.003092] | [-.009667,.002947] | [-.009450,.002876] |
| Strzały / P | -.0081 | [-.012261,-.004353] | [-.011385,-.004045] | [-.023614,-.009461] | [-.022161,-.008895] |
| Celne / A-P | +.0025 | [-.012915,.018008] | [-.012789,.017732] | [-.045695,-.007071] | [-.040399,-.006044] |

**Decyzja badawcza po R11f:** strzały P calibrated: kandydat do przyszłej niezależnej próby (LL .6087 vs .6168, ~1.31% niższy LL; Brier .4174 vs .4249, ~1.77% niższy; obydwa sparowane CI poniżej zera względem empirical FIT i raw). Żółte kartki NB calibrated: wymaga dalszej próby, poprawa punktowa LL/Brier/ECE, ale CI obu strat obejmują zero. Faule A-NB i celne A-P: wykazana poprawa kalibracji względem własnej raw wersji, brak wykazanej przewagi nad empirical FIT; nie rekomendować awansu, prostsze warianty potencjalnie diagnostyczne, nie dokonywać teraz nowej nominacji na już obejrzanych wynikach. Rożne P calibrated: brak przewagi, nawet stałe 50/50 lepsze punktowo niż wszystkie warianty w LL i Brier. Dla żadnego pola nie promować automatycznie modelu. R11f to jeden retrospektywny sezon/jedna liga, brak formalnego PIT, sezon używany w innych pracach KB3, brak kursów/ROI, korelacja liczebności (305 meczów, nie 1525 niezależnych przypadków). Flaga `cannot_prove_model_superiority=true` zachowana; przedziały nie są dowodem ogólnej wyższości modelu. Nie stroić ponownie pod ten holdout i nie re-run/usuwać freeze lub raportu.

**R11f: odbiór obliczeń i przegląd benchmarku ZAKOŃCZONY; wdrożenie NO-GO.** Pozostaje przyszła niezależna weryfikacja (R13), oryginalne GATE16/17 i 15/29 bez zmian. Zgodnie z decyzją właściciela o pracy sekwencyjnej można przejść do następnego zadania: offline inwentaryzacji wieloligowej z backlogu (R01/R11), wykorzystując istniejące repozytorium i archiwa, bez nowych GET/zakupów. Najpierw ustalić braki per liga, sezon, pole, last5/10/15, istniejące eksperymenty i ograniczenia chronologicznego PIT, wybrać na podstawie tych danych tylko jedną następną ligę z zapisanej pierwszej grupy. Jeśli potrzebne nowe zapytania Soccer Data, przed nimi osobny plan cache/list/stats/budżetu i osobna zgoda. Nie przenosić automatycznie budżetu R11f=350 ani wyników POL na inne ligi; brak zmian w działających modelach, writerze, A8/A9, TOP i produkcji. Nie rozpoczęto nowego kolektora ani treningu.


### Następny etap — wstępna inwentaryzacja istniejącego PitchAPI, 18.12.2026

Odczyt zachowanego [ROLLING_AFTER_RECHECK 16.12](../data/pit_sidecar/historical_multistat/2026-12-16/run-49816880588-1-summary/ROLLING_AFTER_RECHECK.json), bez nowych wywołań dostawcy. Dla sezonów 23/24–25/26: ESP 1138/1139 zindeksowanych zakończonych z obserwacjami stats (378/379,380/380,380/380), GER 917/917 (306,305,306); FRA 918/918 (306 każdy); ITA 1095/1140 (335/380,380/380,380/380). Są to liczby względem **zindeksowanego** terminarza, nie dowód pełnego oficjalnego katalogu (np. brakujące fixture), kompletności pól ani historycznego PIT. ENG nie występuje w tym raporcie (nie oznacza braku innych archiwów ENG); chroniony ENG TEST 2026/27 pozostaje wyłączony. Wstępnie proponowana **La Liga** jako pojedyncza pierwsza liga po POL ze względu na wysoką liczebność istniejących danych, 407 par xG5 i 917 core5 w całym zakresie raportu (wlicza bieżący sezon, nie używać tych liczników jako liczebności holdoutu). Przed wyborem potwierdzić aktualny cache, per-sezon/per-pole, istniejące badania A7/V3-R/A8/A9, wcześniejsze użycie sezonów i prawa/semantykę. Nie określono jeszcze potrzeb nowego API; najpierw offline audyt, wykorzystanie istniejących mechanizmów bez duplikacji. Nie przenosić wytrenowanych parametrów Soccer Data między źródłami bez odrębnego dowodu.


### La Liga — odbiór podsumowania lokalnego audytu Codexa i decyzja o następnym benchmarku, 18.12.2026

Właściciel przekazał tekst końcowego podsumowania Codexa. Deklarowany zakres PitchAPI ESP 23/24–25/26: 1139/1140 oczekiwanych meczów w indeksie, 1138 z obserwacjami stats, 1029 z weryfikowanym xG obu drużyn. Te trzy agregaty są zgodne z sumami per sezon w zachowanym raporcie 16.12. Codex raportuje pełne xG obu drużyn last5/10/15 = 407/146/64 oraz tylko 1 komplet xG15 w 25/26; **przed wykorzystaniem liczników sprawdzić zakres wierszy i datę/SHA snapshotu**, ponieważ identyczne 407/146/64 w raporcie 16.12 dla ESP dotyczą agregatu z bieżącym 26/27. Nie traktować ich automatycznie jako liczebności wyłącznie trzech zamkniętych sezonów, TRAIN ani HOLDOUT. Codex odtworzył wcześniejszy podział Step17: wszystkie 57 xG5 w proponowanym holdoucie było już w jego walidacji; według podsumowania nie są niezależną próbą. 0 nowych wywołań API, 0 treningów, zmiany deklarowane wyłącznie w lokalnej dokumentacji. Kopia repo u Codexa kończy się na 29.11; brak raportu/commita/PR audytu na main przy poprzednim sprawdzeniu, nie potwierdzono lokalnego pliku i jego SHA. Raport i lokalny dziennik zachować; **uzupełnić aktualne repo i dokumenty R11 przed implementacją**, nie nadpisywać lokalnej pracy i nie kopiować starego rejestru na main.

Decyzja robocza: wykonać osobny retrospektywny benchmark ESP bez xG, najpierw 1X2 (porównanie przyrostu informacji z dłuższych okien; nie jest to bezpośrednia kontynuacja testowanych w POL rynków count R11e/f). Istnieją narzędzia `scripts/kb3_core5_matched_experiment.py` (8 lig, CatBoost core5 vs xG/kartki), `scripts/step17_xg5_research_ablation.py`, `src/kb3_historical_feature_quality.py` (okna 5/10/15) oraz P1 split, A7/V3-R/A8/A9; rozszerzyć/reużyć po aktualnym audycie, nie dublować starej ablacji xG. Plan od Codexa: 23/24 rozgrzewka, 24/25 TRAIN, VIII–XII 2025 VALIDATION, I–V 2026 retrospektywny HOLDOUT. Dopasowanie parametrów wyłącznie TRAIN, ewentualna kalibracja na wydzielonej wcześniejszej części VALIDATION lub jasno odrębnym protokole (nie używać finalnego HOLDOUT do wyboru). Zamrozić hipotezę i parametry przed obliczeniem wyników: last5 vs last5+10 vs last5+10+15, te same faktyczne mecze i identyczny model, ustawienia, split, cele, baseline empiryczny 1X2 z TRAIN oraz istniejący Elo-only w miarę zgodności. Hipotetyczny cutoff zgodny z istniejącym eksperymentem PitchAPI (kickoff−2h, poprzednik +3h przed cutoff; jawnie różny od R11f 90 min). Wymagać wspólnego przecięcia kompletnych cech osobno w każdej fazie; raport n/coverage dla wszystkich wariantów i wspólnego przecięcia, daty graniczne i niezależne mecze, bez podmiany brakującego poprzednika na starszy ani imputacji zer. Chronologiczna aktualizacja tylko dojrzałymi poprzednikami, manifest SHA źródła i split; kontrola wcześniejszego użycia wszystkich rekordów, bez deklaracji niezależności całego holdoutu ani formalnego PIT. Raport LL, Brier sum3, ECE/reliability, trafność 1X2, sparowane tygodniowe CI, bez kursów/ROI. Jeśli za małe próbki lub powielony identyczny test, STOP i raport, bez sztucznego powiększania ani nowego GET. Oryginalny chroniony ENG TEST 2026/27 wyłączony. Oddzielny draft PR, syntetyczny CI offline, przed realnym lokalnym benchmarkiem odbiór kodu/planów i liczebności; żadnych zmian produkcyjnych, A8/A9, writera, TOP, M0, gate ani treningu produkcyjnego. Analiza count i prospektywny niezależny R13 pozostają oddzielnymi dalszymi pracami.


### La Liga — odbiór draftu #232 przed lokalnym preflight, 18.12.2026

[Draft PR #232](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/232), base `f6322109d2c0433e123509c09bcfbd8b08bb0e2e`, head `117d051df550f001c7932d36507dafa1b33ee130`, 5 plików (skrypt, testy, workflow offline, dokument/protokół i wpis rejestru), draft/open, nie merge'owano. [Actions #50255241900](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50255241900) zakończony success (syntetyczne CI); Codex deklaruje 9 nowych +24 istniejące testy lokalne, nie uruchomiono ich ponownie przez asystenta. Odczytano kod, testy, workflow, protokół i zależności na przypiętym head. Nie stwierdzono blokady do **samego lokalnego preflight**, żadnej zgody na benchmark przed jego odczytem.

Kod ogranicza SQL do ESP 23/24–25/26, dekompresuje przypięte archive w prywatnym katalogu, weryfikuje raw SHA `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`, gzip SHA `98d97dd2e3b834d8cd494ee9b7da83ffab45c52aaa8ddf4a240b84db31e03de6` oraz recheck `95e108cabe777aed4d5d4b113b24cf6431685349456317323fa626301651dfe7`, SQLite read-only/immutable; okna po 14/28/42 cechy, bez xG, cutoff −2h i lag +3h, korekty żółtych wyłącznie badawcze, wymagane kompletne rzeczywiste **zindeksowane** poprzedniki (1 brakujący fixture w rozgrzewce ogranicza kompletność). Te same 197 TRAIN/79 VALIDATION/157 HOLDOUT dla wszystkich wariantów i obu referencji, stałe CatBoost 1.2.8, brak kalibracji, early-stop i refit; Elo-only wykorzystuje przypięty wcześniejszy prior remisów ENG 720, historyczny replay ESP, nie dopasowywany na holdoucie. Próbki według niezależnego SQL Codexa: TRAIN 308/246/197 z 380; VALIDATION 132/102/79 z 171; HOLDOUT 189/173/157 z 209; selektor SHA `990a16f6a69efe78bc85f823cff67e3568d8462730e873daf956630f47180d7c`; 35/16/20 tygodni wspólnej próby. Protokół uzupełnił liczebności cache xG per sezon 163/82/43, 133/52/20, 111/12/1; 26/27 wnosi w tym cache 0 pełnych par, stąd 407/146/64 dla trzech zakończonych sezonów. To nie są próbki nowego testu bez xG.

Wszystkie 157 wspólnych HOLDOUT były już w zewnętrznej walidacji V3-R, w tym 42 w ocenie Step17 i 45 Core5; również 98 w fit Core5 i 23 w fit Step17 (role zależne od historycznego przebiegu, nie sumować). Ocena wyłącznie RETROSPECTIVE, nie niezależny HOLDOUT względem KB3, formal PIT=false. Marker `benchmark.started` blokuje ponowne uruchomienie tego konkretnego katalogu (nie globalnie wszystkich katalogów); nie usuwać i nie obchodzić. Brak automatycznej zmiany champion, produkcji i gate.

Następny krok: osobny lokalny checkout `~/kb3-laliga-232` dokładnego head z potrzebnymi kodem, modelem referencyjnym i wersjonowanym skompresowanym archiwum/recheck; żadnego nowego pobierania danych u dostawcy. Nie przełączać produkcji ani `~/kb3-r11d`. Sprawdzić Python >=3.11, cryptography, CatBoost 1.2.8 (brak potwierdzenia ARM64; nie instalować ani nie zmieniać środowiska w ciemno), wolne miejsce na prywatną dekompresję ok. 203 MB. Preflight bez treningu do nowego `~/KB3/private/laliga-retro-1x2-v1`; odczytać status READY_FOR_REVIEW, liczebności 197/79/157, SHA selektora powyżej, wersję CatBoost, brak marker/raport. Dopiero po odbiorze preflight osobne uruchomienie benchmarku w tym samym checkout i katalogu. Przy błędzie zatrzymać się, nie usuwać manifestów ani nie zmieniać hashy. 0 provider calls, 0 nowych rzeczywistych treningów. Wpis Codexa w draft pozostaje nieprzeniesiony, ten odbiór dopisany do main.


### La Liga — lokalny preflight PASS, blokada CatBoost, 18.12.2026 09:28 CET

Zrzut OPPO/UserLAnd: osobny checkout `~/kb3-laliga-232`, HEAD `117d051`, pobrano wersjonowane źródła z GitHub (nie provider API). Python 3.13.5, import cryptography bez błędu; import CatBoost: `ModuleNotFoundError: No module named 'catboost'`. Sam preflight ukończony `READY_FOR_REVIEW /home/userland/KB3/private/laliga-retro-1x2-v1`; nie wykonano treningu, nie odczytano jeszcze liczebności/SHA manifestu z telefonu. Nie powtarzać checkout/preflight, nie usuwać manifestu. Oficjalny PyPI posiada [CatBoost 1.2.8 CPython 3.13 Linux ARM64 manylinux2014](https://pypi.org/project/catboost/1.2.8/#files), 98,7 MB, SHA256 pliku `a72681c50cbfe2fa4a6f85934bc707e0f7ff50a10a51801317418adf09d57cef`; nie jest to dowód działania na PRoot/OPPO. Proponowane oddzielne venv `~/KB3/private/laliga-venv-128`, instalacja wyłącznie wheel (bez kompilacji, PyPI, CatBoost==1.2.8, cryptography zgodna z CI); nie modyfikować `~/KB3/venv`. Wymagany test importu, mały syntetyczny fit CPU i sprawdzenie selector SHA oraz 197/79/157 w istniejącym preflight. Po potwierdzeniu można uruchomić benchmark z nowego interpreter-a i tym samym katalogiem/checkout, pod warunkiem zgodnego manifestu; nie kasować markerów. 0 zapytań do dostawców danych. Produkcja bez zmian.


### La Liga — CatBoost działa na OPPO, test syntetyczny PASS, 18.12.2026 09:32 CET

Zrzut właściciela potwierdza instalację CatBoost 1.2.8 z gotowego wheel CPython 3.13 manylinux2014-aarch64 (98,7 MB) w odseparowanym `~/KB3/private/laliga-venv-128`, wraz z cryptography 46.0.7, numpy 2.5.5, pandas 3.1.2 i scipy 1.18.1; komunikaty `CatBoost: 1.2.8`, `CATBOOST TEST: OK` po 3 iteracjach na 12 syntetycznych wierszach, CPU/2 wątki. Nie zmieniano produkcyjnego venv, nie wykonano GET do dostawców danych. Odbiór środowiska PASS, nie jest to wynik na rzeczywistych meczach. Następny krok: pojedyncze polecenie w osobnym checkout `~/kb3-laliga-232` na head `117d051df550f001c7932d36507dafa1b33ee130`; przed benchmarkiem potwierdzić brak modyfikowanych plików śledzonych, istniejący `preflight.json` READY_FOR_REVIEW, SHA wspólnego selektora `990a16f6a69efe78bc85f823cff67e3568d8462730e873daf956630f47180d7c`, common TRAIN/VALIDATION/HOLDOUT 197/79/157, brak `benchmark.started` i `benchmark.json`. Tylko przy pełnej zgodności wykonać jednorazowy `benchmark --outdir "$HOME/KB3/private/laliga-retro-1x2-v1"` za pomocą nowego badawczego Python-a. Sam benchmark ponownie zweryfikuje pełny manifest; w razie błędu nie usuwać markerów, nie ponawiać holdoutu i nie zmieniać danych. Raport `benchmark.json`, oczekiwany COMPLETE_RESEARCH_ONLY, następnie odczyt agregatów do oceny 1X2. Nadal RETROSPECTIVE, nie formalny PIT, wcześniejsze użycie próby znane, bez automatycznego wdrożenia. Nie uruchomiono jeszcze rzeczywistych obliczeń przez asystenta.


### La Liga — benchmark rzeczywisty zakończony offline, 18.12.2026 09:44 CET

Zrzut OPPO/UserLAnd potwierdza przejście wszystkich guardów dla osobnego checkout `~/kb3-laliga-232` head `117d051df550f001c7932d36507dafa1b33ee130` i Python-a z `~/KB3/private/laliga-venv-128`: `TRAIN 197`, `VALIDATION 79`, `HOLDOUT 157`, `PREFLIGHT VERIFIED`, następnie **`COMPLETE_RESEARCH_ONLY /home/userland/KB3/private/laliga-retro-1x2-v1`** i powrót do promptu. Właściwe obliczenia rzeczywistych danych zakończone. Nie wykonywać ponownie benchmarku ani nie kasować markerów, zachować `preflight.json`, `benchmark.started`, `benchmark.json`. Nie odczytano jeszcze wartości metryk ani sparowanych CI, brak podstaw do ogłoszenia przewagi jakiegokolwiek wariantu. Następny krok: read-only odczyt istniejącego `benchmark.json` w prywatnym katalogu, agregaty LL/Brier sum3/ECE top1/accuracy dla 3 modeli i 2 referencji, VALIDATION/HOLDOUT, 9 porównań z CI; priorytet LL i Brier, wnioski eksploracyjne (próba HOLDOUT w całości wcześniej użyta przez V3-R). 0 nowych wywołań dostawców danych. Odbiór wyników nadal otwarty, brak zmian produkcyjnych.


### La Liga — odbiór wyników 1X2 i zamknięcie benchmarku, 18.12.2026 09:47 CET

Źródło: dwa zrzuty terminala właściciela z odczytu istniejącego prywatnego `~/KB3/private/laliga-retro-1x2-v1/benchmark.json` (bez ponownego treningu), po COMPLETE_RESEARCH_ONLY na head PR #232 `117d051df550f001c7932d36507dafa1b33ee130`. TRAIN=197, VALIDATION=79 (16 tygodni), retrospektywny HOLDOUT=157 (20 tygodni), wspólna próba identyczna dla pięciu wariantów. CatBoost 1.2.8 bez kalibracji, tylko PitchAPI, żadnego nowego GET. Odczyt agregatów ze zrzutu, nie bezpośrednio całego JSON. Zachować prywatny raport, preflight i marker; zakaz ponownego oceniania tej próby po strojeniu.

| Wariant | VALIDATION LL | Brier sum3 | ECE top1 | Accuracy | HOLDOUT LL | Brier sum3 | ECE top1 | Accuracy |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Elo-only | .9117 | .5323 | .0848 | 59.49% | .9822 | .5756 | .0559 | 55.41% |
| Empirical TRAIN | 1.0456 | .6298 | .1216 | 53.16% | 1.0435 | .6284 | .1250 | 53.50% |
| Last5 | .9724 | .5775 | .1634 | 55.70% | 1.0294 | .6170 | .0640 | 52.87% |
| Last5+10 | .9572 | .5685 | .0604 | 54.43% | 1.0169 | .6081 | .0445 | 50.32% |
| Last5+10+15 | .9272 | .5458 | .1282 | 58.23% | 1.0116 | .6034 | .0584 | 47.13% |

Sparowane bootstrap 95% CI (600 resampli tygodniowych; kandydat minus referencja, ujemne to poprawa, zaokrąglenie do 5 miejsc, przedziały niekorygowane za wielokrotne porównania). L5=Last5, L10=Last5+10, L15=Last5+10+15, Emp=Empirical TRAIN.

| Porównanie | VALIDATION LL | VALIDATION Brier | HOLDOUT LL | HOLDOUT Brier |
|---|---|---|---|---|
| L15 − Elo | [-.01499,.04503] | [-.00894,.03558] | [-.02148,.07353] | [.00137,.05355] |
| L15 − Emp | [-.19253,-.05458] | [-.13908,-.03689] | [-.07811,.01768] | [-.05744,.00994] |
| L15 − L5 | [-.08707,-.01156] | [-.06085,-.00816] | [-.03689,.00408] | [-.02703,.00055] |
| L15 − L10 | [-.05129,-.00942] | [-.03447,-.01010] | [-.02216,.01119] | [-.01555,.00536] |
| L10 − Elo | [.00412,.08654] | [.00755,.06633] | [-.01899,.08076] | [.00525,.05963] |
| L10 − Emp | [-.16944,-.01546] | [-.12256,-.01169] | [-.07163,.02453] | [-.05185,.01460] |
| L10 − L5 | [-.05186,.01061] | [-.03536,.00990] | [-.02944,.00644] | [-.01995,.00322] |
| L5 − Elo | [.01417,.10728] | [.01423,.07632] | [-.00743,.09248] | [.01234,.06944] |
| L5 − Emp | [-.13353,-.01444] | [-.09697,-.01243] | [-.05438,.03086] | [-.03982,.01980] |

**Decyzja badawcza:** Elo ma najlepszy punktowy LL/Brier/accuracy w obu okresach. Na retrospektywnym HOLDOUT wszystkie 3 CatBoost mają Brier gorszy od Elo również wg CI w całości powyżej 0; CI LL vs Elo obejmują 0, więc nie ogłaszać rozstrzygniętej przewagi LL. L15 ma najlepsze LL/Brier spośród CatBoost w obu okresach; w VALIDATION CI obu strat vs L5 i L10 poniżej 0, ale na HOLDOUT obejmują 0. Żaden CatBoost nie wykazał przewagi nad empirical TRAIN na HOLDOUT wg CI, mimo poprawy punktowej LL/Brier. L10 ma najniższe ECE top1 w obu okresach, jednak ECE samo nie wystarcza do promocji. Trafność L15 na HOLDOUT 47.13% vs 55.41% Elo. Wszystkie 157 spotkań wcześniej w walidacji V3-R (także częściowo Core5/Step17), brak niezależnego testu i formalnego PIT; bez generalizacji na inne ligi, sezony, rynki, bez wniosków o ROI. Nie uznawać tej próby za nowy gate.

**La Liga 1X2: ZAKOŃCZONY benchmark badawczy, NO-GO dla promocji CatBoost/nowego okna.** PR #232 pozostawić draft jako ślad badawczy, bez merge produkcji. Nie zmieniano modelu Elo, M0, writerów A8/A9, TOP, formalnych GATE16/17 ani 15/29. Nie powtarzać wcześniejszej ablacji xG, preflight ani benchmarku w nowym katalogu w celu obejścia guardu.

**Następny proponowany etap (R05/R11, nadal jedna liga ESP):** offline sprawdzić, czy istnieje już równoważny benchmark rynków count (faule, rożne, żółte, wszystkie/celne strzały) na PitchAPI La Liga w A7/A8/A9, R11e/f oraz innych istniejących skryptach i PR; R11e/f dotyczyły Soccer Data POL, nie przenosić ich parametrów ani definicji. Wykorzystać obecny cache i wspólny kod, określić kompletność każdego pola/okna, poprawność definicji (w tym yellow) i wcześniejsze użycie meczów. Jeśli brak równoważnego badania i próbka wystarcza, przygotować osobny draft research-only z preflight/manifestem, empiryczną referencją TRAIN, prostym Poisson/NB i ewentualnym wariantem na cechach last5/10/15, uczonymi tylko na TRAIN. Progi i hipotezę zdefiniować przed oceną, na podstawie istniejącego protokołu i TRAIN (nie HOLDOUT), osobno per rynek, rynek nierozstrzygnięty semantycznie wykluczyć. Kalibracja tylko na wydzielonej wcześniejszej fazie, identyczna próba porównawcza, LL/Brier/ECE i sparowane tygodniowe CI, raport pokrycia. Przestrzegać identycznych cutoff/lag i RETROSPECTIVE, nie korzystać z chronionego ENG TEST. Najpierw raport audytu, plan i syntetyczne testy offline; bez rzeczywistego treningu/odczytu metryk HOLDOUT przed odbiorem. Jeśli wcześniejszy odpowiednik istnieje, podsumować istniejące wyniki zamiast duplikować. Zero nowych provider GET, bez nowych zakupów i bez zmian produkcyjnych. Niezależny prospektywny R13 pozostaje wymagany.


### La Liga R05/R11 — odbiór draftu #233 przed lokalnym preflight, 18.12.2026

[Draft PR #233](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/233) open, base `399b39e6a4cd8848245ea6d8d3286f9bc3821dbc`, head `5a991922ce582d3a67583dfaff2d1d8b5c41b08b`, branch `research/laliga-r05-r11-counts`, 6 plików, [CI #50262227915](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50262227915) completed/success (12 nowych testów syntetycznych w workflow; Codex deklaruje 59 testów offline łącznie, nie ponawiano ich przez asystenta). Wpis Codexa na branch draft; main przed zapisem nie zawierał tego wpisu. Odczytano protokół, kod preflight/comparison oraz istniejący kontrakt A7 `checked_cohort`. A7 już wykonano — nie ponawiać treningu, A5/A6, pobrania ani aktywacji; potrzebne są oryginalne istniejące prywatne pliki `PRIVATE_COHORT.json` i `COHORT_REPORT.json` (nie sam `A7_REPORT.json` z wynikami). Kontrakt A7 wymaga zgodnego canonical SHA/receiptu, 7329 rekordów, flag badawczych, chronologicznych ról i spójnych wartości. Nie przesyłać plików ani klucza do czatu/GitHub. Jeśli pliki nie występują na OPPO po migracji, odszukać lokalny backup/oryginalny host lub przygotować odrębny plan przywrócenia istniejącego dowodu, nie omijać kontroli i nie pobierać powtórnie od dostawcy.

Audyt Codexa: 1139/1140 wpisów indeksu, 1138 z obserwacjami. Cztery pola (fouls/corners/total_shots/ShotsOnTarget) po 1138 par; surowe okna 5/10/15 TRAIN 367/352/337, VALIDATION 158/144/129, HOLDOUT 209/209/209 **przed** kwalifikacją okresu i ostrożnym wyłączeniem historii dwóch drużyn brakującego fixture z rozgrzewki. Żółte 921 par, 168 potwierdzeń event i 12 konfliktów recheck, okna HOLDOUT 32/7/1: zablokowane. Ostateczne wspólne n może być znacznie niższe — nie ustalono go. Preflight Cloud `BLOCKED_A7_PERIOD_EVIDENCE_MISSING` to oczekiwana blokada, nie awaria modelu. Dowód A7 musi zgadzać się po ID, kickoff, obu drużynach, czasie obserwacji, SHA payloadu i obu wartościach pola (również każdy poprzednik); nie implikuje PIT ani zgodności bukmacherów. Min. 100 TRAIN, po 50 VALIDATION/HOLDOUT oraz po 8 tygodni UTC oceny. Badanie nadal retrospektywne, nie niezależne, bez kalibracji, 0 nowych provider calls.

**Zgoda wyłącznie na lokalny preflight.** W następnej kolejności OPPO: zlokalizować istniejącą parę A7, użyć odseparowanego checkoutu `~/kb3-laliga-counts` z przypiętym head, korzystać z istniejącego skompresowanego archiwum #232 (o ile dostępne; w przeciwnym razie wersjonowany GitHub, nie API dostawcy), dekompresja do pliku prywatnego `~/KB3/private/laliga-counts-source-v1.sqlite` i SHA `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`, weryfikacja rechecks przez skrypt. Użyć sprawdzonego badawczego Python-a `~/KB3/private/laliga-venv-128/bin/python`; bez nowych zależności. Uruchomić wyłącznie `preflight --db ... --outdir "$HOME/KB3/private/laliga-r05-r11-v1" --a7-cohort ... --a7-receipt ...`. Odczyt do odbioru: status i SHA manifestu, candidate_fields/blocked_fields, per pole TRAIN/VALIDATION/HOLDOUT common_n/common_weeks oraz role A7. Nie uruchamiać benchmarku przed odbiorem, nie nadpisywać istniejących raportów, nie kasować markerów. Oryginalny ENG TEST, 15/29, produkcja, A8/A9, TOP i M0 bez zmian. Brak nowego treningu i wywołań dostawców.


### La Liga R05/R11 — lokalny preflight zakończony, 18.12.2026 10:21 CET

Zrzut OPPO/UserLAnd: `A7 FILES FOUND` (znaleziono po jednym istniejącym PRIVATE_COHORT.json i COHORT_REPORT.json), osobny checkout `~/kb3-laliga-counts` head `5a991922ce582d3a67583dfaff2d1d8b5c41b08b`; skompresowany snapshot pobrany z GitHub, dekompresja i weryfikacja SHA zakończona DOBRZE, lokalny `~/KB3/private/laliga-counts-source-v1.sqlite`. Status **READY_FOR_REVIEW**, SHA istniejącego manifestu `0b4a06596a8d3db901aec940eca7793a5759d7dab2812365c6dbb6e0d3a38e69`, katalog `~/KB3/private/laliga-r05-r11-v1`. Potwierdzono przejście kontraktu zgodnej kohorty A7 oraz gotowość co najmniej jednego pola, nie odczytano jeszcze listy zakwalifikowanych pól, blocked_fields ani common_n/common_weeks per faza i role A7. Nie zakładać, że wszystkie cztery uzyskały gotowość. Żółte nadal poza zakresem. Kolejny krok **read-only odczyt istniejącego preflight.json**: zweryfikować SHA, status, candidate_fields/blocked_fields, rzeczywistą próbę i tygodnie per pole oraz role A7 na wspólnej próbie. Dopiero po odbiorze tych informacji oddzielne polecenie benchmark z zatwierdzonym SHA. Nie powtarzać preflight, klonowania, A7 ani nie usuwać manifestów. Brak nowych zapytań dostawców, treningu i zmian produkcyjnych; formalny PIT i niezależny HOLDOUT niepotwierdzone.


### La Liga R05/R11 — odbiór manifestu i zgoda badawcza na jednorazowy benchmark, 18.12.2026 10:25 CET

Zrzut właściciela z read-only odczytu `preflight.json`: READY_FOR_REVIEW, SHA `0b4a06596a8d3db901aec940eca7793a5759d7dab2812365c6dbb6e0d3a38e69`, candidate_fields = fouls, corners, total_shots, ShotsOnTarget; blocked yellow_cards = YELLOW_DEFINITION_AND_PERIOD_PENDING. **Wszystkie cztery pola dopuszczone**. W każdym pola identyczne liczebności i role A7:

| Faza | N wspólne w obrębie pola | Tygodnie UTC | Role poprzedniego A7 |
|---|---:|---:|---|
| TRAIN | 312 | 36 | RETRO_TRAIN 312 |
| VALIDATION | 129 | 17 | RETRO_TRAIN 73, RETRO_VALIDATION 56 |
| HOLDOUT | 209 | 20 | RETRO_EVALUATION 120, RETRO_VALIDATION 89 |

Spełniono progi 100/50/50 i 8 tygodni oceny. Wspólna próba per pole, nie sumować jako 836 niezależnych meczów; te agregaty same nie dowodzą identyczności ID między polami. Wszystkie 209 HOLDOUT były już w A7 (120 evaluation, 89 validation), więc wyłącznie badanie retrospektywne, nie niezależny test. Nie ponawiać A7, #232, preflight ani kolekcji. Dopuszczone jednorazowe wykonanie `benchmark` na dokładnym head `5a991922ce582d3a67583dfaff2d1d8b5c41b08b`, tym samym DB, parą A7 i katalogiem `~/KB3/private/laliga-r05-r11-v1`, z `--approve-preflight-sha256 0b4a06596a8d3db901aec940eca7793a5759d7dab2812365c6dbb6e0d3a38e69`. Skrypt ponownie weryfikuje manifest przed utworzeniem benchmark.started; nie kasować markerów/raportów przy błędzie. Oczekiwane COMPLETE_RESEARCH_ONLY i prywatny benchmark.json, następnie odczyt agregatów LL/Brier/ECE i sparowanych tygodniowych CI, bez strojenia/powtórnej oceny holdoutu, bez promocji. Cztery rynki, bez yellow, bez kalibracji, 0 nowych wywołań providerów; żadnego rzeczywistego treningu ani zmian produkcyjnych na moment odbioru. Oryginalny ENG TEST i gate bez zmian.


### La Liga R05/R11 — wykonanie benchmarku offline zakończone, 18.12.2026 10:32 CET

Zrzut OPPO potwierdza jednorazowe uruchomienie `scripts.kb3_laliga_count_preflight benchmark` w odseparowanym checkout `~/kb3-laliga-counts` head `5a991922ce582d3a67583dfaff2d1d8b5c41b08b`, zgodny zatwierdzony manifest SHA `0b4a06596a8d3db901aec940eca7793a5759d7dab2812365c6dbb6e0d3a38e69`, istniejąca para A7 i prywatne DB. **COMPLETE_RESEARCH_ONLY** i powrót do promptu. Cztery pola, 312/129/209 per pole, bez żółtych. Raport `~/KB3/private/laliga-r05-r11-v1/benchmark.json` według kontraktu programu zapisany; zachować razem z preflight.json i benchmark.started. Bez nowych zapytań do dostawców, bez wpływu na produkcję. Nie powtarzać benchmarku, nie usuwać markerów. Wartości metryk i CI jeszcze nie odczytano. Następny krok: read-only odczyt agregatów VALIDATION oraz retrospektywnego HOLDOUT (LL/Brier/ECE wszystkich 9 wariantów per pole), sparowane CI porównań z empiryczną referencją, statyczną rodziną oraz krótszymi oknami; wybory diagnostyczne wyłącznie na podstawie VALIDATION, wnioski eksploracyjne, bez promowania na podstawie HOLDOUT wcześniej użytego przez A7. Po odbiorze liczb zamknięcie etapu i decyzja kolejnych prac, bez nowego GET.


### La Liga R05/R11 — odbiór wyników i zamknięcie retrospektywnego benchmarku count, 18.12.2026 10:41 CET

Dwa zrzuty terminala z read-only odczytu prywatnego `~/KB3/private/laliga-r05-r11-v1/benchmark.json` po COMPLETE_RESEARCH_ONLY na head #233 `5a991922ce582d3a67583dfaff2d1d8b5c41b08b`. W każdym z czterech pól TRAIN=312, VALIDATION=129 (17 tygodni), HOLDOUT=209 (20 tygodni), wszystkie warianty na wspólnej próbie per pole; nie sumować jako 836 niezależnych meczów. Odczyt agregatów ze zrzutów, nie bezpośrednio całego JSON. Progi fouls 24.5, corners 9.5, total_shots 24.5, ShotsOnTarget 8.5; yellow zablokowane. Wartości LL/Brier sum3/ECE OVER zaokrąglone do 4 miejsc. P = Poisson, NB = Negative Binomial, 5/10/15 = odpowiednio last5, last5+10, last5+10+15, bez dodatkowej kalibracji.

| Pole | Wariant | VALIDATION LL/B/ECE | HOLDOUT LL/B/ECE |
|---|---|---|---|
| Strzały celne | Emp | .6915/.4983/.0193 | .7100/.5167/.1044 |
| Strzały celne | NB | .6930/.4998/.0333 | .7163/.5230/.1184 |
| Strzały celne | NB10 | .6813/.4882/.0209 | .6921/.4989/.0836 |
| Strzały celne | NB15 | .6765/.4835/.0087 | .6918/.4987/.0798 |
| Strzały celne | NB5 | .6875/.4943/.0237 | .6954/.5020/.0901 |
| Strzały celne | P | .6926/.4995/.0308 | .7151/.5218/.1160 |
| Strzały celne | P10 | .6812/.4881/.0289 | .6899/.4968/.0777 |
| Strzały celne | P15 | .6761/.4831/.0071 | .6897/.4966/.0736 |
| Strzały celne | P5 | .6877/.4946/.0238 | .6934/.5001/.0849 |
| Rożne | Emp | .6931/.5000/.0188 | .6957/.5026/.0358 |
| Rożne | NB | .6924/.4993/.0036 | .6940/.5008/.0206 |
| Rożne | NB10 | .7081/.5145/.0252 | .6924/.4991/.0238 |
| Rożne | NB15 | .7057/.5123/.0285 | .6886/.4954/.0207 |
| Rożne | NB5 | .7108/.5171/.0163 | .6958/.5025/.0208 |
| Rożne | P | .6924/.4993/.0009 | .6937/.5005/.0161 |
| Rożne | P10 | .7105/.5168/.0318 | .6925/.4992/.0214 |
| Rożne | P15 | .7080/.5145/.0353 | .6885/.4952/.0310 |
| Rożne | P5 | .7133/.5193/.0281 | .6962/.5029/.0152 |
| Faule | Emp | .6954/.5022/.0385 | .6952/.5020/.0359 |
| Faule | NB | .6932/.5000/.0198 | .6932/.5000/.0172 |
| Faule | NB10 | .6526/.4601/.0231 | .6649/.4720/.0361 |
| Faule | NB15 | .6469/.4543/.0378 | .6621/.4692/.0342 |
| Faule | NB5 | .6623/.4698/.0320 | .6690/.4760/.0171 |
| Faule | P | .6927/.4995/.0122 | .6928/.4996/.0096 |
| Faule | P10 | .6480/.4557/.0236 | .6625/.4697/.0495 |
| Faule | P15 | .6414/.4491/.0353 | .6594/.4666/.0645 |
| Faule | P5 | .6591/.4669/.0293 | .6670/.4742/.0458 |
| Strzały ogółem | Emp | .6917/.4984/.0420 | .7186/.5250/.1139 |
| Strzały ogółem | NB | .6886/.4954/.0160 | .7078/.5145/.0879 |
| Strzały ogółem | NB10 | .6642/.4716/.0227 | .6785/.4856/.0516 |
| Strzały ogółem | NB15 | .6572/.4649/.0571 | .6773/.4845/.0527 |
| Strzały ogółem | NB5 | .6718/.4787/.0181 | .6889/.4956/.0497 |
| Strzały ogółem | P | .6887/.4955/.0174 | .7083/.5150/.0893 |
| Strzały ogółem | P10 | .6626/.4701/.0475 | .6763/.4835/.0359 |
| Strzały ogółem | P15 | .6544/.4623/.0466 | .6751/.4825/.0443 |
| Strzały ogółem | P5 | .6714/.4782/.0284 | .6887/.4953/.0433 |

Wybrano diagnostycznie najlepszy wariant rolling wg LL na VALIDATION, nie wg HOLDOUT (wybór z sześciu rolling, nie z dziewięciu ogółem; dla rożnych oba statyczne warianty były punktowo lepsze na VALIDATION). Sparowane tygodniowe 95% CI na retrospektywnym HOLDOUT, 600 resampli, candidate minus reference, ujemne = poprawa; odczyt 5 miejsc, przedziały eksploracyjne bez korekty wielokrotnych porównań:

| Pole / rolling | HOLDOUT LL vs Emp | Brier vs Emp | LL vs statyczna ta sama rodzina | Brier vs statyczna rodzina | LL vs last10 | Brier vs last10 |
|---|---|---|---|---|---|---|
| Celne P15 | [-.03826,-.00350] | [-.03781,-.00353] | [-.04471,-.00774] | [-.04427,-.00766] | [-.00334,.00309] | [-.00322,.00303] |
| Rożne NB15 | [-.01855,.00467] | [-.01851,.00445] | [-.01713,.00555] | [-.01710,.00531] | [-.00660,-.00069] | [-.00648,-.00069] |
| Faule P15 | [-.05726,-.01396] | [-.05616,-.01421] | [-.05469,-.01186] | [-.05365,-.01192] | [-.00603,.00024] | [-.00596,.00017] |
| Strzały P15 | [-.06842,-.01891] | [-.06705,-.01830] | [-.05489,-.01357] | [-.05397,-.01309] | [-.00725,.00380] | [-.00690,.00379] |

**Decyzja badawcza:** trzy kandydatury do przyszłego niezależnego R13: P15 dla strzałów ogółem (LL .6751 vs .7186, ~6.05% poprawy, B .4825 vs .5250), fauli (.6594 vs .6952, ~5.15%, B .4666 vs .5020), celnych (.6897 vs .7100, ~2.86%, B .4966 vs .5167). W każdym z tych trzech pól CI obu strat w całości poniżej 0 względem empirical TRAIN i statycznego P; jednak CI P15 vs P10 obejmują 0, więc brak dowodu przewagi last15 nad last10. Poprawa ECE względem Emp dla strzałów ogółem i celnych, ale pogorszenie dla fauli (.0645 vs .0359 Emp i .0096 P). Nie dobierać kalibratora na obejrzanym HOLDOUT. Dla rożnych NB15 punktowo lepszy od empirical na HOLDOUT (~1.02% niepotwierdzonej poprawy LL), lecz CI vs Emp i NB obejmują 0, a statyczne P/NB lepsze na VALIDATION; CI vs NB10 poniżej 0 nie dowodzi przewagi nad bazą. Nie promować rożnych. Żółte pozostają zablokowane (semantyka, okres, pokrycie). Wszystkie 209 HOLDOUT były w A7 (120 evaluation, 89 validation), brak formalnego PIT i potwierdzenia definicji bukmachera, brak kursów/ROI, bez uogólniania na inne ligi; słowo HOLDOUT ma tu znaczenie retrospektywne. Nie ponawiać w celu optymalizacji parametrów na tej próbie.

**La Liga count: ZAKOŃCZONY etap retrospektywny; wdrożenie NO-GO.** PR #233 pozostaje draft research-only. #232 1X2 zakończony (Elo referencja); R11f POL oddzielnie zamknięty. Zachować prywatne raporty, manifesty i markery. Żadne nowe zapytania API ani zmiany w produkcji; brak zgody transferu parametrów między ligami i dostawcami. Oryginalny GATE16/17, ENG TEST, 15/29, TOP, A8/A9, M0 bez zmian.

**Następny proponowany krok sekwencyjny: R13 La Liga – przygotowanie protokołu przyszłościowego (offline, bez nowej kolekcji lub wdrożenia).** Najpierw sprawdzić istniejące forward/freeze/rozliczenie A8/A9 (#206/207 i kolejne), rejestr, rzeczywiste czasy dostępności, cache i źródła, nie dublować. Zamrozić kandydatury P15 dla fouls, total_shots i ShotsOnTarget wobec empirical TRAIN, statycznego P i istniejącego champion (tylko porównywalna tożsamość rynku/okres/linia); P10 jako ustalona kontrola długości, bez dobierania na nowych wynikach. Jawnie zapisać wzór, parametry, source/hash, cutoff, zakres nowej chronologicznej próby, kryteria minimum N/tygodni i zakończenia przed ujrzeniem wyniku; tylko rzeczywiście nowe, po zamrożeniu prognozowane mecze, bez retrospektywnego backfillu prognoz, bez przecieku, korekt parametrów i bez auto-promocji. Ustalić, czy istniejące lokalne archiwa/obieg pozwalają na prospektywne zbieranie bez nowych zapytań API; jeśli nie, raport blokady i osobny plan/budżet przed zgodą użytkownika, nie pozyskiwać danych. W tym kroku wyłącznie określenie gotowości i ewentualny draft protokołu/izolowanego research-only adaptera z syntetycznym CI, żadnego live uruchomienia, treningu, promocji, dodatkowych GET ani zmian produkcji przed odbiorem. Po przygotowaniu R13 można przejść do następnej pojedynczej ligi z backlogu, nie trzeba czekać na zgromadzenie całej przyszłej próby, ale nie deklarować R13 zakończonego.


### La Liga R13 — odbiór przygotowania draftu #234, 18.12.2026

[Draft PR #234](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/234) open, base `98bb5466355e45f86b2fa0996e76ea7cf9338220`, head `0fb67d6e60e71b1ecdf1a403fa83d8d60a9bcb08`, branch `research/laliga-r13-shadow`, 7 plików. [CI #50273228010](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50273228010) completed/success; Codex zgłasza 72 testy offline (8 nowych), nie uruchamiano ich ponownie przez asystenta. Odczytano protokół, preflight, adapter R13 i ścieżkę istniejącego cache A8/A9. Diff obejmuje również dwa współdzielone moduły count ledger/native forward, dlatego nie merge'ować przed odrębnym odbiorem regresji i integracji; checkout izolowany, nie produkcja. Wpis Codexa w draft, ten odbiór niezależnie w main.

Zakres: Poisson z zagnieżdżonymi 5+10+15 dla fauli 24.5, strzałów 24.5 i celnych 8.5; referencje P10, P statyczny oraz empirical TRAIN. Dokładne parametry TRAIN z #233 jeszcze nie potwierdzone/zamrożone (zaokrąglone agregaty nie wystarczą). Protokół 16 tygodni od wcześniej zewnętrznie poświadczonego startu, 7 dni na rozliczenie, min. 50 meczów i 8 tygodni UTC per pole; cutoff −2h i faktyczne dowody publikacji przed nim, tylko dokładne poprzedniki i dojrzałość +3h. Brak automatycznej promocji, kursów/ROI, kalibracji, żółtych i rożnych; champion wymaga odrębnego dopasowania identycznej semantyki/linia/cutoff i zamrożenia (statyczny P research nie jest nim automatycznie). Wrapper live, harmonogram, niezależne przypięcie dokładnych agregatów TRAIN i pełność indeksu nie są gotowe do uruchomienia. Nie deklarować gotowości do niezależnego pomiaru jedynie po syntetycznych testach.

Cloud: `BLOCKED_NO_LOCAL_STEP17_CACHE`. Następny krok **wyłącznie offline read-only preflight** na OPPO przez `scripts.kb3_laliga_r13_preflight` w odrębnym checkout `~/kb3-laliga-r13`, dokładny head powyżej, istniejący interpreter badawczy. Ścieżki z lokalnego `~/KB3/private/A89_P0_CONFIG.json`: `state/source-cache`, `owner_key`, `a7_report`. Nie wypisywać zawartości config/PEM, nie wczytywać tokena do rozmowy, nie uruchamiać owner_cycle, writera, sieci, publikacji hash ani freeze. Preflight używa wyłącznie istniejących numerycznych ZIP+JSON cache, weryfikuje skróty i odszyfrowuje lokalnie, raportuje status, targets_before_cutoff, indeks/unikatowe stats ESP oraz kompletność okien per pole; nie stanowi dowodu przyszłego pokrycia rozliczeń. Brak okien, plików, aktualnych meczów albo błąd oznacza odczyt blokady — nie wypełniać sztucznie i nie pobierać nowych danych. Po tym odbiorze zdecydować o R13; można przejść do audytu następnej ligi (GER) bez czekania na całą prospektywną próbę. 0 nowych provider calls, 0 zmian produkcyjnych; formalne gate, TOP, A8/A9 i 15/29 bez zmian.


### La Liga R13 — odbiór lokalnego preflight, blokada pokrycia, 18.12.2026 14:44 CET

Zrzut OPPO/UserLAnd na checkout `~/kb3-laliga-r13` head `0fb67d6e60e71b1ecdf1a403fa83d8d60a9bcb08`, korzystając z istniejącego config A8/A9 i prywatnego cache Step17: `mode=SHADOW`, `esp_indexed_fixtures=760`, `esp_stats_fixture_ids=38`, `targets_before_cutoff=9`. Dla każdego z fouls, total_shots, ShotsOnTarget: **9/9 R13_PREDECESSOR_STATS_MISSING**, 0 pełnych okien. Status **BLOCKED_NO_COMPLETE_WINDOWS**. Odczyt/dekoder lokalnych plików działa, ale obecny cache nie wystarcza do prognozowania tych dziewięciu meczów. Nie interpretować 38/760 jako pokrycia pełnych okien lub wyłącznie bieżącego sezonu, a 9×3 jako 27 różnych meczów. Brak dowodu, że dostawca nie posiada brakujących danych; preflight sprawdza istniejące lokalne archiwa, nie pełne zasoby PitchAPI. 0 nowych wywołań dostawców, bez freeze, live, treningu i zmian produkcyjnych.

**R13 La Liga: przygotowanie i weryfikacja lokalna zakończone; uruchomienie SHADOW WSTRZYMANE z powodu danych.** Nie powtarzać preflight bez nowej przyczyny, nie zastępować braków przypadkowymi starszymi danymi, nie usuwać guardów. Powrót do R13 wymaga odrębnego planu audytu legalnie dostępnego cache/historycznych obserwacji i faktycznych dowodów okresu oraz czasu publikacji (tylko znane przed przyszłym freeze), wyliczenia liczby brakujących unikatowych poprzedników/rozliczeń i budżetu; ewentualne nowe GET wymagają osobnej zgody. R13 nie jest uruchomiony ani formalnie ukończony, nawet po zamknięciu prac retrospektywnych ESP. Brak automatycznej zmiany modelu.

**Następne zadanie sekwencyjne: Bundesliga (GER), offline.** Zgodnie z wcześniejszą inwentaryzacją 917 z 917 zindeksowanych zakończonych meczów 23/24–25/26 ma obserwacje stats (306/305/306; względem nominalnych 918 jeden fixture prawdopodobnie brakujący). Najpierw aktualny main, audyt wcześniejszych A7/V3-R/Core5/Step17/R05 i nowych #232/#233; nie powtarzać równoważnych badań. Sprawdzić per-sezon/per-pole, xG, data quality, okresy/semantykę, brakujący fixture, okna last5/10/15, istniejącą zgodną prywatną kohortę A7 i wcześniejsze użycie meczów. Priorytet: nowy sparowany count benchmark GER z osobno dopasowanymi parametrami na danych PitchAPI GER, na podstawie wzorca #233 (nie transferować modelu ESP/POL). Chronologiczna rozgrzewka 23/24, TRAIN 24/25, VALIDATION VIII–XII 25 i retrospektywny HOLDOUT I–V 26. Wyłączyć rynki niepotwierdzone semantycznie lub z niewystarczającą próbą; progi i porównania zamrozić przed wynikami; baseline empirical TRAIN, statyczne P/NB i zagnieżdżone okna, identyczne mecze per pole, LL/Brier/ECE i sparowane tygodniowe CI. Nie kopiować na ślepo hiszpańskiej walidacji 20 drużyn; dla Bundesligi zweryfikować 18 drużyn i oczekiwany terminarz. Przygotować draft research-only z syntetycznym CI i lokalnym preflight, bez faktycznego benchmarku przed odbiorem. Jeżeli odpowiednik już istnieje, tylko raport wyników i propozycja nowego uzasadnionego testu. 1X2/xG tylko w audycie braków i duplikacji, na razie nie drugi równoległy trening. Zero nowych provider calls, bez zmian produkcyjnych/merge i bez naruszania chronionego ENG TEST, gate, A8/A9, TOP, 15/29.


### Bundesliga R05/R11 — odbiór draftu #235 przed lokalnym preflight, 18.12.2026

[Draft PR #235](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/235) open, base `e32b9577b4b8ef4858e73a4cca65d62bb45450c4`, head `fc148ba06602a1e54b96b1fa4735f05595ce1907`, branch `research/bundesliga-r05-r11-counts`, sześć plików. [CI #50310968769](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50310968769) completed/success po dodaniu cryptography; Codex zgłasza 117 testów offline (14 nowych), nie uruchomiono ponownie przez asystenta. Odczytano protokół, kod porównania, preflight i testy. Main nie zawierał jeszcze wpisu Codexa z draftu. Poprzednie badania A7/P2, V3-R, Core5, Step17 istnieją, R11e/f POL oraz #232–234 ESP nie zastępują nowego sparowanego GER. Nie ponawiano fit. Wszystkie 171 potencjalnych HOLDOUT są już w walidacji V3-R, więc ocena retrospektywna.

Audyt Codexa: 917/918, wszystkie 917 mają pary czterech natywnych pól. 18 drużyn per sezon, jedna brakująca skierowana para w 24/25; nieustalony termin/przyczyna, okna obejmujące historię dotkniętych drużyn w tym sezonie konserwatywnie odrzucone. Per pole okna 5/10/15 po filtrze terminarza: rozgrzewka 261/216/170, TRAIN 234/225/216 (z 305), VALIDATION 126/116/106 (z 135), HOLDOUT 171/171/171 (z 171), **przed** kwalifikacją okresu A7. Żółte 682 pary, recheck 176 potwierdzeń i 6 konfliktów, brak kompletnych okien last15; czerwone 917 par, brak dowodu okresu/semantyki, obie kategorie zablokowane. xG 819 verified pairs, 98 utrzymujących się rozbieżności, brak pierwotnego zegara publikacji, tylko audyt. Cloud `BLOCKED_A7_PERIOD_EVIDENCE_MISSING` — prawidłowa blokada, nie awaria. Protokół: 2023/24 rozgrzewka, 2024/25 TRAIN, VIII–XII25 VAL, I–V26 retro HOLDOUT; cutoff −2 h, +3 h poprzednik ściśle przed cutoffem, exact index, min. 100/50/50 i po 8 tyg. oceny. Progi i warianty jak #233 z wyłącznie parametrami TRAIN GER, 9 wariantów per pole, bez kalibracji, LL/Brier/ECE i sparowane tygodniowe CI.

**Odbiór wyłącznie na lokalny preflight** — nie uruchamiać benchmarku. Odrębny checkout `~/kb3-bundesliga-counts` dokładnego head, istniejący `~/KB3/private/laliga-venv-128/bin/python`, tests lokalne 14 syntetycznych (jeśli polecenie wykonane), istniejąca prywatna para A7 odnaleziona wcześniej. Reużyć `~/KB3/private/laliga-counts-source-v1.sqlite` read-only po sprawdzeniu tego samego SHA `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`, bez kolejnej dekompresji/kopii 203 MB; recheck pobrany z GitHub w checkout, jego SHA zweryfikuje preflight. Preflight do nowego `~/KB3/private/bundesliga-r05-r11-v1`; odczytać status, SHA, candidate_fields i blocked_fields, common n/tygodnie/role A7 per faza. Zachować prywatne pliki, nie nadpisywać manifestów ani nie kasować markerów. Zero nowych provider calls, bez zmian produkcyjnych i merge, GATE16/17 i ENG TEST bez zmian. R13 ESP pozostaje BLOCKED_NO_COMPLETE_WINDOWS, bez ponawiania.


### Bundesliga R05/R11 — lokalny preflight i odbiór manifestu, 18.12.2026 15:42 CET

Zrzut OPPO potwierdza osobny checkout `~/kb3-bundesliga-counts` head `fc148ba06602a1e54b96b1fa4735f05595ce1907`, read-only reuse istniejącego SQLite La Liga (SHA DOBRZE), 14/14 testów lokalnych PASS (0.679 s). Wypisy `BLOCKED_A7_PERIOD_EVIDENCE_MISSING` i `COMPLETE_RESEARCH_ONLY` **w obrębie testów syntetycznych** nie są rzeczywistą blokadą ani zakończeniem benchmarku. Po testach prywatne A7 i preflight rzeczywisty: **READY_FOR_REVIEW** SHA `55d45759a0694b300a77b3007ececd6fd1ba3b18e37f9f11517aa2a867d6d6fd`. Wszystkie cztery pola fouls/corners/total_shots/ShotsOnTarget dopuszczone, żółte i czerwone zablokowane semantycznie. W każdym pola identyczne liczebności i role A7:

| Faza | N wspólne per pole | Tygodnie UTC | Role A7 |
|---|---:|---:|---|
| TRAIN | 216 | 33 | RETRO_TRAIN 216 |
| VALIDATION | 106 | 15 | RETRO_TRAIN 57, RETRO_VALIDATION 49 |
| HOLDOUT | 171 | 18 | RETRO_EVALUATION 90, RETRO_VALIDATION 81 |

Wszystkie minima spełnione; liczebności potwierdzają zakres po dowodzie okresu i filtrze terminarza, nie sumować jako 684 niezależne mecze. Wszystkie 171 HOLDOUT wcześniej w A7 i V3-R — tylko retrospektywa, nie niezależny test/PIT. Zgoda badawcza na jednorazowe `benchmark` z dokładnym head, tym samym SQLite i parą A7, katalog `~/KB3/private/bundesliga-r05-r11-v1`, zatwierdzony SHA manifestu powyżej. Nie usuwać markerów, nie ponawiać fit/oceny. Po COMPLETE_RESEARCH_ONLY odczytać istniejący benchmark.json (LL/Brier/ECE i sparowane CI, najlepszego rolling wybrać na VALIDATION, nie HOLDOUT); nie promować automatycznie. 0 nowych wywołań providerów, bez zmian produkcyjnych, A8/A9, gate ani ENG TEST. Na moment odbioru tylko testy syntetyczne i rzeczywisty preflight, faktyczny benchmark oczekuje.


### Bundesliga R05/R11 — wykonanie benchmarku offline zakończone, 18.12.2026 16:04 CET

Zrzut OPPO potwierdza jednorazowe uruchomienie `scripts.kb3_bundesliga_count_preflight benchmark` na head `fc148ba06602a1e54b96b1fa4735f05595ce1907`, z istniejącym read-only DB, parą A7 i zatwierdzonym SHA manifestu `55d45759a0694b300a77b3007ececd6fd1ba3b18e37f9f11517aa2a867d6d6fd`. **COMPLETE_RESEARCH_ONLY** i powrót do promptu po rzeczywistym benchmarku. Cztery pola, TRAIN/VALIDATION/HOLDOUT 216/106/171 per pole, bez kartek. Raport `~/KB3/private/bundesliga-r05-r11-v1/benchmark.json` zapisany wg kontraktu programu, zachować preflight.json i benchmark.started. Nie powtarzać benchmarku, nie usuwać markerów. Wyniki metryk i CI jeszcze nie odczytano. Następny krok: read-only agregaty 9 wariantów per pole w VALIDATION i retrospektywnym HOLDOUT; nominacja najlepszego rolling wg VALIDATION i CI wobec empirical TRAIN, tej samej statycznej rodziny i poprzedniego okna. Porównanie opisowe z La Liga bez mieszania próbek/źródeł, bez promowania; cała próba HOLDOUT była wcześniej w A7 i V3-R. 0 nowych wywołań providerów, bez zmian produkcyjnych.


### Bundesliga R05/R11 — odbiór wyników i zamknięcie retrospektywy count, 18.12.2026 16:05 CET

Dwa zrzuty terminala z read-only odczytu `~/KB3/private/bundesliga-r05-r11-v1/benchmark.json` po COMPLETE_RESEARCH_ONLY na head #235 `fc148ba06602a1e54b96b1fa4735f05595ce1907`. W każdym z czterech pól TRAIN=216, VALIDATION=106 (15 tyg.), HOLDOUT=171 (18 tyg.), wspólna próba dla 9 wariantów w obrębie pola; nie sumować jako 684 niezależne mecze. Agregaty spisane ze zrzutów, bez bezpośredniego odczytu całego JSON. Progi i oznaczenia jak w #233: P = Poisson, NB = Negative Binomial, 5/10/15 = last5, last5+10, last5+10+15. Brak kalibracji, kartki wyłączone.

| Pole | Wariant | VALIDATION LL/Brier/ECE | HOLDOUT LL/Brier/ECE |
|---|---|---|---|
| Celne | Emp | .6900/.4967/.0397 | .6630/.4701/.0294 |
| Celne | NB | .6885/.4953/.0291 | .6645/.4716/.0401 |
| Celne | NB10 | .6965/.5027/.0769 | .6607/.4687/.0364 |
| Celne | NB15 | .6946/.5010/.0747 | .6579/.4659/.0396 |
| Celne | NB5 | .6987/.5047/.0854 | .6625/.4703/.0311 |
| Celne | P | .6896/.4964/.0372 | .6633/.4704/.0319 |
| Celne | P10 | .6981/.5042/.0851 | .6598/.4679/.0282 |
| Celne | P15 | .6960/.5023/.0706 | .6567/.4649/.0315 |
| Celne | P5 | .7006/.5063/.0977 | .6618/.4698/.0226 |
| Rożne | Emp | .6911/.4979/.0194 | .6932/.5000/.0096 |
| Rożne | NB | .6942/.5011/.0442 | .6935/.5003/.0152 |
| Rożne | NB10 | .6854/.4923/.0411 | .6876/.4944/.0207 |
| Rożne | NB15 | .6878/.4945/.0585 | .6890/.4957/.0239 |
| Rożne | NB5 | .6798/.4870/.0477 | .6929/.4997/.0263 |
| Rożne | P | .6933/.5001/.0386 | .6932/.5000/.0096 |
| Rożne | P10 | .6848/.4917/.0292 | .6873/.4941/.0154 |
| Rożne | P15 | .6873/.4940/.0295 | .6887/.4955/.0162 |
| Rożne | P5 | .6789/.4860/.0412 | .6931/.4999/.0151 |
| Faule | Emp | .5780/.3892/.0157 | .4886/.3060/.1102 |
| Faule | NB | .5786/.3897/.0212 | .4711/.2924/.0733 |
| Faule | NB10 | .5916/.3982/.0823 | .4458/.2761/.0502 |
| Faule | NB15 | .5905/.3973/.0649 | .4427/.2732/.0538 |
| Faule | NB5 | .5910/.3984/.0320 | .4463/.2770/.0510 |
| Faule | P | .5817/.3919/.0398 | .4644/.2876/.0547 |
| Faule | P10 | .5945/.3992/.0530 | .4398/.2728/.0313 |
| Faule | P15 | .5932/.3982/.0682 | .4360/.2695/.0354 |
| Faule | P5 | .5943/.3998/.0377 | .4405/.2738/.0323 |
| Strzały | Emp | .6720/.4790/.0166 | .6581/.4652/.0561 |
| Strzały | NB | .6724/.4794/.0218 | .6594/.4665/.0613 |
| Strzały | NB10 | .6495/.4577/.0597 | .6468/.4548/.0588 |
| Strzały | NB15 | .6473/.4555/.0435 | .6440/.4519/.0591 |
| Strzały | NB5 | .6562/.4641/.0771 | .6487/.4566/.0565 |
| Strzały | P | .6716/.4786/.0076 | .6537/.4610/.0319 |
| Strzały | P10 | .6468/.4558/.0352 | .6404/.4490/.0294 |
| Strzały | P15 | .6442/.4534/.0440 | .6367/.4455/.0298 |
| Strzały | P5 | .6545/.4628/.0236 | .6433/.4518/.0269 |

Najlepszy rolling wybrany diagnostycznie na VALIDATION spośród 6 rolling, nie wszystkich 9 wariantów i nie z HOLDOUT. Sparowane tygodniowe 95% CI na HOLDOUT (600 resampli, candidate minus reference, 5 miejsc, niekorygowane):

| Pole / rolling | LL vs Emp | Brier vs Emp | LL vs statyczna ta sama rodzina | Brier vs statyczna | LL vs last10 | Brier vs last10 |
|---|---|---|---|---|---|---|
| Celne NB15 | [-.02227,.01269] | [-.02049,.01279] | [-.02417,.01026] | [-.02267,.01089] | [-.00582,.00097] | [-.00566,.00086] |
| Rożne P5 | [-.02190,.02149] | [-.02163,.02119] | [-.02323,.02206] | [-.02298,.02177] | nie dotyczy | nie dotyczy |
| Faule NB15 | [-.06164,-.02773] | [-.04452,-.01992] | [-.04615,-.01020] | [-.03374,-.00607] | [-.00734,.00075] | [-.00584,.00000] |
| Strzały P15 | [-.03724,-.00355] | [-.03459,-.00357] | [-.03210,.00110] | [-.02976,.00133] | [-.00707,.00018] | [-.00676,-.00003] |

**Wniosek GER:** faule NB15 LL .4427 vs Emp .4886 (~9.39%), B .2732 vs .3060; CI obu strat ujemne vs emp i statyczne NB. Jednak na VALIDATION Emp oraz statyczne NB były lepsze od rolling, ECE NB15 na VAL gorsze od Emp, więc sygnał eksploracyjny wymagający niezależnego sprawdzenia, nie szeroka przewaga. P15 miał najniższą punktową LL na HOLDOUT (.4360), ale nie zmieniać nominacji na już obejrzanej próbie. Strzały P15 LL .6367 vs Emp .6581 (~3.25%), B .4455 vs .4652; oba CI ujemne vs emp, oba obejmują zero vs statyczny P. P15 vs P10 LL obejmuje zero, Brier minimalnie ujemny wg zaokrąglonego CI; nie ogłaszać przewagi dłuższego okna. Celne NB15 poprawa punktowa LL .6579 vs .6630 (~.77%), wszystkie CI obejmują zero, statyczne modele lepsze na VAL. Rożne P5 LL .6931 vs .6932 (~.01%), CI obejmują zero; brak przewagi. Kartki zablokowane. Wniosek opisowy vs La Liga: faule i wszyst. strzały powtarzają sygnał względem empirycznej referencji (ESP odpowiednio ~5.15% i 6.05%, GER ~9.39% i 3.25%), celne tylko ESP wykazało ujemne CI vs emp, rożne nigdzie nie. To różne kohorty i poziomy bazowe, nie bezpośredni sparowany test między ligami. Nie ma gwarancji przewagi modelu, a wszystkie 171 HOLDOUT wcześniej w V3-R i A7. Bez formalnego PIT/niezależności, zgodności bukmacherów ani ROI.

**Bundesliga count: retrospektywa ZAKOŃCZONA, wdrożenie NO-GO.** PR #235 pozostaje draft, zachować prywatne raporty/markery. Nominacje diagnostyczne do przyszłego R13 GER: faule NB15 i strzały P15 z jawnie opisanymi ograniczeniami i referencjami. Nie uruchamiać teraz kolejnego SHADOW, nie powielać adapterów R13 przed rozstrzygnięciem dostępności źródła i wspólnym planem przyszłych prognoz; brak dowodu, że cache GER wystarcza albo nie wystarcza. 1X2/xG GER dotychczas tylko zbadane pod kątem wcześniejszych prac, nie deklarować nowej ablacji. R13 ESP nadal BLOCKED_NO_COMPLETE_WINDOWS, bez live. 0 nowych wywołań providerów, bez zmian produkcyjnych, gate, A8/A9, TOP i M0.

**Następny sekwencyjny etap – Ligue 1 (FRA), offline:** dotychczasowy raport 16.12 deklaruje 918/918 zindeksowanych meczów 23/24–25/26, nie dowód pełności oficjalnego terminarza, okresu lub pól. Zweryfikować faktyczną liczbę drużyn i oczekiwane pary per sezon (format ligi), poprzednie badania A7/V3-R/Core5/Step17/R05 i duplikację, źródło/sha, kompletność count i okna po wyłączeniach. Jeżeli brak równoważnego benchmarku, przygotować draft research-only z wykorzystaniem wzorca #233/#235 bez przenoszenia parametrów, z oddzielnym TRAIN FRA, identyczną próbą per pole, cutoff −2 h, +3 h poprzednik ściśle przed cutoffem, A7 evidence dla celu/poprzednika, statyczne i rolling P/NB last5/10/15 vs empirical TRAIN, progi ustalone przed oceną, LL/Brier/ECE i sparowane tygodniowe CI. Wyłączyć rynki niekwalifikujące się. Raport minimalnej próby, chronologicznych ról i wcześniejszego użycia meczów, jawny RETROSPECTIVE. Preflight i CI offline, bez realnego fit/oceny przed odbiorem, zero nowych wywołań i bez produkcji. Wspólny późniejszy plan R13 i uzupełnienia cache odrębnie, po potwierdzeniu zakresu/kosztu i zgodzie; nie powtarzać dotychczasowego preflight ESP bez uzasadnienia.


### Ligue 1 R05/R11 — odbiór draftu #236 przed lokalnym preflight, 18.12.2026

[Draft PR #236](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/236) open, base `20d79328d6c6e6566219fe358edeeb831051d83a`, head `8a633b8c83ab842ae8dd9da0888214d545ccd59c`, branch `research/ligue1-r05-r11-counts`. Sześć plików wyłącznie badawczych, dokumentacji i syntetycznego CI. [CI #50325198522](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50325198522) completed/success; Codex zgłasza 118 testów offline (15 nowych), nie uruchomiono ponownie przez asystenta. Odczytano opis, protokół, kod preflight/porównania i testy. Poprzednie A7 statyczne, Core5, V3-R i Step17 nie stanowią równoważnego porównania count 5/10/15 FRA; nie ponawiano ich fitu.

Audyt Codexa: 918/918 obserwacji w 23/24–25/26, po 18 drużyn i 306 skierowanych par na sezon; dwa mecze z wynikiem przyznanym/niepełnym 90 min pozostają w indeksie, ale odpadają jako cele i unieważniają okna z ich udziałem. Cztery pola mają 918 par przed wyłączeniami; górne granice 5/10/15 per pole po wyłączeniach **280/261/247 TRAIN, 139/134/129 VALIDATION, 161/161/161 HOLDOUT** przed dowodem A7. Wszystkie 161 potencjalnych HOLDOUT w V3-R VALIDATION; przecięcia także Core5/Step17. Żółte 711 par przed wyłączeniami, 710 po, 13 konfliktów recheck; czerwone 918 par przed wyłączeniami; oba pola zablokowane semantycznie. 803 verified xG, 114 rozbieżności, jeden niepełny zapis, bez zegara publikacji, tylko audyt. Cloud BLOCKED_A7_PERIOD_EVIDENCE_MISSING to oczekiwana blokada. Protokół jak #233/#235, odrębny TRAIN FRA, 9 wariantów per pole, cutoff −2 h i dojrzałość poprzednika +3 h ściśle przed cutoffem, min 100/50/50 i po 8 tygodni oceny, LL/Brier/ECE i sparowane tygodniowe CI, bez kalibracji, bez PIT i bez niezależnego testu.

**Odbiór wyłącznie na lokalny preflight** — nie uruchamiać faktycznego benchmarku. Odrębny checkout `~/kb3-ligue1-counts` dokładnego head; ponownie użyć istniejącego badawczego Pythona `~/KB3/private/laliga-venv-128/bin/python`, 15 testów syntetycznych, tej samej prywatnej pary A7 oraz SQLite `~/KB3/private/laliga-counts-source-v1.sqlite` read-only po sprawdzeniu SHA `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`. Recheck SHA i pozostałe wejścia weryfikuje preflight. Nie kopiować ponownie 203 MB archiwum. Nowy katalog `~/KB3/private/ligue1-r05-r11-v1`; odczytać status, SHA, candidate_fields i blocked_fields, common n/tygodnie/role A7 per faza. Brak rzeczywistego treningu i scoringu do odbioru manifestu; nie kasować markerów, nie publikować A7. Zero nowych provider calls, produkcja, A8/A9, TOP, GATE16/17 i ENG TEST bez zmian. R13 ESP nadal wstrzymany.


### Ligue 1 R05/R11 — lokalny preflight i odbiór manifestu, 18.12.2026 16:32 CET

Zrzut OPPO potwierdza checkout `~/kb3-ligue1-counts` head `8a633b8c83ab842ae8dd9da0888214d545ccd59c`, reuse SQLite La Liga (SHA DOBRZE), 15/15 testów syntetycznych PASS (0.518 s); wypisy BLOCKED_A7_PERIOD_EVIDENCE_MISSING i COMPLETE_RESEARCH_ONLY podczas testów to symulacje, nie wynik rzeczywistego benchmarku. Następnie rzeczywisty preflight z prywatną parą A7: **READY_FOR_REVIEW**, SHA `c180322f627df37eddc176f106b7bce7fe0b79803b680ba32296b760dfcbf07d`. Dopuszczone cztery pola fouls/corners/total_shots/ShotsOnTarget, oba typy kartek nadal zablokowane. W każdym dopuszczonym polu identyczne liczebności:

| Faza | N wspólne per pole | Tygodnie UTC | Role A7 |
|---|---:|---:|---|
| TRAIN | 247 | 35 | RETRO_TRAIN 247 |
| VALIDATION | 129 | 15 | RETRO_TRAIN 76, RETRO_VALIDATION 53 |
| HOLDOUT | 161 | 18 | RETRO_EVALUATION 89, RETRO_VALIDATION 72 |

Minima spełnione, A7 nie zmniejszył górnych granic próby po wyłączeniach. Wszystkie 161 HOLDOUT były już w A7 i V3-R — retrospektywa, nie niezależny test/PIT. Zgoda badawcza na jednorazowy lokalny benchmark na tym samym dokładnym head, SQLite i parze A7, katalog `~/KB3/private/ligue1-r05-r11-v1`, z zatwierdzonym SHA manifestu powyżej, pod warunkiem braku markerów i zmian śledzonych. Nie usuwać markerów, nie ponawiać fit/oceny. Po COMPLETE_RESEARCH_ONLY odczytać istniejący benchmark.json i nominacje wg VALIDATION, metryki LL/Brier/ECE i sparowane tygodniowe CI; nie promować automatycznie. Zero nowych provider calls, produkcja, A8/A9, TOP, gate i ENG TEST bez zmian. Na moment odbioru rzeczywisty benchmark oczekuje.


### Ligue 1 R05/R11 — wykonanie benchmarku offline zakończone, 18.12.2026

Właściciel potwierdził komunikat COMPLETE po poleceniu jednorazowego benchmarku na head #236 `8a633b8c83ab842ae8dd9da0888214d545ccd59c`, z zatwierdzonym SHA preflight `c180322f627df37eddc176f106b7bce7fe0b79803b680ba32296b760dfcbf07d`. Potwierdzenie tekstowe właściciela, bez bezpośredniego odczytu prywatnego JSON w tym odbiorze. Raport oczekiwany w `~/KB3/private/ligue1-r05-r11-v1/benchmark.json`; cztery dopuszczone pola, 247/129/161 TRAIN/VALIDATION/HOLDOUT per pole. Zachować marker benchmark.started i preflight.json, nie ponawiać dopasowania ani oceny. Następny krok: wyłącznie odczyt raportu (n, LL/Brier/ECE wszystkich wariantów, zamrożona nominacja rolling na VALIDATION, HOLDOUT CI wobec empirical TRAIN, statycznej rodziny i poprzedniego okna; także porównanie opisowe ESP/GER). Brak odczytu metryk oznacza brak podstaw do wniosków o przewadze. Wszystkie 161 HOLDOUT użyto wcześniej w A7 i V3-R, brak niezależnego PIT. Bez nowych zapytań do dostawców i bez zmian produkcyjnych.


### Ligue 1 R05/R11 — odbiór wyników i zamknięcie retrospektywy count, 18.12.2026 16:35 CET

Dwa zrzuty OPPO potwierdzają COMPLETE_RESEARCH_ONLY i read-only odczyt `~/KB3/private/ligue1-r05-r11-v1/benchmark.json` na head #236 `8a633b8c83ab842ae8dd9da0888214d545ccd59c`. Każde z czterech pól: TRAIN 247, VALIDATION 129 (15 tyg.), HOLDOUT 161 (18 tyg.); wspólna próba per pole, nie 644 niezależne mecze. Agregaty spisane ze zrzutów, bez bezpośredniego odczytu całego JSON. Progi i oznaczenia jak #233/#235; P = Poisson, NB = Negative Binomial, 5/10/15 = last5, last5+10, last5+10+15. Brak kalibracji, kartki wyłączone.

| Pole | Wariant | VALIDATION LL/Brier/ECE | HOLDOUT LL/Brier/ECE |
|---|---|---|---|
| Celne | Emp | .6943/.5011/.0308 | .6926/.4994/.0223 |
| Celne | NB | .6991/.5059/.0576 | .6965/.5032/.0490 |
| Celne | NB10 | .6969/.5037/.0221 | .6906/.4974/.0298 |
| Celne | NB15 | .6950/.5018/.0214 | .6887/.4955/.0071 |
| Celne | NB5 | .6980/.5049/.0223 | .6870/.4938/.0192 |
| Celne | P | .7018/.5085/.0678 | .6987/.5055/.0593 |
| Celne | P10 | .6977/.5044/.0332 | .6911/.4979/.0111 |
| Celne | P15 | .6957/.5024/.0541 | .6887/.4956/.0126 |
| Celne | P5 | .6991/.5059/.0767 | .6877/.4944/.0169 |
| Rożne | Emp | .6910/.4978/.0113 | .6969/.5037/.0431 |
| Rożne | NB | .6911/.4980/.0146 | .6975/.5043/.0464 |
| Rożne | NB10 | .6978/.5044/.0023 | .6854/.4923/.0485 |
| Rożne | NB15 | .6975/.5041/.0161 | .6897/.4965/.0495 |
| Rożne | NB5 | .6962/.5030/.0231 | .6794/.4864/.0580 |
| Rożne | P | .6910/.4978/.0115 | .6969/.5037/.0433 |
| Rożne | P10 | .6988/.5054/.0052 | .6844/.4913/.0455 |
| Rożne | P15 | .6985/.5050/.0210 | .6889/.4958/.0465 |
| Rożne | P5 | .6973/.5040/.0220 | .6780/.4851/.0489 |
| Faule | Emp | .6981/.5050/.0535 | .6815/.4883/.0683 |
| Faule | NB | .6997/.5065/.0603 | .6797/.4866/.0615 |
| Faule | NB10 | .6862/.4935/.0675 | .6389/.4474/.0614 |
| Faule | NB15 | .6808/.4882/.0921 | .6388/.4472/.0722 |
| Faule | NB5 | .6882/.4956/.0769 | .6358/.4445/.0718 |
| Faule | P | .6994/.5062/.0589 | .6800/.4869/.0629 |
| Faule | P10 | .6858/.4931/.0581 | .6370/.4457/.0764 |
| Faule | P15 | .6798/.4873/.0916 | .6368/.4455/.0752 |
| Faule | P5 | .6881/.4956/.0837 | .6336/.4427/.0636 |
| Strzały | Emp | .6937/.5005/.0254 | .6925/.4994/.0219 |
| Strzały | NB | .6942/.5011/.0304 | .6922/.4990/.0170 |
| Strzały | NB10 | .6740/.4811/.0765 | .6734/.4806/.0364 |
| Strzały | NB15 | .6756/.4827/.0715 | .6750/.4821/.0399 |
| Strzały | NB5 | .6743/.4814/.0647 | .6735/.4807/.0309 |
| Strzały | P | .6955/.5024/.0395 | .6917/.4986/.0078 |
| Strzały | P10 | .6733/.4805/.0722 | .6709/.4782/.0298 |
| Strzały | P15 | .6751/.4823/.0858 | .6725/.4796/.0338 |
| Strzały | P5 | .6740/.4812/.0553 | .6713/.4786/.0236 |

Nominacje rolling utrwalone przez kod na VALIDATION spośród 6 rolling, nie wszystkich 9 wariantów. Eksploracyjne sparowane tygodniowe 95% CI (600 resampli, bez korekty wielokrotnych porównań, candidate minus reference):

| Pole / rolling | LL vs Emp | Brier vs Emp | LL vs statyczna ta sama rodzina | Brier vs statyczna | LL vs poprzednie okno | Brier vs poprzednie okno |
|---|---|---|---|---|---|---|
| Celne NB15 | [-.02236,.01694] | [-.02218,.01685] | [-.03228,.02117] | [-.03189,.02105] | [-.00693,.00291] | [-.00681,.00291] |
| Rożne NB5 | [-.03287,-.00225] | [-.03269,-.00250] | [-.03401,-.00276] | [-.03364,-.00267] | nie dotyczy | nie dotyczy |
| Faule P15 | [-.07305,-.01751] | [-.07050,-.01631] | [-.07219,-.01509] | [-.07021,-.01388] | [-.00463,.00411] | [-.00468,.00383] |
| Strzały P10 | [-.04841,.00380] | [-.04737,.00381] | [-.04557,.00466] | [-.04458,.00468] | [-.00807,.00690] | [-.00758,.00665] |

**Wniosek FRA:** faule P15 LL .6368 vs Emp .6815 (~6.56% niższy LL), B .4455 vs .4883, oba CI poniżej zera vs Emp i P; P15 vs P10 oba CI zawierają 0; ECE pogorszone (.0752 vs .0683 Emp), P5 punktowo lepszy na HOLDOUT (.6336), nie zmieniać nominacji. Rożne NB5 LL .6794 vs Emp .6969 (~2.51%), B .4864 vs .5037; oba CI poniżej 0 vs Emp i statyczne NB. To pierwszy taki sygnał dla rożnych w #233/#235/#236, ale statyczne/empiryczne modele lepsze na VALIDATION, ECE NB5 na HOLDOUT gorsze (.0580 vs .0431 Emp), P5 ma lepszy punktowy LL na HOLDOUT (.6780), bez zmiany nominacji. Strzały P10 LL .6709 vs .6925 (~3.12%), B .4782 vs .4994; wszystkie raportowane CI zawierają 0, ECE gorsze niż Emp (.0298 vs .0219); obiecujące jedynie punktowo. Celne NB15 LL .6887 vs .6926 (~.56%), B .4955 vs .4994; wszystkie CI obejmują 0, Emp lepsza na VALIDATION, ECE NB15 na HOLDOUT .0071 vs Emp .0223, nie udowodniono przewagi. Nie dobierać wariantów ani kalibracji pod obejrzany HOLDOUT.

Porównanie opisowe: faule rolling wykazały ujemne CI względem Emp i własnej statycznej rodziny w ESP (P15, 5.15%), GER (NB15, 9.39%) i FRA (P15, 6.56%); strzały ogółem względem Emp ESP P15 6.05% i GER P15 3.25%, FRA P10 tylko punktowo 3.12%; celne ujemne CI jedynie ESP P15, a rożne jedynie FRA NB5. R11f POL oddzielne źródło/protokół, strzały P calibrated ~1.31% niższy LL. Nie porównywać tych odsetków jako trafności, ROI ani sparowanych między ligami efektów. Wszystkie 161 HOLDOUT FRA w A7 i V3-R, brak formalnego PIT i kompatybilności bukmacherów.

**Ligue 1 count: retrospektywa ZAKOŃCZONA, wdrożenie NO-GO.** PR #236 pozostaje draft, prywatne raporty/markery zachować. Kandydaci diagnostyczni przyszłego R13 FRA: faule P15 i rożne NB5, z powyższymi ograniczeniami i referencjami; bez kolejnego SHADOW adaptera teraz, bez zmiany produkcji i bez nowych provider calls. R13 ESP nadal BLOCKED_NO_COMPLETE_WINDOWS, bez ponawiania preflight bez nowych danych.

**Następny sekwencyjny etap – Serie A (ITA), offline:** wcześniejszy snapshot raportu 16.12 wskazywał 1095/1140 obserwacji (335/380,380/380,380/380), 45 brakujących obserwacji w 23/24; zweryfikować rzeczywiste indeksy i pokrycie per pole/okno, przyczynę i skutki luk dla dokładnych poprzedników (nie zastępować starszymi, brak != 0); skontrolować terminy rozgrywek, mecze niedokończone i okresy A7, wcześniejsze eksperymenty P2/A7/Core5/V3-R/Step17/R05 i duplikację. Jeśli nie ma równoważnego badania, użyć wspólnego modułu `src/kb3_rolling_count_comparison.py` z #236 (draft, nie merge; reużyć przypięte źródło w nowej gałęzi badawczej, nie kopiować mnożąc implementacje). Odrębny TRAIN ITA, 23/24 warmup, 24/25 TRAIN, VIII–XII25 VAL, I–V26 retro HOLDOUT, cutoff −2 h, +3 h poprzednik ściśle przed cutoffem, A7 evidence dla celu/poprzednika, 9 wariantów i wspólna próba per pole, min 100/50/50 i 8 tyg. VAL/HOLD, progi jak #233/#235/#236, LL/Brier/ECE i sparowane tygodniowe CI. Wyłączyć rynki niekwalifikujące się; raport pokrycia i wcześniejszego użycia meczów. Draft research-only, syntetyczny CI i preflight offline bez realnego fit/oceny przed odbiorem, zero nowych wywołań providerów, bez produkcji, bez naruszania ENG TEST, gate, A8/A9, TOP. Później wspólny plan R13 pokrycia źródeł i budżetu; osobna zgoda przed ewentualną kolekcją.


### Serie A R05/R11 — odbiór draftu #237 przed lokalnym preflight, 18.12.2026

[Draft PR #237](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/237) open, base `092589e82c8bedf75f1ad148b2eca8224e124fad`, head `5648f0613c4b485a28fe6a11e8093405f6be750a`, branch `research/serie-a-r05-r11-counts`. Sześć plików wyłącznie badawczych, dokumentacji i syntetycznego CI. [CI #50331320301](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/50331320301) completed/success; Codex zgłasza 114 testów offline (11 nowych), nie uruchomiono ponownie przez asystenta. Odczytano protokół, kod, testy; potwierdzono identyczny blob modułu `src/kb3_rolling_count_comparison.py` z #236, `26b0515b9dfb4ad2c477a117a73bd3601d7e0fed`. A7 statyczne, Core5, V3-R i Step17 nie stanowią równoważnego porównania count 5/10/15 ITA; nie ponawiano ich fitu.

Audyt Codexa: pełny indeks 1140 (20 klubów i 380 skierowanych par na sezon), 1095 obserwacji, wszystkie 45 braków w kolejkach 1–5 2023/24; brakujące obserwacje unieważniają okna 47/48/47 na etapie rozgrzewki (obserwowane cele poza kwarantanną z dostateczną liczbą poprzedników) i 0/0/0 w pozostałych fazach. Dwa zawieszone/wznowione mecze w kwarantannie jako cele i poprzednicy, zachowana pozycja w indeksie. W każdym z czterech pól górne granice last5/10/15 po kwarantannie: 355/324/293 TRAIN, 156/146/137 VALIDATION, 214/214/214 HOLDOUT, przed A7. Wszystkie 214 potencjalnych HOLDOUT w V3-R VALIDATION. Żółte 857 par surowych, 856 po kwarantannie, 19 konfliktów recheck; czerwone komplet jak cztery pola count, obie kategorie zablokowane semantycznie. 983 wpisy xG VERIFIED i 112 rozbieżności, brak zegara publikacji, tylko audyt. Cloud BLOCKED_A7_PERIOD_EVIDENCE_MISSING to oczekiwana blokada. Protokół jak #236, osobny TRAIN ITA, 9 wariantów per pole, cutoff −2 h, +3 h poprzednik ściśle przed cutoffem; ITA konserwatywnie odrzuca okno, jeśli którykolwiek z dokładnych poprzedników jest niedojrzały, nie zastępuje go starszym. Minimum 100/50/50 i po 8 tygodni oceny, LL/Brier/ECE i sparowane tygodniowe CI, bez kalibracji, bez PIT i niezależnego testu.

**Odbiór wyłącznie na lokalny preflight** — nie uruchamiać faktycznego benchmarku. Odrębny checkout `~/kb3-serie-a-counts` dokładnego head; ponownie użyć istniejącego badawczego Pythona `~/KB3/private/laliga-venv-128/bin/python`, 11 testów syntetycznych, tej samej prywatnej pary A7 oraz SQLite `~/KB3/private/laliga-counts-source-v1.sqlite` read-only po sprawdzeniu SHA `57e56e854adc16414ad1e01643619fa9357f11f78ab24b9e37f916b4a2ad5c1d`. Recheck SHA i pozostałe wejścia weryfikuje preflight. Nie kopiować ponownie 203 MB archiwum. Nowy katalog `~/KB3/private/serie-a-r05-r11-v1`; odczytać status, SHA, candidate_fields i blocked_fields, common n/tygodnie/role A7 per faza. Brak rzeczywistego treningu i scoringu do odbioru manifestu; nie kasować markerów, nie publikować A7. Zero nowych provider calls, produkcja, A8/A9, TOP, GATE16/17 i ENG TEST bez zmian. R13 ESP nadal wstrzymany.


### Serie A R05/R11 — lokalny preflight i odbiór manifestu, 18.12.2026 17:15 CET

Zrzut OPPO potwierdza checkout `~/kb3-serie-a-counts` head `5648f0613c4b485a28fe6a11e8093405f6be750a`, reuse SQLite La Liga (SHA DOBRZE), 11/11 testów syntetycznych PASS (0.338 s); wypisy READY_FOR_REVIEW z innym SHA i COMPLETE_RESEARCH_ONLY podczas testów to symulacje, nie wynik rzeczywistego benchmarku. Następnie rzeczywisty preflight z prywatną parą A7: **READY_FOR_REVIEW**, SHA `2d2d2e88591a7f2b38b430a12f6ac67e10120f195e82225531646b7b4c2c5124`. Dopuszczone cztery pola fouls/corners/total_shots/ShotsOnTarget, oba typy kartek nadal zablokowane CARD_DEFINITION_AND_PERIOD_PENDING. W każdym dopuszczonym polu identyczne liczebności:

| Faza | N wspólne per pole | Tygodnie UTC | Role A7 |
|---|---:|---:|---|
| TRAIN | 293 | 37 | RETRO_TRAIN 293 |
| VALIDATION | 137 | 17 | RETRO_TRAIN 69, RETRO_VALIDATION 68 |
| HOLDOUT | 214 | 20 | RETRO_EVALUATION 110, RETRO_VALIDATION 104 |

Minima spełnione, A7 nie zmniejszył górnych granic próby po kwarantannie. Wszystkie 214 HOLDOUT były już w A7 i V3-R — retrospektywa, nie niezależny test/PIT. Zgoda badawcza na jednorazowy lokalny benchmark na tym samym dokładnym head, SQLite i parze A7, katalog `~/KB3/private/serie-a-r05-r11-v1`, z zatwierdzonym SHA manifestu powyżej, pod warunkiem braku markerów i zmian śledzonych. Nie usuwać markerów, nie ponawiać fit/oceny. Po COMPLETE_RESEARCH_ONLY odczytać istniejący benchmark.json i nominacje wg VALIDATION, metryki LL/Brier/ECE i sparowane tygodniowe CI; nie promować automatycznie. Zero nowych provider calls, produkcja, A8/A9, TOP, gate i ENG TEST bez zmian. Na moment odbioru rzeczywisty benchmark oczekuje.


### Serie A R05/R11 — wykonanie benchmarku offline zakończone, 18.12.2026

Właściciel potwierdził komunikat Complete po poleceniu jednorazowego benchmarku na head #237 `5648f0613c4b485a28fe6a11e8093405f6be750a`, z zatwierdzonym SHA preflight `2d2d2e88591a7f2b38b430a12f6ac67e10120f195e82225531646b7b4c2c5124`. Zrzut OPPO z 17:23 CET dodatkowo potwierdza rzeczywiste `COMPLETE_RESEARCH_ONLY` po poleceniu benchmarku, zatwierdzonym SHA i powrót do promptu; bez bezpośredniego odczytu prywatnego JSON w tym odbiorze. Raport oczekiwany w `~/KB3/private/serie-a-r05-r11-v1/benchmark.json`; cztery dopuszczone pola, 293/137/214 TRAIN/VALIDATION/HOLDOUT per pole. Zachować marker benchmark.started i preflight.json, nie ponawiać dopasowania ani oceny. Następny krok: wyłącznie odczyt raportu (n, LL/Brier/ECE wszystkich wariantów, zamrożona nominacja rolling na VALIDATION, HOLDOUT CI wobec empirical TRAIN, statycznej rodziny i poprzedniego okna; także porównanie opisowe ESP/GER/FRA). Brak odczytu metryk oznacza brak podstaw do wniosków o przewadze. Wszystkie 214 HOLDOUT użyto wcześniej w A7 i V3-R, brak niezależnego PIT. Bez nowych zapytań do dostawców i bez zmian produkcyjnych.


### Serie A R05/R11 — odbiór wyników i zamknięcie retrospektywy count, 18.12.2026 17:25 CET

Dwa zrzuty OPPO potwierdzają COMPLETE_RESEARCH_ONLY i read-only odczyt `~/KB3/private/serie-a-r05-r11-v1/benchmark.json` na head #237 `5648f0613c4b485a28fe6a11e8093405f6be750a`. Każde z czterech pól: TRAIN 293, VALIDATION 137 (17 tyg.), HOLDOUT 214 (20 tyg.); wspólna próba per pole, nie 856 niezależnych meczów. Agregaty spisane ze zrzutów, bez bezpośredniego odczytu całego JSON; tym razem wydruk zawiera tylko LL dla VALIDATION, w HOLDOUT LL/Brier/ECE. Progi i oznaczenia jak #236: P = Poisson, NB = Negative Binomial, 5/10/15 = last5, last5+10, last5+10+15. Brak kalibracji, kartki wyłączone.

| Pole | Wariant | VALIDATION LL | HOLDOUT LL/Brier/ECE |
|---|---|---|---|
| Celne | Emp | .6902 | .6849/.4918/.0129 |
| Celne | NB | .6969 | .6868/.4936/.0331 |
| Celne | NB10 | .7071 | .6889/.4953/.0307 |
| Celne | NB15 | .7059 | .6865/.4933/.0265 |
| Celne | NB5 | .7104 | .6961/.5018/.0417 |
| Celne | P | .6970 | .6869/.4937/.0333 |
| Celne | P10 | .7079 | .6893/.4957/.0306 |
| Celne | P15 | .7066 | .6868/.4936/.0263 |
| Celne | P5 | .7115 | .6970/.5025/.0440 |
| Rożne | Emp | .6835 | .6808/.4876/.0799 |
| Rożne | NB | .6805 | .6766/.4835/.0659 |
| Rożne | NB10 | .6911 | .6704/.4776/.0466 |
| Rożne | NB15 | .6860 | .6678/.4751/.0445 |
| Rożne | NB5 | .6956 | .6734/.4804/.0349 |
| Rożne | P | .6819 | .6787/.4856/.0732 |
| Rożne | P10 | .6944 | .6715/.4787/.0542 |
| Rożne | P15 | .6883 | .6685/.4758/.0518 |
| Rożne | P5 | .6996 | .6753/.4823/.0377 |
| Faule | Emp | .6731 | .7019/.5087/.0836 |
| Faule | NB | .6702 | .7037/.5105/.0889 |
| Faule | NB10 | .5931 | .6775/.4846/.0952 |
| Faule | NB15 | .5917 | .6760/.4833/.0987 |
| Faule | NB5 | .6011 | .6811/.4882/.0661 |
| Faule | P | .6627 | .7094/.5162/.1036 |
| Faule | P10 | .5786 | .6800/.4872/.0825 |
| Faule | P15 | .5768 | .6788/.4862/.0904 |
| Faule | P5 | .5878 | .6839/.4909/.0773 |
| Strzały | Emp | .7052 | .6858/.4927/.0048 |
| Strzały | NB | .7070 | .6857/.4926/.0005 |
| Strzały | NB10 | .7011 | .6772/.4840/.0316 |
| Strzały | NB15 | .6996 | .6763/.4831/.0372 |
| Strzały | NB5 | .7021 | .6847/.4916/.0248 |
| Strzały | P | .7072 | .6858/.4926/.0010 |
| Strzały | P10 | .7014 | .6775/.4843/.0364 |
| Strzały | P15 | .6997 | .6764/.4832/.0408 |
| Strzały | P5 | .7026 | .6859/.4927/.0271 |

Nominacje rolling utrwalone przez kod na VALIDATION spośród 6 rolling, nie wszystkich 9 wariantów. Eksploracyjne sparowane tygodniowe 95% CI (600 resampli, bez korekty wielokrotnych porównań, candidate minus reference):

| Pole / rolling | LL vs Emp | Brier vs Emp | LL vs statyczna ta sama rodzina | Brier vs statyczna | LL vs poprzednie okno | Brier vs poprzednie okno |
|---|---|---|---|---|---|---|
| Celne NB15 | [-.01791,.02119] | [-.01690,.02030] | [-.01454,.01446] | [-.01418,.01373] | [-.00632,.00213] | [-.00571,.00222] |
| Rożne NB15 | [-.02843,.00654] | [-.02755,.00618] | [-.02261,.00788] | [-.02173,.00779] | [-.00549,.00051] | [-.00538,.00051] |
| Faule P15 | [-.04298,-.00518] | [-.04181,-.00516] | [-.05065,-.01203] | [-.04958,-.01211] | [-.00517,.00323] | [-.00480,.00318] |
| Strzały NB15 | [-.02533,.00767] | [-.02512,.00743] | [-.02608,.00821] | [-.02579,.00805] | [-.00387,.00194] | [-.00381,.00183] |

**Wniosek ITA:** faule P15 LL .6788 vs Emp .7019 (~3.29% niższy LL), B .4862 vs .5087; oba CI poniżej 0 vs Emp oraz statyczny P. P15 miał też najlepszy LL na VALIDATION spośród wszystkich wariantów (.5768), ale na HOLDOUT punktowo NB15 .6760 był lepszy; nie zmieniać nominacji. Oba CI P15 vs P10 zawierają 0; ECE P15 .0904 vs Emp .0836 (gorsze) i P .1036 (lepsze). Rożne NB15 LL .6678 vs .6808 (~1.91%), B .4751 vs .4876, ECE .0445 vs .0799, ale wszystkie CI zawierają 0 i statyczne warianty lepsze na VALIDATION. Strzały NB15 LL .6763 vs .6858 (~1.39%), B .4831 vs .4927, ECE .0372 vs .0048; wszystkie CI zawierają 0. Celne NB15 LL .6865 vs .6849 (~.23% pogorszenia), B .4933 vs .4918, ECE .0265 vs .0129, wszystkie CI zawierają 0. Kartki zablokowane. Brak automatycznej zmiany modelu.

Porównanie opisowe czterech lig PitchAPI: faule rolling wykazały ujemne CI obu strat względem empirical i własnej statycznej rodziny w ESP (P15, 5.15%), GER (NB15, 9.39%), FRA (P15, 6.56%) i ITA (P15, 3.29%). W żadnej z czterech nie wykazano jednoznacznej przewagi nominowanego last15 w faulach nad last10 dla obu strat. Strzały ogółem ujemne CI vs Emp w ESP/GER, FRA/ITA tylko punktowa poprawa; celne jedynie ESP, rożne jedynie FRA. R11f POL oddzielne źródło/protokół, strzały P calibrated ~1.31% niższy LL. Nie porównywać tych odsetków jako trafność, ROI ani sparowanych między ligami efektów. Wszystkie 214 HOLDOUT ITA w A7 i V3-R, brak formalnego PIT i kompatybilności bukmacherów.

**Serie A count: retrospektywa ZAKOŃCZONA, wdrożenie NO-GO.** PR #237 pozostaje draft, prywatne raporty/markery zachować. Kandydat diagnostyczny przyszłego R13 ITA: faule P15, z ograniczeniami i referencjami; bez kolejnego SHADOW adaptera teraz, bez zmiany produkcji i bez nowych provider calls. R13 ESP nadal BLOCKED_NO_COMPLETE_WINDOWS, bez ponawiania preflight bez nowych danych.

**Następny sekwencyjny etap – Premier League (ENG), najpierw wyłącznie inwentaryzacja i audyt kwalifikacji historycznej:** ostatnia liga pierwszej grupy backlogu. ENG nie występował w raporcie rolling 16.12 i chroniony ENG TEST (w tym 2026/27) pozostaje całkowicie nietknięty. Przeczytać rejestr formalny, istniejące manifesty i raporty, A7/P2, Core5, V3-R, Step17, R05/R06 oraz granice GATE16/17 i formalnego TEST. Wyłącznie ze zweryfikowanych archiwów odrębnych od chronionej próby ustalić dostępność PitchAPI dla 23/24–25/26 lub innego wcześniej dozwolonego okresu; nie odczytywać, kopiować, trenować na, ani oceniać chronionych rekordów TEST (również pośrednio przez cechy, kalibrację, selekcję, agregaty); nie łagodzić guardów. Nie zakładać kompletności ENG ani potrzeby nowych GET. Jeżeli w istniejących danych jest jednoznaczna, odrębna kwalifikowana próba i nie wykonano równoważnego badania, przygotować research-only propozycję protokołu porównywalną z #236/#237, osobny TRAIN ENG i jawny retrospektywny status, listę okresów/źródeł oraz dowód rozłączności bez dostępu do chronionego TEST; najpierw odbiór tej propozycji, bez realnego fit/oceny. Jeśli brak/niepewność, zwrócić dokładną blokadę i plan danych/budżetu (bez pobierania) zamiast wymuszać benchmark. Po odbiorze ENG priorytet wspólnego planu R13: inwentaryzacja rzeczywistej kompletności rolling w obecnym cache dla kandydatów wszystkich lig, deduplikacja brakujących poprzedników/rozliczeń, koszt, źródło/okres i dostępność przed cutoffem; odrębna zgoda przed ewentualnymi GET i aktywacją. Żadnych zmian produkcji, A8/A9, TOP, gate, 15/29.


### Premier League — odbiór podsumowania audytu, blokada benchmarku i następny krok, 18.12.2026

Właściciel przekazał końcowe podsumowanie Codexa. Raport i aktualizacja rejestru znajdują się lokalnie, na bazie `2ebb00e9a269754531868f2a4381f675c2b0aed7`; w chwili odczytu GitHub main nadal zawierał poprzedni wpis, ostatni PR #237, więc nie odczytano pełnego raportu ani jego kodu/snapshotu. Wg podsumowania nie znaleziono równoważnego ENG count last5/10/15; odrębne archiwa potwierdzają 1140 spotkań 23/24–25/26. Dwa niezależne przeliczenia Codexa dały górne granice z terminarza:

| Faza | last5 | last10 | last15 |
|---|---:|---:|---:|
| TRAIN | 366 | 353 | 338 |
| VALIDATION | 176 | 166 | 156 |
| Retrospektywny HOLDOUT | 194 | 194 | 194 |

Żadne okno nie uzyskało kwalifikacji count (brak potwierdzonego kompletu obu stron 90 min dla fauli, rożnych, strzałów ogółem i celnych). Nie jest to dowód, że nie istnieją dane w innych prywatnych kopiach lub u dostawcy. Wg raportu do zweryfikowania wspólnej próby potrzeba 911 unikatowych pakietów celów/poprzedników. Odzysk z istniejącej kopii: szacunek 3–6 h audytu, 0 nowych wywołań dostawców. Jeśli cache rzeczywiście pusty: szacunkowo 911 odczytów stats dla tej próby (lub 1140 dla wszystkich trzech sezonów), plus do 4 odczytów indeksu; bez kosztu prób kontrolnych/ponowień/innych endpointów i bez dowodu pokrycia/semantyki/warunków danego dostawcy. Nie jest to zatwierdzony budżet ani liczba konieczna w rzeczywistości. Limitu Soccer Data nie przenosić automatycznie na PitchAPI. Chroniony ENG TEST wg Codexa nieodczytany; zero zapytań do dostawców, fitu i zmian produkcji.

**ENG: audyt wstępnie odebrany z podsumowania, benchmark BLOCKED (brak potwierdzonych statystyk), wdrożenie NO-GO.** Nie uruchamiać hurtowej kolekcji ani treningu; najpierw Codex ma zachować raport lokalny i wystawić do odbioru dokumentację na aktualnym main w draft PR (nie nadpisywać żywego rejestru). Zawęzić ewentualny odzysk lokalny do metadanych/manifestów istniejących prywatnych kopii, ze ścisłą allowlistą archiwów odrębnych od chronionego TEST i potwierdzonymi SHA/zakresem; żadnego otwierania nieznanego zbioru, kopiowania/odczytu chronionych rekordów, mieszania dostawców, publikowania raw ani nowych wywołań. Jeśli kwalifikowana kopia ENG nie zostanie wykazana, odłożyć ENG z blokadą; przed ewentualnym uzupełnianiem danych osobny plan dostawcy, warunków, pokrycia, deduplikacji, aktualnego quota/budżetu i wyraźna zgoda właściciela.

**Priorytet po odbiorze audytu ENG: wspólny offline plan R13 dla dotychczasowych kandydatów**, zamiast rozszerzania kolejnych retrospektyw. Zachować nominacje i poprzednie protokoły. POL R11f strzały ogółem P calibrated (Soccer Data); ESP P15 faule/strzały ogółem/celne; GER NB15 faule i P15 strzały ogółem; FRA P15 faule i NB5 rożne; ITA P15 faule (wszystkie pozostałe PitchAPI). R13 ESP #234 pozostaje BLOCKED_NO_COMPLETE_WINDOWS, 38 stats IDs / 760 indexed fixtures i 9 badanych celów bez pełnych okien; nie ponawiać niezmienionego preflight. Reużyć istniejący R13, A8/A9, cache, receipt/freeze/settlement i blokady, nie powielać adapterów ani nie zmieniać champion. Na początek tylko wspólna mapa pokrycia rzeczywistego rolling i źródłowo jednolitych, przyszłych celów, brakujących unikatowych poprzedników/rozliczeń, dowodów okresu i faktycznych zegarów przed cutoffem; osobne szacunki kosztu odczytu z cache, kontrolowanych nowych wywołań i bieżącego utrzymania per dostawca. Prognoz nie rekonstruować wstecz jako prospektywnych. Wspólny protokół przyszłej oceny z zamrożonymi parametrami i referencjami, minimalną próbą/tygodniami, brakiem strojenia po wyniku i auto-promocji, zachować formalne gate i chroniony TEST. Wyłącznie plan/diagnostyka offline, ewentualny draft i syntetyczne testy; bez rzeczywistego fitu, freeze nowych prognoz, aktywacji SHADOW, GET i zmian produkcji przed odrębnym odbiorem. 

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
- Testy offline wyłącznie syntetyczne: budżety per UTC/day/min, stop 401/403/429, retry niezbędny z limitem i bez pętli, przerwanie/wznowienie, dwa procesy, brak podwójnego pobrania/rejestru, pagination, null vs zero, typ home/away/period, uszkodzony JSON, zgodność i brak identyfikatora, brak leaków klucza i chronionych danych. Dostarczyć raport offline PASS, PR bez automatycznego merge/uruchamiania provider calls, krótkie polecenie UserLAnd `plan` i proponowane `collect` do późniejszego odbioru. Bez zmian działających modeli, A8/A9, writera, workflow, gate, kluczy i produkcji. **Nie wykonano jeszcze R11d.**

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
