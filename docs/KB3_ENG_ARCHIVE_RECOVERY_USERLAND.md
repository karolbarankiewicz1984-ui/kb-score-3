# Premier League — odzysk historycznych statystyk w UserLAnd

Baza decyzji to main `a2491d4ad631084daf6bbb5df0a68bd1bf4a282c`. [Rejestr KB3 i odbiór audytu ENG](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md)

## Ustalenia zakończonego audytu

Przyjęto liczby z odbioru zapisanego w rejestrze. Pełnego pierwotnego raportu lokalnego ani jego manifestu 911 pakietów nie było w udostępnionym checkoutcie. Poniższe wyniki przeniesiono z rejestru bez przeliczania terminarza.

| Faza | Górna granica last5 | last10 | last15 |
|---|---:|---:|---:|
| TRAIN ENG | 366 | 353 | 338 |
| VALIDATION | 176 | 166 | 156 |
| Retrospektywny HOLDOUT | 194 | 194 | 194 |

- Trzy historyczne sezony zawierają 1140 spotkań. Audyt wskazał 911 unikatowych pakietów celów i poprzedników dla wspólnej próby. To rozmiar do sprawdzenia na dokładnej liście kluczy z audytu.
- Żadne okno nie było kwalifikowane na wspólnych faulach, rożnych, strzałach ogółem i celnych obu drużyn w 90 min. Odzysk z istniejącej kopii oszacowano na 3–6 h pracy i 0 wywołań dostawców.
- ENG pozostaje **BLOCKED** przed benchmarkiem. Jeśli diagnostyka wykaże kandydata, następny krok to osobny preflight wyłącznie w dozwolonym archiwum. Potwierdzi integralność pakietów, zgodność definicji, dojrzałość obserwacji i pokrycie wspólnych okien. Wspólny R13 czeka na odbiór ENG.

## Diagnostyka offline na telefonie

Z osobnego checkoutu tego draftu, na OPPO/UserLAnd:

```sh
python3 -m scripts.kb3_eng_archive_plan --allowlist-sha256 "${KB3_ENG_ALLOWLIST_SHA256:?wstaw SHA-256 z odbioru manifestu}"
```

Skrypt używa tylko biblioteki standardowej. Domyślna ścieżka to `~/KB3/private/eng-archive-metadata`. `--root /ścieżka/absolutna` pozwala wskazać inny prywatny katalog metadanych. Bez odebranego manifestu skrypt zwraca blokadę przed otwarciem pliku. Domyślny raport pokazuje agregaty osobno dla każdego źródła i sezonu. `--show-gaps` daje lokalny spis kluczy brakujących pakietów oraz ewentualne identyfikatory kandydatów do pilota. Wynik opcji z kluczami zostaje na telefonie.

**Przyjęcie wejść.** Skorzystaj z gotowego katalogu lub manifestu prywatnych kopii i kluczy zachowanych po audycie. Przed wskazaniem plików potwierdź używając samych metadanych pochodzenie, uprawnienie do odczytu, daty i rozłączność kopii z chronionym ENG TEST. Zakres musi wykluczać także chronione rekordy umieszczone wewnątrz starszych kopii. Same lata, nazwa pliku i odcisk SHA nie dowodzą rozłączności. Jeżeli nie da się ustalić pochodzenia i rozłączności bez dostępu do chronionego zbioru, pomiń kopię. Dozwolone źródła metadanych to oddzielne historyczne manifesty indeksu, pokwitowań i potwierdzonych pól. Globalny katalog wyników, sam SHA stats, zbiorczy raport liczebności albo manifest zaszyfrowanej paczki bez metadanych per mecz pozwala oznaczyć kopię jako kandydat do dalszego odbioru. Brak metadanych per mecz pozostawia pakiet niepotwierdzony.

Prywatny kontrakt JSON v1:

| Plik | Pola i znaczenie |
|---|---|
| `allowlist.json` | `schema: 1`, `league: "ENG"`, `seasons: ["2023/24","2024/25","2025/26"]`, `disjoint_evidence_sha256` (SHA-256 odebranego zapisu rozłączności z TEST), `fixture_index: {file, sha256}`, `archives: [{file, sha256, provider, season}]`. Ścieżki względne wewnątrz katalogu metadanych. SHA samej allowlisty podaj z niezależnego odbioru, przed uruchomieniem. |
| Indeks | `schema: 1`, ten sam `disjoint_evidence_sha256`, `fixtures: [{id, season, required_by_audit, native_ids}]`. `id` to stały lokalny klucz meczu. `required_by_audit` to bool z dokładnej listy 911, o ile dostępna. `native_ids` jest mapą znanych i zweryfikowanych identyfikatorów, z kluczami `pitchapi` i/lub `soccer-data`. Potwierdź mapowanie po lidze, sezonie, obu drużynach i kickoff UTC, z udokumentowanymi zmianami terminarza. Próbki i luki zachowuj jawnie. |
| Metadane jednego źródła i sezonu | `schema: 1`, `provider`, `league: "ENG"`, `season`, ten sam `disjoint_evidence_sha256`, `packets: [{native_id, payload_sha256, verified_90m, both_sides_fields}]`. `verified_90m` to bool potwierdzony przed wpisem. Pole trafia do listy wyłącznie przy obecnych, poprawnych licznikach obu drużyn w danej wersji odpowiedzi. Nazwy to `fouls`, `corners`, `shots_total`, `shots_on_target`, `yellow_cards`, `red_cards`. |

W repozytorium pozostaje kontrakt, bez realnych ścieżek, identyfikatorów i pokwitowań. Skrypt nie skanuje dysku i nie otwiera plików danych. Sprawdza SHA, zakres i mapowanie tylko wymienionych plików JSON. W obrębie źródła identyczne pokwitowania liczy jednokrotnie, sprzeczne wersje wskazuje do kwarantanny, a brak 90 min pozostawia bez kwalifikacji. Cztery pola muszą pochodzić z jednej wersji pakietu. Częściowo udokumentowany indeks daje górny koszt braków, z brakującymi kluczami ujętymi liczbowo względem 911 i 1140. Wynik `CANDIDATE_FOR_READ_ONLY_PREFLIGHT` wymaga 911 pełnych pakietów jednego dostawcy według odebranych metadanych. Fizyczna weryfikacja danych i pokrycia jest kolejnym krokiem.

## Plan źródła i zakres pobrania

Jeśli PitchAPI daje dość zweryfikowanych pakietów, użyć wyłącznie PitchAPI dla tego badania. Przy brakach sprawdzić najpierw rzeczywisty plan konta, uprawnienie do wykorzystania archiwum i koszt ewentualnego uzupełnienia w tym samym źródle. Koszt PitchAPI w pustym cache to do 911 lub 1140 odczytów stats i ewentualne odczyty indeksu zależne od udokumentowanych endpointów, filtrów i istniejącego indeksu. Nie przenosić limitów Soccer Data na PitchAPI. Jeśli PitchAPI nie wystarczy, Soccer Data Pro tworzy odrębną kohortę ENG. Cache, mapy, zgody, checkpoints i raporty rozdzielić według dostawcy; żadnych uzupełnień między nimi.

Dla Soccer Data najpierw ustalić dokładne `competition_id` Premier League i trzy `season_id` w katalogu i w `GET /v1/coverage/leagues/{competition_id}`. Zatwierdzony cache katalogu może zastąpić GET. Odczyt odpowiedzi pokrycia ograniczyć do metadanych tych trzech sezonów. Wycena zakłada native match ID znane z odrębnego, dozwolonego indeksu. Dozwolone mecze kierować po dokładnym `GET /v1/matches/{match_id}` w pilocie i `GET /v1/matches/{match_id}/stats`. Strony listy rozważyć wyłącznie po udokumentowaniu, że zapytanie i odpowiedź mieszczą się w dozwolonej próbie. Jeżeli brakuje zweryfikowanego mapowania i brak gwarancji bezpiecznego filtrowania po stronie dostawcy, kolekcja pozostaje zablokowana. W przypadku pełnej, udowodnionej rozłączności całych sezonów koszt orientacyjny indeksu to 4 strony na sezon przy 100/page. Nie pobierać detali masowo, events, lineups ani shotmap w ramach tej wyceny. [R11d: schema i collector](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/228) · [R11f: kontrolowany kolektor](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/231)

**Kontrola pakietu.** Sprawdzić ukończony mecz, competition/season ID, native match ID, kickoff UTC, tożsamość obu drużyn, regulaminowy wynik oraz jawne flagi czasu dodatkowego według `regulation_score` z R11d. Dopasować identyfikatory stats do żądania i wszystkich obecnych echo pól. Brak powiązania kieruje do ręcznego odbioru; nie zgadywać po kolejności. Użyć `data.overview.<pole>.all.{home,away}` i walidacji `schema.stats` z R11d. Null pozostaje brakiem, zero liczbą, bool błędem typu; liczby całkowite nieujemne i celne ≤ ogółem po każdej stronie. W raporcie podać coverage per pole, sezon, oba zespoły i wspólny pakiet, z oddzielną liczbą konfliktów. Payload i identyfikatory lokalnie w licencjonowanym archiwum.

**Kartki zbierać do odbioru semantyki.** Przed dopuszczeniem do modelowania zapisać osobną potwierdzoną definicję dla żółtej, drugiej żółtej, bezpośredniej czerwonej i czerwonej wynikającej z drugiej żółtej. Ustalić wliczanie ławki, sztabu i zdarzeń po końcowym gwizdku, doliczony czas, korekty, przypisanie do drużyny i ewentualne liczenie punktów kartkowych. Potwierdzić dokumentacją/odpowiedzią dostawcy i przykładami z już dozwolonych źródeł z wieloma typami kar. Same klucze i zgodność pojedynczego wyniku nie zdejmują blokady. Jeśli docelowy rynek ma reguły rozliczenia, potrzebny osobny dowód ich zgodności.

## Limit kolejnych etapów

Pierwszy pilot zaplanowano dla najwyżej trzech zweryfikowanych meczów (po jednym na sezon) spośród 911, wybranych przed odczytem nowych statystyk. Zamrozić dokładne identyfikatory i endpointy oraz skrót scope przed zgodą. Maksimum **9 rezerwacji łącznie**. Jedna kontrola limitów, najwyżej dwa odczyty metadanych katalogu i pokrycia, do trzech detali i do trzech stats. Przed odczytem detali sprawdzić wynik kontroli limitów, katalogu i coverage. Jeśli sesja lub dowód quota wygaśnie i trzeba odpytać ponownie, nową próbę uwzględnić w pozostającym suficie i przeliczyć możliwą partię. Zatrzymać się po pilocie. Przyjąć tylko komplet 3 zweryfikowanych pakietów rdzenia, jednoznaczne ID i 90 min, zero niewyjaśnionych konfliktów oraz poprawne pokwitowania limitów. Brak definicji kartek utrzymuje ich osobną blokadę. Jeśli któregoś meczu nie da się bezpiecznie przypiąć lub nie ma pokrycia, odebrać wynik przy niższym wydatku, bez automatycznej zamiany próbki.

| Wariant Soccer Data przy pustym cache | Stats | Katalog / coverage / detale pilota | Probe | Suma przed błędami |
|---|---:|---:|---:|---:|
| Pilot w trzech sezonach | 3 | 5 | 1 | 9 |
| Wspólna próba z audytu | 911 | 5 | 47 | 963 |
| Pełne trzy sezony | 1140 | 5 | 58 | 1203 |

Suma obu kampanii zawiera pilot. Partie do 20 statystyk i jedna kontrola salda na partię. Dodatkowy bezpiecznie dostępny indeks trzech sezonów dodałby do 12 stron + 1 probe, czyli odpowiednio 976 lub 1216 prób przy reużyciu pilota. Przed drugim etapem odjąć wyłącznie zaakceptowane pokwitowania tego dostawcy i sprawdzić czy są w zamrożonym zakresie. Przedłożyć do zatwierdzenia po odbiorze pilota wariant maks. 1000 łącznych prób dla 911 albo maks. 1250 dla 1140 (wliczając pilot, probe, rezerwacje i margines na odrębnie rozpatrywane zdarzenia). Oba wymagają minimum dwóch dób UTC przy pustym cache i limicie 800/dobę. Więcej dni lub probe może być potrzebne przy użyciu wspólnego konta, zatrzymaniu lub zbyt małym saldzie. Autoryzowany budżet tego draftu to **0 wywołań i 0 dodatkowych zakupów**. Przy obecnej ważnej subskrypcji i wykorzystaniu w limicie założenie kosztorysu to 0 dodatkowej opłaty. Rejestr podaje katalogowo 4,99 USD w pierwszym miesiącu i 19 USD/mies. potem; należność, podatki, warunki prywatnego użycia i brak dodatkowych kosztów potwierdzić przed akceptacją. [Cennik](https://soccer-data.co/pricing) · [Warunki](https://soccer-data.co/terms)

## Skorzystanie z R11d/R11f po zgodzie

Kolektor R11f z draftu #231, head `867856ecccefaaa31b2aa4155d6f2c4172222534`, ma twardy zakres POL oraz sprawdza zamrożone modele POL. Do ENG potrzeba małego adaptera zakresu i walidacji przed włączeniem transportu, opartego na tym samym kodzie. Ten draft dostarcza plan offline i parser detali/statystyk pilota w `scripts/kb3_eng_soccer_pilot.py`. Parser używa funkcji walidacyjnych R11d i jawnie zatwierdzonej tożsamości meczu. Transport oraz zapis danych ENG wymagają podpięcia tego parsera do istniejącego kolektora i osobnego odbioru.

1. Wydzielić ligę/sezony jako jawne parametry walidacji `Request`, `verified_body` i `schema.check_private_payload` w R11d, z dotychczasowym zakresem POL dla istniejących wywołań. Bez podmiany globalnych stałych na telefonie. `collect_batch` z R11d ma robić rezerwację, walidację, pokwitowanie i checkpoint. `auto.probe` oraz `reservation_count` mają korzystać ze **wspólnej księgi tego samego konta**, z liczeniem probe, błędów i nierozstrzygniętych rezerwacji razem z wcześniejszymi kampaniami. Zgody ENG i klucze zapisu związać z SHA odebranej allowlisty/zakresu, kontem, fazą, endpointami, identyfikatorami, maks. liczbą prób i terminem zgody.
2. Użyć blokady kolektora, transakcyjnej rezerwacji przed każdą próbą i atomowego zapisu pokwitowania/checkpointu. Klucz deduplikacji to dostawca + liga + sezon + endpoint i jego kanoniczne parametry (dla stats native match ID). Zgodny checkpoint pomija żądanie; niezgodny hash lub tożsamość trafia do kwarantanny. Przy wznowieniu z tą samą zgodą przejść do następnego endpointu bez zaakceptowanego checkpointu i sprawdzić wydatki oraz nowe saldo. Nierozstrzygnięta próba pozostaje naliczona i blokuje automatyczne wznowienie. Brak automatycznego retry, kasowania księgi, ponawiania 404 lub zmiany klucza. 401/403/429, niespójny zakres, nieprawidłowe nagłówki albo niejasne pokwitowanie zatrzymują kolekcję.
3. Znane historyczne limity Soccer Data to 1000/dobę UTC i 60/min. Utrzymać 800/dobę UTC i 30 w ruchomych 60 s w księdze oraz rezerwę względem rzeczywistej kwoty konta. Dla każdej partii limit to minimum z pozostałych prób we wszystkich zaakceptowanych budżetach, limitu partii, miejsca w księdze i świeżych sald dostawcy po probe. Minimum 61 s między partiami przy maks. 20 zapytaniach danych na partię. Wyłączny dostęp do konta podczas kolekcji i ponowne potwierdzenie stanu po resecie UTC. Brak aktualnych sald w planie offline jest stanem oczekiwanym.
4. Najpierw niezależny odbiór limitów i testy adaptera na sprzęcie bez połączenia. Następnie odrębna zgoda na dokładny pilot. Przed hurtową kampanią odebrać zakres, pokrycie, semantykę i nowy koszt. Badanie, jeśli później dopuszczone, pozostaje retrospektywne, `formal_pit=false`, z osobnymi TRAIN ENG / VALIDATION / retrospektywnym HOLDOUT. Bez strojenia po HOLDOUT i bez dostępu do chronionego ENG TEST. [R11d: rezerwacje i plan](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/867856ecccefaaa31b2aa4155d6f2c4172222534/scripts/kb3_soccer_data_collector.py) · [R11f: rozdzielone zgody i bezpieczne wznowienie](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/867856ecccefaaa31b2aa4155d6f2c4172222534/scripts/kb3_r11f_acquire.py)

## Weryfikacja offline

```sh
python3 -m unittest discover -s tests -p test_kb3_eng_archive_plan.py -v
```

Testy diagnostyki sprawdzają przypięcie SHA, zakres i integralność ścieżek, deduplikację, konflikty, izolację źródeł i budżet. Cztery dodatkowe testy integrują parser pilota z rzeczywistym, przypiętym schematem z #231 oraz syntetycznymi odpowiedziami. W ścieżce wskazanej przez `KB3_R11_SCHEMA_PATH` umieść kopię wyłącznie pliku `scripts/kb3_soccer_data_schema.py` z commita `867856ecccefaaa31b2aa4155d6f2c4172222534`. Test sprawdza jego SHA-256 przed importem. Uruchom cały zestaw offline:

```sh
KB3_R11_SCHEMA_PATH=/ścieżka/kb3_soccer_data_schema.py \
  python3 -m unittest discover -s tests -p 'test_kb3_eng_*.py' -v
```

Wynik na gałęzi draftu to 14/14 PASS. Dostęp do prywatnych manifestów z OPPO pozostaje osobnym odbiorem.
