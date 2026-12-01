# KB3 P2-02 — walidator i audyt źródeł

Audyt #190 odtworzono z plików dostępnych na `main` w commicie [0add75df](https://github.com/karolbarankiewicz1984-ui/kb-score-3/commit/0add75dfbddee2773b1ecef99689645e62973ef2). [Raport JSON](../data/audits/KB3_P2_02_SOURCE_CONTRACT_AUDIT_2026-11-27.json) zawiera wyniki per liga i skróty kontrolne. Dane obejmują osiem lig BEL, ESP, FRA, GER, ITA, NED, POL i TUR.

## Wyniki audytu 27.11.2026

| Źródło | Wynik techniczny | Ograniczenie dowodu |
| --- | --- | --- |
| Archiwum PitchAPI `historical_multistat` | 166 pakietów zgodnych rozmiarem i SHA-256 z manifestami. Powiązane raporty zgodne z SHA szyfrogramów i końcami łańcuchów. | 21 030 obserwacji zadeklarowanych w manifestach. Potwierdzenie treści i łańcuchów wymaga odszyfrowania. |
| Archiwum PitchAPI `historical_issue_rechecks` | 44 pakiety z tą samą weryfikacją, dodatkowo zgodne liczniki obserwacji w manifestach i raportach. | 3 118 obserwacji zadeklarowanych. Potwierdzenie treści wymaga odszyfrowania. |
| Historyczne weryfikacje kartek `issue_rechecks.sqlite` | `integrity_check=ok`, SHA-256 przed i po odczycie identyczny. 1 434 wiersze z ośmiu lig. | 1 347 statusów `EVENT_YELLOW_CONFIRMED` według dotychczasowego klasyfikatora, 86 konfliktów zdarzenia–statystyki, jeden pusty lub brakujący feed. 0 wartości pierwszej publikacji. |

Nie było dostępnego prywatnego klucza odbiorcy. Ścieżka odtwarzania lokalnego korzysta z istniejącego mechanizmu weryfikacji szyfrogramu, odbiorcy, danych po odszyfrowaniu i łańcucha obserwacji. Przechowuje odszyfrowane dane w pamięci procesu i zapisuje zagregowaną diagnostykę. Liczniki z manifestów obejmują różne zasoby i mogą zawierać powtórzenia. Liczby z SQLite opisują wyniki starszego ekstraktora zdarzeń, który liczył wpisy `yellowcard` i sprawdzał zgodność z dostępną statystyką po stronie drużyny.

## Odbiór na poziomie targetu

| Target | Pole kandydackie lub źródło do sprawdzenia | Wynik i brakujący dowód |
| --- | --- | --- |
| `fouls_called` | `periods[].groups[].items[key=fouls]` z `matches.stats` | `UNKNOWN`. Definicja odgwizdanego faulu, jawny okres 90 min i zgodność stron. |
| `corners_taken` | `periods[].groups[].items[key=corners]` z `matches.stats` | `UNKNOWN`. Wykonany rożny, zakres 90 min i zgodność stron. |
| `total_shots` | `periods[].groups[].items[key=total_shots]` z `matches.stats` | `UNKNOWN`. Zakres 90 min oraz definicja strzału, w tym zasady bloków i obramowania bramki. |
| `shots_on_target` | `periods[].groups[].items[key=ShotsOnTarget]` z `matches.stats` | `UNKNOWN`. Zakres 90 min, definicja celności i właściwa jednostka po stronie drużyny. |
| `yellow_cards` | `yellow_cards` w statystykach i `events[].event_type=yellowcard` w starszym rechecku | `UNKNOWN`. Pełny timeline, okres, aktywny zawodnik i jednoznaczne ujęcie drugiej żółtej. |
| `straight_red_cards` | `red_cards` w statystykach i `events[].event_type` w timeline | `UNKNOWN`. Bezpośrednia czerwona rozróżniona od skutku drugiej żółtej. |
| `second_yellow_dismissals` | Kandydat do ustalenia w timeline | `UNKNOWN`. Tożsamość zawodnika i dowód kolejności oraz pojedynczego zapisu wykluczenia. |
| `card_units` | Wyliczenie z jednoznacznie sklasyfikowanych zdarzeń | `UNKNOWN`. Pełne kwalifikowalne zdarzenia, jawna reguła przerwy i jednostka 1/2/3. |

Każda wartość `home`, `away` i `total` w audycie pozostaje `null` z kodem przyczyny. Do odbioru potrzeba jeszcze wersji schematu źródła, powiązania z oryginalnym meczem i stronami oraz niezależnego dowodu hosta dla sprawdzonych bajtów. Natywne ID PitchAPI nie identyfikują automatycznie oferty operatora. Dopasowanie do reguł operatora, w tym strzałów, wymaga jego własnej wersjonowanej definicji. Historyczny `observed_at_utc` w repo opisuje obserwację archiwizującego. Pierwsza publikacja dostawcy pozostaje nieznana.

## Uruchomienie

```bash
python -m unittest discover -s tests -p 'test_kb3_p2_source_*.py' -v
python -m scripts.kb3_p2_source_audit --out /tmp/kb3-p2-02-source.json
```

Na komputerze właściciela można podać `--owner-key /lokalna/sciezka/do/klucza.pem` i nową ścieżkę `--out`. Odtworzenie wykorzystuje `cryptography`. Metadane PR CI obejmują audyt szyfrogramów i istniejącej SQLite bez prywatnego klucza. [Workflow](../.github/workflows/kb3-p2-source-contract.yml)

Walidator [`kb3_p2_source_contract.py`](../src/kb3_p2_source_contract.py) przyjmuje natywne statystyki i oczekiwaną tożsamość z osobno sprawdzonego katalogu. Wymaga reguły przejrzanej per target i rewizja, dokładnego oznaczenia okresu, formatu wartości oraz powiązania SHA-256 kanonicznego JSON SDK z niezależnym poświadczeniem hosta. Ścieżka kartkowa ma wejście z adaptera o udowodnionej kompletności, z informacją o okresie, zawodniku, drużynie, rodzaju zdarzenia i statusie uczestnictwa. Aktualne archiwa nie dostarczają zatwierdzonej reguły ani adaptera. Faule, kartki, rożne i strzały korzystają ze wspólnego kontraktu bez uruchamiania ścieżek produkcyjnych.

## Dalsze etapy P2-03 i P2-04

1. **Odbiór per target.** Zweryfikować lokalny odczyt oryginałów i niezależny dowód hosta. Powiązać wersję schematu z definicją okresu, wartości obu stron oraz mapowaniem meczu, ligi i dwóch drużyn. Dla kartek sprawdzić kompletność i typy zdarzeń na przykładach z drugą żółtą, bezpośrednią czerwoną, przerwą i wykluczonymi uczestnikami. Jeżeli dowodu brakuje, pozostawić `UNKNOWN` lub `QUARANTINE`.
2. **P2-03.** Po odbiorze danego targetu zdefiniować i wersjonować badawczą prognozę z kluczem mecz/okres/target/strona. Porównać Poissona i model ujemno-dwumianowy na identycznych meczach w chronologicznych podziałach. Ocenić nadmierną dyspersję i dobrać specyfikację w obrębie części treningowej. Zapisać wersję, SHA kodu i hash wejść/prognozy, a następnie zweryfikować niezależne `created_at` dla tych samych bajtów przed `kickoff - 90 min`. Retrospektywne dane bez dowodu publikacji mogą służyć analizie jakości źródła.
3. **P2-04.** Zamrozić osobny schemat rozliczeń z `market_id`, linią, stroną, `OVER/UNDER`, okresem i wersją zasad. Jawnie obsłużyć `PUSH/VOID`, odnotować brak i opóźnienie, przypinać wyniki 90 min do dokładnej tożsamości źródłowej. Ocenić Brier i log loss per rynek, liga i wersja na niezależnym, chronologicznym holdoucie. Porównywać identyczne mecze i tygodnie oraz grupować niepewność po meczach i tygodniach. ROI wymaga osobno poświadczonych rzeczywistych kursów.

## Prototyp P2-03/04 — 30.11.2026

[Moduł liczników](../src/kb3_p2_count_research.py) korzysta z istniejącego kontraktu PitchAPI i wymaga zatwierdzonej definicji dla operatora, wersji rynku i rewizji źródła. Domyślna lista zatwierdzeń jest pusta. `compare_chronologically` dopasowuje oba modele do tej samej wcześniejszej próbki danej ligi i strony. Dane treningowe muszą być dojrzałe oraz poświadczone przed granicą `holdout_start - 90 min`. Oba modele są oceniane na identycznych późniejszych spotkaniach. Ujemny dwumian wykorzystuje estymację momentów, z granicą Poissona, gdy wariancja nie przekracza średniej. Porównanie chronologiczne pozostaje analizą offline.

`freeze_candidate` przypina SHA kodu, SHA-256 definicji i wejść, wersję, parametry i prawdopodobieństwa. [Oddzielny ledger](../src/kb3_p2_count_ledger.py) zapisuje freeze po odczycie niezależnego poświadczenia dokładnych bajtów przed `kickoff - 90 min`. `append_settlement` wymaga oryginalnej ligi, meczu, drużyn i kickoff, wersjonowanej tożsamości rynku oraz osobno poświadczonej obserwacji dojrzałego wyniku 90 min lub dowodu `VOID` od operatora. Brak lub opóźnienie pozostawia freeze do rozliczenia i zwraca `null` z przyczyną. Raport grupuje dane według dokładnego rynku, wersji, ligi i tygodnia ISO oraz podaje liczbę unikalnych spotkań. Brier sumuje kwadraty błędów dla `WIN`, `LOSS` i `PUSH`. Log loss stosuje dolną granicę `1e-15` do obserwowanego prawdopodobieństwa. `VOID` nie wchodzi do metryk. Brak poświadczonych kursów pozostawia ROI jako `null`.

```bash
python -m unittest discover -s tests -p 'test_kb3_p2_source_*.py' -v
python -m unittest discover -s tests -p 'test_kb3_p2_count_*.py' -v
python -m scripts.kb3_p2_source_audit --out /tmp/kb3-p2-02-source.json
cmp /tmp/kb3-p2-02-source.json data/audits/KB3_P2_02_SOURCE_CONTRACT_AUDIT_2026-11-27.json
```

Regresje count uruchamiają cały przepływ z osobną tymczasową SQLite, zatwierdzeniami `SYNTHETIC_TEST` i syntetycznym indeksem poświadczeń. Odbiór rzeczywisty wymaga zatwierdzenia reguł źródła i operatora w trybie `AUTHORIZED_RESEARCH`, niezależnie zweryfikowanego katalogu tożsamości oraz adaptera wiarygodnych poświadczeń hosta dla oryginalnych bajtów. Następnie potrzebny jest prawdziwy cykl capture → własny host proof → settlement → ocena z tymi danymi. Obecny raport źródłowy nadal utrzymuje osiem `UNKNOWN` i zerową kwalifikowalność do rozliczeń.


## A — odbiór źródeł: aktualizacja 01.12.2026

Odczytano rzeczywisty zapis #194 (CI main 46493101890, job 142110672285 SUCCESS), integrację #201 oraz bieżący config/kb3_operational_market_pins.json (blob 151a1f6fbb4b61b906862d6e6141d6a3d356c31c, entries=[]). Weryfikacja dokumentacji publicznej, bez wywołań sportowego API. Nie ponawiano wcześniejszego audytu szyfrogramów: checkpoint 24.11 potwierdza 7592 obserwacji z pełnymi parami fauli/rożnych/strzałów/strzałów celnych i 5805 par kartek (w tym odrębne 280 obserwacji UCL); checkpoint 27.11 potwierdza 210 szyfrogramów i 1434 rechecki kartek (1347 zgodnych według starego ekstraktora, 86 konfliktów, 1 brak). Nie stanowi to nowego odszyfrowania ani dowodu regulaminowych 90 min.

| Target | Zweryfikowany publiczny kontrakt / różnica | Brak do aktywacji |
| --- | --- | --- |
| corners_taken | Superbet rozlicza wykonane rożne, nie tylko przyznane; przykład STS również dotyczy wykonanych. | PitchAPI: potwierdzenie, że konkretny native key corners oznacza wykonane, nie przyznane, i dokładny okres/strony/host. |
| fouls_called | Superbet liczy odgwizdane faule, z wyłączeniem przywileju korzyści. | PitchAPI: potwierdzenie sposobu liczenia advantage w native fouls i dokładny okres/strony/host. |
| total_shots | PitchAPI opisuje wszystkie próby, również zwykłe bloki; samobój nie jest strzałem jego autora. | Powiązanie definicji z oryginalnym kluczem total_shots, rewizją, okresem, stronami, hostem i konkretną regułą operatora. |
| shots_on_target | PitchAPI odróżnia definicję team stats od flagi is_on_target w shots (ta może obejmować zablokowane próby zmierzające do bramki). | Potwierdzić klasyfikację bloków i wybić z linii w dokładnym kluczu ShotsOnTarget; nie sumować flagi is_on_target jako zamiennika. Potwierdzić regułę operatora, okres i host. |
| yellow_cards / straight_red_cards / second_yellow_dismissals / card_units | Superbet stosuje dla łącznego licznika wagi 1/2/3 i warunkowo wlicza przerwę, STS opisuje podobne wagi, ale oddzielna oferta więcej kartek wyłącza kartki po połowie. PitchAPI dokumentuje redcard wspólnie dla bezpośredniej czerwonej i drugiej żółtej; period wylicza z minuty. | Oryginalny kompletny strumień z wiarygodnym rozróżnieniem rodzaju wykluczenia, okresu i uczestnictwa, definicja konkretnego rynku (nie utożsamiać yellow_cards z card_units), niezależny host i rozstrzygnięcie konfliktów. Nie wyprowadzać typu czerwonej wyłącznie z wcześniejszej żółtej. |

Źródła odczytane 01.12.2026:
- PitchAPI [statystyki](https://pitchapi.dev/docs/matches), [zdarzenia](https://pitchapi.dev/docs/events), [strzały](https://pitchapi.dev/docs/shots), [definicje metryk](https://pitchapi.dev/docs/metrics); dokumentacja aktualizowana 29.11.2026 opisuje statystyki połówek i pełnego meczu, ale nie dowodzi konkretnej historycznej rewizji ani wyłączenia dogrywki w polu pełnego meczu.
- Superbet [komunikat 06/2022](https://superbet.pl/wiki/oficjalny-komunikat-nr-06-2022-z-dnia-18-11-2024-r), treść i data wejścia w życie 16.12.2025 (URL zawiera starszą datę); STS [centrum pomocy piłka nożna](https://pomoc.sts.pl/pilka-nozna/). Nie potwierdzono dokładnych reguł strzałów dla obu operatorów ani identyfikatorów konkretnych linii.
- [PitchAPI Terms of use](https://pitchapi.dev/terms), aktualizacja 29.11.2026: dostawca deklaruje zgodę na badania, użycie komercyjne i redystrybucję dostarczonych danych bez własnych ograniczeń; zastrzega brak praw własności do danych osób trzecich. To nowy dowód publicznej polityki dostawcy, nie automatyczny dowód praw do wszystkich historycznych danych i ofert operatora. Adres API w scripts/pitchapi_step06_audit.py to api.pitchapi.dev. Dostęp/istnienie kb-score-3-data nadal niepotwierdzone (wyszukiwanie repo zwróciło 422, nie przesądza o jego istnieniu). Nie zmieniać widoczności ani publikować plaintext.

**Decyzja A: DOCUMENTATION_VERIFIED / DATA_BLOCKED.** 0/5 rynków aktywowanych, 8/8 targetów pozostaje UNKNOWN; brak zatwierdzonych pakietów, niezależnych źródłowych host proofs i uprawnionego lokalnego odczytu oryginałów. Nie tworzyć sztucznych pinów. Następny wykonalny krok na uprawnionym hoście właściciela: istniejący audyt --owner-key (klucz tylko lokalnie, nigdy w czacie/repo), porównanie native period/key/format, obu stron i oryginalnych dowodów hosta z powyższymi regułami; priorytet rożne i strzały ogółem jako prostsze liczniki, nie uznawać ich za PASS bez dowodu. Dla każdego niezależnie zatwierdzonego targetu przygotować rzeczywiste definitions_pin, verified_hosts_pin i job_pin zgodnie z #201; pierwszy forward freeze i settlement z istniejącego adaptera, bez dodatkowych płatnych zapytań. Nie blokować M0 ani treningu kalibratora. Nie zmieniano kodu, pinów, harmonogramów, chronionego TEST ani parametrów modeli w tej weryfikacji.
