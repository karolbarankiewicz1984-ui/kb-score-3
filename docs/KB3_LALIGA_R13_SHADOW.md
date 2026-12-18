# La Liga R13 — protokół SHADOW i gotowość źródeł

Punkt odniesienia to [rejestr KB3 na `98bb546`](KB3_REJESTR_ROZBUDOWY_MODELI_I_DANYCH_2026-12-16.md), [#232](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/232) i [#233](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/233). Retrospektywa zamknięta. Przedziały P15 względem P10 obejmowały zero dla wszystkich trzech pól. R13 ma zebrać niezależną próbę po przypięciu protokołu. Stan **przygotowanie offline**, rzeczywista gotowość źródła **niepotwierdzona**.

## Ustalenia przed startem

| Pole PitchAPI | Linia OVER | Jednostka |
| --- | ---: | --- |
| `fouls` | 24.5 | Suma obu drużyn |
| `total_shots` | 24.5 | Suma obu drużyn |
| `ShotsOnTarget` | 8.5 | Suma obu drużyn |

Okres `NATIVE_ALL_TWO_HALVES`. Dla każdego pola P15 składa się z okien 5, 10 i 15, P10 z okien 5 i 10, zgodnie z #233. W oknie `n` uśredniamy count „za” drużyny i „przeciw” rywala dla każdej strony. Przy średnich TRAIN `μH`, `μA` oraz `μ = (μH + μA)/2` stopa strony to `μstrony / μ × (n × średnia_z_okna + 5 × μ) / (n + 5)`. Sumujemy stopy stron, następnie uśredniamy sumy z odpowiednich okien. Jeżeli `μ = 0`, stopa wynosi zero. Statyczny Poisson ma `λ = μH + μA`. Empiryczna referencja ma `P(OVER) = (OVER_TRAIN + 1)/(N_TRAIN + 2)`. Poissony używają `P(X > linia)` z A8/A9. Zestaw i linie są stałe. Rożne, żółte kartki, kalibracja, kursy i ROI są poza zakresem.

Przed startem zapisać lokalny manifest `kb3-esp-r13-v1` z `start_utc`, dokładnym `code_sha` i sekcją `train`. Dla każdego z trzech pól sekcja zawiera `n`, `over`, `role_means: [μH, μA]` oraz `sha256` kanonicznego dowodu TRAIN z #233. Użyć dokładnych wartości i tej samej próby TRAIN dla wszystkich wariantów danego pola. Właściciel musi potwierdzić pochodzenie względem zachowanych plików prywatnych i manifestu #233. Zaokrąglone metryki z rejestru nie pozwalają odtworzyć średnich stron ani liczb OVER. Ten draft nie pozyskuje parametrów i nie uruchamia istniejącego fit. SHA-256 manifestu musi mieć niezależny dowód publikacji sprzed startu, np. z mechanizmu hash-only A8/A9 po odbiorze.

Kohorta obejmuje 16 kolejnych tygodni od wcześniej przypiętego startu UTC. Start i pierwsza publikacja protokołu muszą być po decyzji z 18 grudnia. Anons harmonogramu, hash indeksu, dowody statystyk i parametry muszą być dostępne przed obliczeniem. Zarówno obliczenie po starcie, jak i niezależna publikacja skrótu prognozy muszą nastąpić **ściśle przed kickoff −2 h**. Prognoza zawiera wszystkie cztery warianty, przypięty kod, identyfikatory źródeł i czas ich udostępnienia. Nie dopisujemy prognoz po tym terminie. W każdym oknie bierzemy dokładnych poprzedników z pełnego indeksu. Dojrzałość to kickoff poprzednika +3 h. Brak lub konflikt niekompletnego poprzednika wyłącza pole na dany mecz, bez zastępowania wcześniejszym meczem. Weryfikacja obejmuje trzy dokładne okresy i zgodność sumy połów.

Dla pola przegląd po końcu kohorty i 7 dniach na dotarcie wyników. Odczyt używa pierwszego dostępnego kompletnego indeksu po końcu kohorty w tych 7 dniach. Minimum to **50 różnych rozliczonych meczów i 8 tygodni UTC na pole**. Przy mniejszym pokryciu wynik to `INSUFFICIENT_COVERAGE`. Przed końcem nie ujawniamy metryk. Raport pokazuje eligible, frozen, missed, pending, settled, accuracy (p OVER ≥ 0,5), Log Loss, Brier sum3, reliability i ECE OVER (5 równych przedziałów). 95% CI to 600 sparowanych resampli całych tygodni UTC, waga meczu i ziarno 20261218. P15−P10, P15−P statyczny i P15−empiryczny są liczone na tych samych meczach. Ujemna różnica oznacza mniejszą stratę. Przedziały są bez korekty wielokrotnych porównań. Porównanie z dotychczasowym championem pozostaje poza raportem, dopóki brak potwierdzonego i niezależnie zamrożonego odpowiednika na tym samym natywnym polu, okresie, linii, tożsamości i cutoffie. Statyczny Poisson z TRAIN #233 nie jest zastępczą etykietą championa A7.

## Wykorzystanie obecnego obiegu

- [A8/A9 #206](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/206) dostarcza walidację statystyk i księgę append-only. Adapter R13 używa osobnego pochodzenia SQLite i tej samej ścieżki dopisywania freeze/settlement. Rozliczenie używa identycznego kickoffu i ID drużyn, dojrzałego wyniku oraz dowodu hosta. Zmiana terminu pozostawia stary rekord bez rozliczenia, jeśli dokładna tożsamość i wynik się nie zgadzają.
- [Most #207](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/207) odtwarza terminarz i statystyki ze zweryfikowanego, szyfrowanego cache Step17. Zegar to faktyczne udostępnienie pierwotnego artefaktu, z dowodem powiązanym z SHA payloadu. Właściciel musi potwierdzić pełny katalog La Liga dla sezonów objętych oknami przed użyciem indeksu do freeze. Skrót indeksu obejmuje wszystkie wpisy La Liga (także mecze bez stats), w kolejności po kickoff UTC i ID.
- Harmonogram Step17 ma budżet do 33 żądań na przebieg i wybiera część meczów do pobrania statystyk. Obecna ścieżka pozostawia luki w dojrzałych A8/A9. Nawet pełny indeks terminarza sam nie zapewnia 15 par stats na drużynę. Nie ma gwarancji dojścia do minimum R13 w obecnym budżecie.
- Sprawdzenie katalogów Cloud oraz odczyt preflightu zwróciły `BLOCKED_NO_LOCAL_STEP17_CACHE`. Prywatne wejścia i pełne okna nie zostały potwierdzone. Można zweryfikować gotowość bez nowych zapytań API, na zachowanych lokalnych ZIP+JSON cache i istniejących danych A7. Nie ma podstaw do uruchomienia zbierania R13.

Na urządzeniu właściciela, bez uruchamiania writera, preflight tylko odczytu:

```bash
python -m scripts.kb3_laliga_r13_preflight \
  --cache "$KB3_STEP17_CACHE" --key "$KB3_OWNER_KEY" --a7-report "$KB3_A7_REPORT"
```

Wynik zawiera agregaty okien per pole i liczebności indeksu. Kod odczytuje pary ZIP+JSON już zweryfikowane i zapisane przez A8/A9, sprawdza ich skróty i używa oryginalnego dekodera. Żaden cache, raport prywatny, klucz ani surowa statystyka nie trafiają do PR. `WINDOWS_COMPLETE_FOR_SOME_MARKETS` potwierdza jedynie widoczne dziś okna i nadal wymaga potwierdzenia pokrycia rozliczeń. Brak pełnych okien pozostawia uruchomienie zablokowane. W tym drafcie adapter ma wyłącznie wejścia biblioteczne, bez harmonogramu, dispatchu, konfiguracji produkcyjnej ani automatycznej promocji.

## Testy offline

```bash
python -m unittest discover -s tests -p 'test_kb3_p2_count_*.py'
python -m unittest discover -s tests -p 'test_kb3_p2_source_*.py'
```
