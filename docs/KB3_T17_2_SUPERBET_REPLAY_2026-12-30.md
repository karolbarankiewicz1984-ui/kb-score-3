# T17.2 — symulacja późniejszego zapisu kursów Superbet, 30.12.2026

**OFFLINE_REPLAY_PASS / LIVE_PENDING / NO_PROMOTION**. Dla 27 z 535 meczów (5,05%) można odtworzyć czasowo zgodną paczkę z co najmniej jedną ceną. To 280 ofert, w tym przeciwne strony tych samych rynków. Nie powstały historyczne typy, potwierdzenia dostępności ceny u operatora ani estymacja ROI.

## Założenia badawcze

Dane [T17.1](KB3_T17_1_SUPERBET_2026-12-30.md) przypięte do c5b37897ad889d489dac150d4bded41d6a97e5e5. Tam sprawdzano kursy sprzed prognozy (1 mecz). Tu zachowano oryginalną prognozę i sprawdzono późniejsze oferty. Venezia – Bologna występuje w obu analizach. Nowa symulacja dla tego spotkania przypada na 22.11 o 16:41:33 UTC. Nie dodawać wyników obu analiz.

1. Zamrożenie M0 ≤ potwierdzenie GitHub M0 ≤ pobranie kursu ≤ utworzenie artefaktu GitHub. Sprawdzenie SHA-256 źródeł, ID spotkania i drużyn, terminu, operatora superbet.pl, pełnego okresu, rynku, strony, linii i czasu zmiany ceny. Próg 1,20 włącznie.
2. Symulowana decyzja minutę po utworzeniu artefaktu, ściśle wcześniej niż 90 minut przed początkiem spotkania. Wiek liczony od pobrania kursu. Minuta to założenie testowe. Nie zmierzono rzeczywistego czasu pobierania i przetwarzania przez panel.
3. Pierwsza kwalifikująca się paczka na mecz w kolejności dostępności. Bez wybierania korzystniejszej późniejszej ceny i bez uzupełniania stron z innych paczek. Brak zapytań o wyniki.
4. Porównanie limitów 5, 15 i 30 minut. Wszystkie zwróciły identyczne rekordy. Dla pierwszych paczek wiek wynosił od 64,66 do 109,18 s. Czas od pobrania nie dowodzi ciągłości oferty.

## Wynik

35/35 archiwów, 1375 obserwacji, 1287 po filtrze ceny i zegara. Kolejność czasowa wykluczyła 21, granica 90 minut kolejne 31. Z 1235 pozostałych obserwacji po wyborze pierwszej paczki na mecz pozostało 280 z 13 archiwów.

| Liga | Mecze z ofertą | Wszystkie M0 |
|---|---:|---:|
| La Liga |16|83|
| Ekstraklasa |5|56|
| Ligue 1 |4|63|
| Serie A |2|83|
| BEL, GER, NED, TUR |0|250|

1X2 obejmuje 78 ofert, BTTS 54, gole 1,5 / 2,5 / 3,5 odpowiednio 41 / 54 / 53. Pokrycie dotyczy całej migawki M0, także meczów spoza okresu zbierania kursów. Nie stanowi miary skuteczności ani prognozy przyszłego pokrycia.

## Odtworzenie i dalsza praca

W pustym katalogu z kopiami plików wejściowych T17.1, [meta17.json](../research/t17_1/meta17.json) i plikami z [t17_2](../research/t17_2/) wykonać Pythonem 3.11 polecenia `python -m unittest test_replay` oraz `python replay.py`. Testy 6/6 PASS. Plik replay15.json jest tworzony wyłącznie przy braku wcześniejszego pliku. Skrót porównać z [summary.json](../research/t17_2/summary.json). Sprawdzono osobno 27 unikalnych ID prognoz i meczów, kolejność czasów, próg i zgodność skrótów. SHA-256 bazy po analizie niezmieniony. Dostępność archiwów zależy od retencji.

Do sprawdzenia na nowych danych pozostają rzeczywiste opóźnienie i utrwalenie decyzji. Proponowany pilotaż obserwacyjny z limitem 5 minut i bez dodatkowych wywołań OddsPapi. Zapisać rzeczywisty czas odbioru, ID zamrożenia, skrót paczki, decyzję lub odmowę i potwierdzenie czasu zapisu. Brak dowodu wyklucza rekord. Zachować istniejące wymaganie zatwierdzonej paczki dla publikacji. Nie aktywowano panelu, harmonogramów, TOP, rozliczeń ani zmian modeli.
