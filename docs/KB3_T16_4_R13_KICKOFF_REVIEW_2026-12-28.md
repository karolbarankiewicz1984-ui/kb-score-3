# T16.4 — odczyt 41 konfliktów kickoffu R13

Zakres pochodzi z odbioru właściciela w UserLAnd z 28.12.2026. Prywatny eksport, cache i dowody zamrożeń są potrzebne do ustalenia wyniku dla poszczególnych przypadków. [Wpis w rejestrze KB3](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md#rozszerzony-odbiór-userland--28122026)

| Liga | Mecze w przeglądzie | Wystąpienia w przeglądzie | Rozstrzygnięte po odczycie dowodów |
|---|---:|---:|---|
| ESP | 36 | 138 | Oczekuje na odczyt lokalny |
| GER | 5 | 10 | Oczekuje na odczyt lokalny |
| ITA | 0 | 0 | 0 w tym przeglądzie |
| Razem | 41 | 148 | 41 meczów i 148 wystąpień oczekuje |

## Dowody i chronologia

Runner bierze dokładny eksport z `15:29:23.041762 UTC`. Pierwszy odczyt wymaga odtworzenia odbioru 658/148, w tym 24 zweryfikowanych archiwów cache i zgodności per liga oraz per rola. Jeśli zachowany zestaw odbiega od odbioru, raport blokuje się zamiast podmieniać kohortę. Następne wywołania weryfikują sumę projekcji i jej powiązanie z eksportem. Projekcja powstaje atomowo w `~/KB3/t16-4-r13-kickoff-research/` w trybie właścicielskim. Zachowuje lokalnie metadane tożsamości, hash źródła, obserwowany kickoff, czas obserwacji i czas utrwalenia na hoście, jeśli został zachowany. Cache jest odtwarzany jednokrotnie, ze współdzieleniem już zweryfikowanych członków ZIP. Plik zawiera też uporządkowaną chronologię dla każdego meczu. Terminal zwraca agregaty oraz SHA256 projekcji. [Kod diagnostyki](../research/t16/r13_kickoff_review.py)

Wpływ źródeł jest liczony per liga i globalnie. Raport pokazuje liczbę przypadków, w których dane źródło wnosi odmienny kickoff względem eksportu R13, jest jedynym świadkiem danego terminu albo jego pominięcie likwiduje różnicę między godzinami. Świadek zgodny z innym źródłem zachowuje własne pochodzenie. Potwierdzenie po meczu z #249, A7, Step17 lub T04 może ustalić, kiedy miano już dany zapis. Chronologia dostępności używa czasów poszczególnych receipts i proof. Archiwum o późniejszej dacie nie nadaje wcześniejszej ważności obserwacji.

- `DOCUMENTED_POSTPONEMENT` i `DOCUMENTED_KICKOFF_CHANGE` wymagają dwóch uporządkowanych, utrwalonych przed swoimi terminami list tego samego źródła oraz zgodnej obserwacji zakończonego meczu dla zmienionego terminu. Jawne `postponed`/`delayed` albo zmiana na późniejszy lokalny dzień oznacza przełożenie. Dowód dotyczy harmonogramu w zachowanym źródle. Godzina pierwszego gwizdka i moment pierwszej publikacji wymagają własnego dowodu.
- `SOURCE_CONFLICT` oznacza sprzeczne udokumentowane terminy bez spójnej sekwencji zmiany. `UTC_CET_PATTERN_UNPROVEN` oznacza różnicę jednej lub dwóch godzin przy braku rozstrzygającej chronologii. Żeby potwierdzić błąd formatu, potrzebne są oryginalny zapis ze strefą lub offsetem i dowód, że rozbieżny wiersz powstał z tych samych bajtów przez błędny parser. Sama zgodność po przesunięciu o godzinę nie stanowi dowodu. `INSUFFICIENT_EVIDENCE` obejmuje inne braki, np. sam zrzut po meczu bez pierwotnego harmonogramu.
- Dostępna w repozytorium wcześniejsza obserwacja publiczna FRA/POL dotyczy innej grupy meczów. Odczyt 41 przypadków opiera się na zachowanych źródłach ich własnych lig. [Odrębne dowody FRA/POL](KB3_T16_4_REPAIR_OFFLINE_2026-12-28.md#trzy-historyczne-rozliczenia)

## Wpływ na historię cech i rozliczenia

Dla każdego z **126 wystąpień historii cech** czasem granicznym jest zapisany `source_as_of_utc` prognozy używającej poprzednika. R13 wymaga `kickoff poprzednika + 3h < source_as_of`. Każdy zachowany dowód obserwacji użyty przez prognozę musi wiązać właściwy mecz, źródło i hosta oraz mieścić się przed `source_as_of`. Raport sprawdza te zegary dla zachowanego i rozstrzygniętego kickoffu oraz lokalną kolejność poprzedników w zachowanym oknie. Odtworzenie kompletnego składu okna po zmianie terminu pozostaje odrębnym sprawdzeniem.

Dla **22 wystąpień rozliczonych** porównywane są powiązanie zapisu z freeze i protokołem, kickoff w historycznej bramce R13 oraz `kickoff + 3h ≤ obserwacja ≤ host < min(settled_at, review_utc)`. Zmiana kickoffu może naruszyć bramkę tożsamości rozliczenia R13 nawet przy zachowanej dojrzałości. Dowód po granicy, dowód dotyczący innego kickoffu i nierozstrzygnięty termin mają osobne statusy.

Historyczny R13 wymaga `source_as_of ≤ captured ≤ host < zapisany kickoff − 2h`, z osobnym powiązaniem harmonogramu i archiwum indeksu. Raport pokazuje również wrażliwość progu 2h na wcześniejszy kickoff. Reguła T16.4 jest sprawdzana osobno jako `captured < najwcześniejszy właściwy kickoff − 90 min`, `host ≤ najwcześniejszy właściwy kickoff − 90 min`. W nierozstrzygniętych przypadkach najwcześniejszy zachowany kandydat daje wyłącznie warunkowy wynik zegara. Gdy zachowanego proof nie da się powiązać, raport wykazuje brak dla danego wystąpienia. Wynik dojrzałości stanowi oddzielną bramkę nawet po potwierdzeniu terminu. [Historyczny cykl R13](https://github.com/karolbarankiewicz1984-ui/kb-score-3/blob/5a53ee364d81d228243b444db399519e1db5656c/scripts/kb3_r13_shadow_cycle.py) · [Reguła T16.4](../research/t16/shifted_kickoff_append.py)

Raport zawiera liczbę rozstrzygniętych i zablokowanych meczów oraz wystąpień per liga. Liczniki zegarów wg roli są niezależne, ponieważ jedno wystąpienie może mieć kilka blokad. Rozstrzygnięcie harmonogramu i przejście testu zegara pozostają wynikami diagnostycznymi. Pełny dowód PIT oraz uprawnienia TRAIN/EVAL podlegają osobnemu odbiorowi. Runner otwiera prywatne dowody kodem odczytowym; jedynym trwałym plikiem z nowymi metadanymi jest projekcja w katalogu badawczym. [Plan odbioru P0/R13](KB3_T16_4_P0_R13_TRAIN_EVAL_ACCEPTANCE_PLAN.md)
