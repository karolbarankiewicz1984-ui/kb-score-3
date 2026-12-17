# R11d — automatyczny odbiór brakujących statystyk

Dotyczy wyłącznie zaakceptowanego archiwum OPPO/UserLAnd po odbiorze
dwóch prób z 17.12.2026: 612 meczów na stronach list, 21 prób kolektora
ACCEPTED, 597 brakujących stats w POL 2023/24–2024/25, pusta kwarantanna.
Nie uruchamia details/lineups/shotmap ani faz produkcyjnych.

Bez argumentów polecenie jest offline (plan). Właściciel może zatwierdzić
**jedną kampanię** obejmującą 597 brakujących odpowiedzi stats i maks.
650 wywołań łącznie z zapytaniami sprawdzającymi saldo:

```sh
python3 -m scripts.kb3_soccer_data_autorun --execute --approve-stats 597 --approve-calls 650
```

Ten wariant zastępuje osobne ręczne akceptacje kolejnych paczek jedną
jawną, ograniczoną zgodą właściciela. Nie zmienia zasad dla pierwotnego
`collect`. Wymaga prywatnego użycia danych i wyłącznego użycia konta
w trakcie kampanii. Każda paczka ma oddzielne lokalne pokwitowanie
akceptacji z limitem do 20 prób. Pierwszy i drugi pilot już odebrano.
Nie tworzy nowego klucza.

W typowym przypadku nastąpi 597 GET stats + 30 GET nagłówków, razem 627.
Po każdej paczce automat odczekuje co najmniej 61 sekund od ostatniego
potwierdzonego wywołania. Nie zakłada stałych okien minutowych. Kontroluje
limit 30 w ruchomej minucie oraz 800/dobę z uwzględnieniem salda konta,
ograniczenie 650 wszystkich prób kampanii oraz oddzielny pułap 597 stats.
Rezerwuje i zapisuje też same próby odczytu salda. Przy wyczerpaniu
budżetu, nieznanych nagłówkach, odrzuconych danych, błędzie HTTP lub
niepotwierdzonej próbie zatrzymuje się zamiast automatycznie ponawiać.
Na czystej granicy okna minutowego może pobrać świeże saldo, jeśli
poprzednie próby są potwierdzone i nie ma kwarantanny.

Czyste przerwanie między zapisami można wznowić tym samym poleceniem; nie
powtarza zaakceptowanych pozycji i nie resetuje budżetu. Przerwanie w
trakcie niezakończonego GET wymaga odrębnego przeglądu, nie wolno
usuwać wpisów ani ponawiać bez uzgodnienia. Zachować katalog
`~/KB3/private/soccer-data/` i pliki akceptacji. W czasie pracy telefon
powinien być zasilany; Android może zakończyć proces nawet w tmux.

Zakończona faza stats oznacza zapis odpowiedzi dostawcy, nie pełną
kompletność poszczególnych pól ani pozytywny wynik porównania źródeł.
Dane nadal RETROSPECTIVE_RESEARCH, a nie formalny zbiór point-in-time.
Po kolekcji zaplanować kontrolę braków i definicji, bez integracji
produkcyjnej lub treningu z niezweryfikowanymi danymi.

## Testy offline

7 testów kampanii: komplet 597 stats i 30 probe (627 wywołań
syntetycznych), czyste wznowienie, brak duplikatów, ponowne uruchomienie
po ukończeniu bez GET, 429, przerwana próba nagłówków, brak nagłówków,
lokalne limity doby i kampanii, polecenie offline/bez zgody.
Ponadto 30 dotychczasowych testów kolektora PASS w izolowanym środowisku
(bez jednego testu compare zależnego od pozostałych modułów repo).
Zero rzeczywistych wywołań API podczas implementacji.

## Odbiór określonej próby z nieznanym resetem minutowym (17.12.2026)

Na rzeczywistym OPPO po 7 paczkach (140 zaakceptowanych stats, 457
brakujących) zatrzymał się probe 8: HTTP 200, UNKNOWN_MINUTE_RESET,
quota=NULL. Nie wiadomo, czy reset był za daleko, czy już minął;
w poprzedniej wersji surowych wartości nagłówków nie zapisywano.
Nie zmieniono walidacji nagłówków ani budżetów.

Właściciel może raz jawnie rozliczyć tę konkretną ukończoną próbę, po
minimum 61 s od jej odpowiedzi, używając dotychczasowej zgody:

```sh
python3 -m scripts.kb3_soccer_data_autorun --execute --approve-stats 597 --approve-calls 650 --review-probe 8
```

Stara rezerwacja i wynik są nadal niezmienne i liczone do 650.
Powstaje oddzielny, niezmienny wpis przeglądu, nie pokwitowanie
zaakceptowanego salda. Następna paczka wymaga nowego rzeczywistego
prawidłowego salda. Po korekcie nowe probe zapisują wyłącznie sześć
dozwolonych wartości nagłówków limitu (liczby albo stały kod
MISSING/DUPLICATE/INVALID); przy błędzie też wypisują ten bezpieczny
raport. Nie odblokowuje to 401/403/429, błędu transportu,
niezakończonego probe ani nieudanej próby stats. Nie wolno zgadywać
salda, kasować historii ani ręcznie nadpisywać statusu.

Testy po korekcie: 12 testów kampanii, w tym pełna symulacja zatrzymania
na probe 8 po 140 stats, rozliczenie po odczekaniu, dokończenie wszystkich
597 stats w 628 wywołaniach z uwzględnieniem nieudanego probe,
brak ponownego pobrania, migracja starej lokalnej bazy bez tabel
diagnostycznych, odmowa rozliczenia nieodpowiedniego probe i
uwzględnienie nieudanej próby w limicie dobowym.

## Statystyki niedostępne a nieznany mecz (17.12.2026)

Dokumentacja dostawcy:
[stats](https://soccer-data.co/docs/reference/matches/stats) oraz
[errors](https://soccer-data.co/docs/concepts/errors). HTTP 404 może
oznaczać `STATS_NOT_AVAILABLE` lub `NOT_FOUND`; sam status nie jest
dowodem braku. W starej wersji zapisano wyłącznie status i hash ciała,
nie kod błędu. Katalog 23/24 deklaruje 305/306 team_stats, 24/25 306/306.

Aby jawnie sprawdzić jeden ostatni niejednoznaczny 404 z już
zaakceptowanej listy, po co najmniej 61 s od jego odpowiedzi:

```sh
python3 -m scripts.kb3_soccer_data_autorun --execute --approve-stats 597 --approve-calls 650 --review-latest-stats-404
```

Wymaga dokładnie jednego nierozliczonego HTTP_404 dla ostatniej próby
i następnego brakującego endpointu stats. Nowe saldo i jedno ponowienie
są liczone do niezmienionego budżetu; stara rezerwacja pozostaje.
Przy HTTP 200 normalnie waliduje i zapisuje odpowiedź. Przy wyraźnym
`error.code=STATS_NOT_AVAILABLE`, status_code=404, poprawnym saldzie,
zweryfikowanym historycznym meczu i zgodności z deklarowanym deficytem
sezonu zapisuje osobne niezmienne pokwitowanie braku w `unavailable_stats`.
Nie tworzy checkpointu stats, wartości zerowych ani danych treningowych.
Raport pokazuje oddzielnie `stats_unavailable`, `remaining_stats`,
`stats_downloaded`; stare 404 wraz z retry są liczone do limitu.
`NOT_FOUND`, niezgodność z pokryciem, inny błąd lub brak potwierdzonego
ponowienia wstrzymuje kampanię. Nie usuwaj żadnych wpisów.

Testy po korekcie: 15 testów automatu (w tym odtworzenie probe 8,
140 stats, stare 404, jawne potwierdzenie jednego braku i dokończenie
pozostałych pozycji; 631 syntetycznych GET, nie 597 pełnych rekordów),
plus 30 dotychczasowych testów collect. Bez rzeczywistych GET.

## Odłożenie dwukrotnie sprawdzonego NOT_FOUND (17.12.2026)

Na OPPO kampania wznowiła się do 157 nowych stats, 440 do rozstrzygnięcia,
167 prób kampanii. Jedyny jawny recheck starego 404 zakończył się
`HTTP_404_NOT_FOUND`, nie `STATS_NOT_AVAILABLE`. To brak rozstrzygnięcia
dostępności tego meczu (nie dowód trwałego braku). Oba żądania pozostają
w księdze i w budżecie. Nie wykonywać kolejnej próby w ciemno.

Właściciel może jawnie odłożyć ten konkretny mecz do późniejszego audytu
i kontynuować pozostałe 439:

```sh
python3 -m scripts.kb3_soccer_data_autorun --execute --approve-stats 597 --approve-calls 650 --defer-latest-stats-not-found
```

Wymaga dokładnie dwóch nierozstrzygniętych prób dla tego samego kolejnego
meczu (pierwsza HTTP_404, druga HTTP_404_NOT_FOUND), odrębnego wpisu
jawnego przeglądu pierwszej próby, znanej listy historycznej, braku
checkpointu i co najmniej 61 s od drugiej odpowiedzi. Nie uruchamia
trzeciego GET tego meczu; zapisuje osobny niezmienny marker
`deferred_stats`, odrębny od potwierdzonego `unavailable_stats`.
Pozostałe pozycje są pobierane normalnie w tym samym budżecie. Raport
pokazuje `stats_deferred` i `remaining_including_deferred`; zero
pozycji dostępnych do pobrania przy odłożonym meczu kończy się
`PHASE_COMPLETE_WITH_DEFERRED_STATS`, nie pełnym odbiorem. Details i
lineups pozostają zablokowane do odrębnego rozstrzygnięcia tego przypadku.
Następny etap: porównać listę i identyfikator z detail/katalogiem lub
uzyskać potwierdzenie dostawcy; nie generować fikcyjnych danych.

Test odwzorowuje 140 stats + probe 8, 17 stats + pierwszy 404, jawny
recheck NOT_FOUND i odłożenie przed pobraniem reszty. 596 nowych stats,
jeden nierozstrzygnięty odłożony mecz, 630 symulowanych GET, brak
trzeciego żądania tej pozycji i brak checkpointu dla niej. Odmowa
odłożenia pojedynczego niezweryfikowanego NOT_FOUND. 17 testów automatu
oraz 30 dotychczasowych testów collect wykonanych offline.

## Dowód zaokrąglania czasu resetu minutowego (17.12.2026)

OPPO: probe 17, HTTP 200, UNKNOWN_MINUTE_RESET. Obserwacja
`2026-12-17T05:27:53.782788Z` (1797485273.782788), integer reset
1797485334 (05:28:54Z), czyli **60.217212 s** po obserwacji.
Daily quota 680/1000, minute 59/60, zatem nie jest to wyczerpanie salda.
Wartość jest zgodna z możliwym zaokrągleniem całkowitych sekund resetu;
nie zakładamy konkretnego algorytmu dostawcy.

Walidacja minutowa dopuszcza teraz tylko
`observed < reset <= ceil(observed + 60)`, zachowując oryginalną liczbę
reset. Odrzuca przeterminowane, większe i nieznane wartości. Dzienny
reset, limity, rezerwacje prób, brak inferencji stałych okien,
odstępy i budżet kampanii pozostają bez zmian. Nowa walidacja nie
zmienia poprzedniej nieudanej próby 17 w zaakceptowane saldo;
właściciel może raz jawnie ją rozliczyć i pobrać świeże nagłówki:

```sh
python3 -m scripts.kb3_soccer_data_autorun --execute --approve-stats 597 --approve-calls 650 --review-probe 17
```

W chwili przerwania 277 nowych stats, jedna odłożona pozycja,
319 pozostałych aktywnych, 295 prób kampanii przed probe 17 (296 z
probe 17), nie resetować budżetu. Test jednostkowy odtwarza rzeczywiste
nagłówki i odrzuca sąsiednią niedopuszczalną sekundę, przeterminowany
reset i niepoprawny dzienny reset. Symulacja kampanii zachowuje
odłożony mecz i rozlicza próbę 17 bez ponownego pobierania checkpointów.
