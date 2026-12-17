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
