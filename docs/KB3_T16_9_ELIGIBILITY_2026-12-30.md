# T16.9 — decyzja kwalifikacyjna z 30.12.2026

**DECISION_COMPLETE / DEFER_LEARNED / NO_PROMOTION**. Odkładamy eksperyment prospektywny #198 dla stałych wag T16.7. Kandydat pozostaje badawczy. Ocena niezależna wciąż nie została przeprowadzona. Decyzja nie zmienia statusu GATE16 ani GATE17. Nie wybieramy automatycznie CatBoost.

## Podstawa decyzji

Na main `366041c344ef68163c094b9149b40b0b8ae6b391` oraz w rejestrze gałęzi T16.4 przy `5d604fdcf048ad72c8f05ee8933388d0fcc47f3f` pozycja T16.9 miała stan DECISION / ELIGIBILITY PENDING. [Raport T16.8](KB3_T16_8_PINNED_LEARNED_DIAGNOSTIC_2026-12-23.md) wskazywał rekomendację. Ten wpis rozstrzyga, czy rozpoczynać osobną próbę.

Zweryfikowano [wyniki T16.8](../research/t16_8/evidence/diagnostic.json) z 23.12.2026, SHA-256 `998f07dc12e2e5e3ecdc715e72cf2544e7811f1b4f35d6fc90a674edf4539ae7`. Kandydat `e828b626656615fd9033b81ed91b9b0e0257d344`. W obu podziałach, według ligi i tygodnia, suma liczebności wynosi 160. Średnie ważone liczebnością odtwarzają Log Loss, Brier i trafność trzech wariantów z błędem poniżej 1e-10. Kontrola agregatów bez ponownego liczenia prognoz z bazy.

| Wariant 1X2 | Log Loss | Brier (suma 3 klas) | Trafienia | ECE top1 (5 grup) |
|---|---:|---:|---:|---:|
| CatBoost bez xG | 1,005213 | 0,598692 | 85/160 | 0,051733 |
| Wyuczone wagi T16.7 | 1,008311 | 0,602676 | 83/160 | 0,027568 |
| Równe wagi | 1,011011 | 0,604814 | 83/160 | 0,019708 |

Wyuczone wagi obniżyły obie straty względem równych wag w 6/8 lig i 2/5 tygodni. Względem CatBoost obniżyły je w 2/8 lig i 3/5 tygodni. Łącznie względem CatBoost Log Loss wzrósł o 0,003098, a Brier o 0,003984. Niższe ECE to korzyść względem CatBoost, lecz kierunek różnic zmienia się między grupami. W ostatnim tygodniu były tylko dwa mecze.

## Warunki powrotu

Próba 160 była wcześniej analizowana. W pliku T16.8 jest 0 nowych niezależnych obserwacji, 5 z wymaganych 7 bloków tygodniowych, brak formalnego CI95, zatwierdzonego manifestu P3 i potwierdzonych na hoście zamrożeń kandydata. Sam przyrost rozliczeń M0 nie kwalifikuje próby. Bez strojenia na tych wynikach.

Powrót po odrębnej decyzji o #198 z uzasadnieniem badawczym. Przed pierwszą prognozą należy zatwierdzić manifest niezmiennego kandydata i wersje modeli porównawczych. Potrzebne są rzeczywiste zamrożenia przed terminem granicznym, dowody hosta i wspólne rozliczenia. Do formalnego porównania Step17 potrzeba co najmniej 100 nowych niezależnych meczów w co najmniej 7 blokach tygodniowych oraz spełnienia pozostałych wymagań GATE16, full-five i CI95.

Następny niezależny etap to T17, po sprawdzeniu wcześniejszych prac, z wykorzystaniem istniejących danych kursowych T10. Bez uruchamiania #198, nowych zapytań sportowych, treningu, ingerencji w P0/R13, monitoring T16.4 ani produkcję.
