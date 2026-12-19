# KB3 — R13, wspólna mapa gotowości (2026-12-20)

Uzupełnienie rejestru KB3 z 16.12.2026, sekcja „Priorytet po odbiorze audytu ENG”.
Nie zastępuje rejestru ani protokołów #234 oraz #243. Bez produkcji, zmian modeli,
szacowania kursów, nowych zapytań lub otwierania chronionego ENG TEST.

## Zachowane nominacje

| Liga | Dostawca źródłowy | Kandydaci |
|---|---|---|
| POL | Soccer Data Pro | strzały ogółem P calibrated (R11f); źródło prospektywne i zegary niezweryfikowane |
| ESP | PitchAPI | P15 faule, strzały ogółem i celne |
| GER | PitchAPI | NB15 faule; P15 strzały ogółem |
| FRA | PitchAPI | P15 faule; NB5 rożne |
| ITA | PitchAPI | P15 faule |
| ENG | PitchAPI | warunkowa hipoteza P15 faule i NB15 strzały; blokada A7, brak niezależnego dowodu 90 minut |

ENG: odebrano lokalnie 1140/1140 pakietów czterech statystyk. Retrospektywny
benchmark #243 zakończony NO-GO (wszystkie główne CI obejmują zero);
brak podstaw do treningu produkcyjnego. Nie pobierać ponownie danych ENG.
ESP: wcześniejszy #234 wykazał 9 celów, 760 pozycji indeksu, 38 ID stats,
zero pełnych okien. Nie uruchamiamy tej samej wersji preflightu.

## Nowa diagnoza, bez zbierania danych

`scripts.kb3_r13_multileague_preflight.py` odczytuje jedynie istniejący cache
Step17 (oryginalny ośmioligowy kontrakt wyklucza ENG), sprawdza jego SHA,
zegary i używa istniejącego deszyfratora, A7 NativeResearch oraz walidacji
par statystyk. Nie tworzy prognoz, nie trenuje, nie zapisuje freeze/settlement.
POL nie jest oceniane na PitchAPI zamiast Soccer Data. ENG nie jest czytane.
Właściciel ma już lokalny config i klucz, nie tworzymy dodatkowych kont.

Raport zwraca:
- wspólny fingerprint zbioru cache i host timestamp ostatniego indeksu;
- tylko przyszłe cele z aktualnej, host-attested listy sprzed cutoffu 2h;
- okna 5 albo 15 dokładnych widocznych poprzedników na drużynę, bez omijania
  niedojrzałych lub niekwalifikowanych meczów; warunek dojrzałości 3h;
- liczbę gotowych okien i przyczyny blokad (niepełny indeks, brak stats,
  niezgodność identity, okresu lub zegarów, konflikt danych);
- deduplikowane ID brakujących dojrzałych poprzedników i przyszłych
  rozliczeń, lokalnie; na stdout wyłącznie agregaty; odrębne liczby
  istniejących, ale nieweryfikowalnych pakietów.

To diagnoza *widocznego* indeksu, bez gwarancji kompletności całego
sezonu; zamrożenie nowych prognoz wymaga dowodu kompletności indeksu
i odrębnego odbioru. Brak świeżego indeksu nie jest zerowym
zapotrzebowaniem na dane. Weryfikacja poprawności semantyki A7 nie jest
dowodem kompatybilności z regulaminem bukmachera.

## Budżet i dalszy protokół

Odczyt cache: zero prób dostawcy. Koszt czasu lokalnego zależy od liczby
archiwów i urządzenia. Liczba unikatowych brakujących mature stats w tym
cache to warunkowa liczba pojedynczych nowych odczytów, gdy żadna inna
zweryfikowana kopia nie pokrywa ID. Nie obejmuje indeksu, kontroli, błędów,
ponowień, nieznanych przyszłych celów, ani dowodu dodatkowego kosztu.
Odrębnie liczba widocznych przyszłych rozliczeń, nie wykonalnych dziś.
Koszt pieniężny PitchAPI i Soccer Data nie został zmierzony; brak limitu
z innego konta nie wolno przenosić. Budżet autoryzowany teraz: 0.
Żadnych zmian bieżącego budżetu Step17, nieznanych GET ani prób shots.

Po odbiorze rzeczywistej mapy: uzupełnić brakujące zegary/źródło dla POL,
zweryfikować możliwości istniejącego cache, ustalić odrębny budżet per
dostawca; zachować dokładne parametry, definicje linii i baseline z
protokołów nominacji. Wspólne porównanie prospektywne dopiero po nowym
zatwierdzeniu: 16 tygodni, 7 dni rozliczenia, minimum 50 rozliczonych
spotkań oraz 8 tygodni na ligę/rynek, porównanie log loss i Brier do
zamrożonego baseline, tygodniowy bootstrap (600 replik; zgodnie #234),
liczba okien i coverage, brak tuning po wyniku, brak auto-promocji;
bez rekonstrukcji prognoz wstecz jako prospektywnych. Wartości linii,
parametry i odniesienia do poprzednich fitów wymagają jeszcze przypięcia
i odbioru. Nie modyfikować A8/A9, TOP, gate, 15/29.

## Stan wdrożenia

14/14 testów syntetycznych planera PASS. Brak prywatnego cache, configu
i A7 w środowisku testowym, rzeczywiste liczby do uzyskania w UserLAnd.
Nie przeprowadzono end-to-end rzeczywistych archiwów. Sam draft nie
aktywuje SHADOW ani nie uruchamia workflow. Uruchomione lokalnie testy
dotyczą planera (nie kwalifikacji danych).
