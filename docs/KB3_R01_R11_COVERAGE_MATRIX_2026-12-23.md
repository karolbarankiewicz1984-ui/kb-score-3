# KB3 — etap 04: macierz pokrycia danych R01–R11 (23.12.2026)

Status: PARTIAL_OFFLINE_COVERAGE_MATRIX. Nie jest to nowy benchmark, dowód PIT ani kompletny odbiór etapu 04. Nie uruchomiono workflow, dodatkowych zapytań do dostawcy sportowego, zmiany modeli ani odczytu chronionego TEST. Pętle P0 i R13 pozostają poza zakresem zmian.

## Źródło i znaczenie
Źródło zachowanego agregatu: `data/pit_sidecar/historical_multistat/2026-12-16/run-49816880588-1-summary/ROLLING_AFTER_RECHECK.json`, commit 710a08491ef1db74546e15a01c9987c05439ae5b, blob 50079bfd9df8e7118024d2a184674eda3bbdc013. Jakość: REAL_SOURCE_COUNTS_RETROSPECTIVE_RESEARCH_ONLY; original publication proven: false; protected test touched: false. Okna to faktyczne ostatnie N zakończonych spotkań, nie ostatnie N z dostępnymi statystykami. Dane retrospektywne, nie niezależny TEST. Indeks nie jest dowodem kompletności terminarza; liczności statystyk nie dowodzą semantyki 90 minut, poprawności wszystkich pól ani historycznego czasu dostępności. Brak = nieustalone, nigdy zero. POL w tej tabeli nie jest lokalnym źródłem Soccer Data Pro.

## Trzy zakończone sezony: zachowany agregat PitchAPI
| Scope | Sezon | Zindeksowane zakończone | Statystyki | Zweryfikowane xG | Luka względem indeksu |
|---|---|---:|---:|---:|---:|
| BEL | 2023/2024 | 311 | 75 | 61 | 236 |
| BEL | 2024/2025 | 312 | 312 | 282 | 0 |
| BEL | 2025/2026 | 313 | 313 | 283 | 0 |
| ESP | 2023/2024 | 379 | 378 | 351 | 1 |
| ESP | 2024/2025 | 380 | 380 | 341 | 0 |
| ESP | 2025/2026 | 380 | 380 | 337 | 0 |
| FRA | 2023/2024 | 306 | 306 | 273 | 0 |
| FRA | 2024/2025 | 306 | 306 | 268 | 0 |
| FRA | 2025/2026 | 306 | 306 | 262 | 0 |
| GER | 2023/2024 | 306 | 306 | 277 | 0 |
| GER | 2024/2025 | 305 | 305 | 278 | 0 |
| GER | 2025/2026 | 306 | 306 | 264 | 0 |
| ITA | 2023/2024 | 380 | 335 | 308 | 45 |
| ITA | 2024/2025 | 380 | 380 | 338 | 0 |
| ITA | 2025/2026 | 380 | 380 | 337 | 0 |
| NED | 2023/2024 | 309 | 309 | 268 | 0 |
| NED | 2024/2025 | 309 | 309 | 288 | 0 |
| NED | 2025/2026 | 309 | 309 | 258 | 0 |
| POL | 2023/2024 | — | — | — | — |
| POL | 2024/2025 | — | — | — | — |
| POL | 2025/2026 | 306 | 306 | 271 | 0 |
| TUR | 2023/2024 | 379 | 379 | 336 | 0 |
| TUR | 2024/2025 | 341 | 341 | 295 | 0 |
| TUR | 2025/2026 | 306 | 306 | 284 | 0 |
| UCL | 2023/2024 | 125 | 1 | 1 | 124 |
| UCL | 2024/2025 | 189 | 101 | 84 | 88 |
| UCL | 2025/2026 | 189 | 180 | 153 | 9 |

### Suma tylko sezonów dostępnych we wszystkich trzech latach
| Scope | Indeks | Statystyki | Zweryfikowane xG | Luka |
|---|---:|---:|---:|---:|
| BEL | 936 | 700 | 626 | 236 |
| ESP | 1139 | 1138 | 1029 | 1 |
| FRA | 918 | 918 | 803 | 0 |
| GER | 917 | 917 | 819 | 0 |
| ITA | 1140 | 1095 | 983 | 45 |
| NED | 927 | 927 | 814 | 0 |
| POL | — | — | — | — |
| TUR | 1026 | 1026 | 915 | 0 |
| UCL | 503 | 282 | 238 | 221 |

ESP: oczekiwane 1140, w indeksie 1139. GER: oczekiwane 918, w indeksie 917. FRA: 918/918, dwa mecze bez pełnej regulacji wyłączone w poprzednim badaniu. ITA: 1095/1140, luka 45 w 23/24; dwa mecze przerwane/wznowione oddzielnie kwarantannowane. Nie utożsamiać samego pokrycia z zatwierdzeniem rynku.

## Okna 5/10/15 — cały zachowany zakres (w tym 26/27)
| Scope | Targets checked | History 5/10/15 | Stats 5/10/15 | Core 5/10/15 | xG 5/10/15 |
|---|---:|---|---|---|---|
| BEL | 744 | 724/702/676 | 637/580/526 | 566/482/420 | 202/67/17 |
| ESP | 1188 | 1111/1029/938 | 1062/982/902 | 917/740/596 | 407/146/64 |
| FRA | 962 | 897/827/761 | 854/788/726 | 690/557/457 | 211/56/13 |
| GER | 965 | 905/833/770 | 857/797/737 | 694/543/415 | 278/97/33 |
| ITA | 1139 | 1109/1035/963 | 1018/943/872 | 801/631/503 | 351/125/39 |
| NED | 972 | 905/838/770 | 860/796/735 | 783/664/556 | 266/97/34 |
| POL | 374 | 322/270/215 | 261/212/168 | 228/167/119 | 69/16/4 |
| TUR | 1060 | 984/907/828 | 950/878/805 | 894/782/674 | 311/80/20 |
| UCL | 284 | 230/122/78 | 113/29/8 | 10/0/0 | 22/1/0 |
Zero wyłącznie gdy zapisano 0 lub liczba niekompletnych równa się wszystkim sprawdzonym celom; — gdy brak dowodu. Nie używać tych liczników jako liczności niezależnej próby trening/walidacja/test ani przypisywać do poszczególnych sezonów.

## Osobne dowody ENG i POL
- ENG #242–243: 380/380 na każdy sezon (1140/1140) cztery pola All (faule, rożne, strzały, strzały celne). Brak kwalifikowanych dowodów okresu 90 minut w A7 i niezależnej kohorty; finalny benchmark NO-GO. Nie czytać chronionego ENG TEST.
- POL Soccer Data, lokalne odczyty właściciela 23.12: 23/24 306 spotkań/305 statystyk, 24/25 306/306, 25/26 306/306. 25/26 zweryfikowane 306 receipts dla total_shots, komplet all/first_half/second_half, SUM_MATCH 306. Wcześniejsze badanie R11F i jego pins zweryfikowane; 305 spotkań w ocenie po wyłączeniu pilota. Nie przenosić liczników między dostawcami ani między polami; 26/27 dane historyczne w lokalnej bazie przed pilotem 0; faza A tylko discovery. Model P statyczny 24.5 pozostaje bez zmian.
- Brak kompletnej macierzy liga × sezon × rynek × pole × okno; agregat nie daje takiej rozdzielczości. Liczby globalne pól nie dowodzą pokrycia każdego pola w każdym sezonie. Żółte/czerwone kartki nadal osobny kontrakt semantyczny.

## Wcześniejsze eksperymenty count
| Scope | Wspólny zbiór last15 TRAIN/VALID/HOLD (wcześniejsza retrospektywa) | Źródło |
|---|---|---|
| ESP | 312/129/209 | #233, 5a991922ce582d3a67583dfaff2d1d8b5c41b08b |
| GER | 216/106/171 | #235, fc148ba06602a1e54b96b1fa4735f05595ce1907 |
| FRA | 247/129/161 | #236, 8a633b8c83ab842ae8dd9da0888214d545ccd59c |
| ITA | 293/137/214 | #237, 5648f0613c4b485a28fe6a11e8093405f6be750a |

Wspólne kohorty wcześniej używane w A7/V3-R; nie są nowym niezależnym TEST. Nie ponawiać dla uzyskania lepszego wyniku.

## Kolejność dalszych prac
1. NED i TUR: najpierw sprawdzić istniejące eksperymenty i artefakty, tożsamość rozgrywek, części sezonu, format terminarza, regułę regulaminowego czasu i dokładne pola; pełne pokrycie indeksu nie zatwierdza modelu.
2. BEL i UCL: jawne luki w zachowanym indeksie; ustalić czy istnieją inne już zapisane dowody, bez pozyskiwania nowych.
3. Dla każdej wybranej hipotezy dopiero później wyznaczyć rzeczywiste kohorty z unikatowymi IDs, źródłem, period i clock, wcześniejszym użyciem w podziałach; nie tworzyć nowych metryk lub benchmarków przed odbiorem kontraktu.
4. POL B i C osobno, z decyzją właściciela i aktualną kontrolą terminu. P0/R13 dalej obserwować. Etapy 01, 03 i 04 nie są zamknięte.
