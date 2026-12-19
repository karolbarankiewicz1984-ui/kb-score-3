# R13 — odbiór rzeczywistego preflightu i plan odliczenia A7

**Wynik właściciela z UserLAnd, 20.12.2026 (czas lokalny).** Poprzedni
draft #244, head b9bf6da41b5d7b41c99af789a991bc3fc3f4fa45.
Status R13_FEASIBILITY_REVIEW_READY / FEASIBILITY_ONLY_REVIEW_REQUIRED.
Odbiór agregatów ze zrzutów, nie odczytano prywatnego report.json w Cloud.

- As-of UTC: 2026-12-19T23:39:46.957505+00:00.
- Najnowszy indeks host UTC: 2026-12-19T12:43:36+00:00.
- 15 zweryfikowanych archiwów Step17.
- Fingerprint cache: 2b91a14e2823fbec4296f20f817c6020a3534f82b6753ba87c8490e704953372.

| Scope | Widoczne cele przed cutoff | ID stats w cache | Pozycje indeksu | Unikatowe dojrzałe braki | Pełne okna kandydatów |
|---|---:|---:|---:|---:|---:|
| ESP | 6 | 42 | 760 | 94 | 0 |
| GER | 3 | 39 | 612 | 55 | 0 |
| FRA | 0 | 36 | 612 | 0 (bez celów) | 0 |
| ITA | 5 | 45 | 760 | 81 | 0 |

Razem 230 unikatowych dojrzałych braków w sprawdzonym cache i 14 widocznych
przyszłych rozliczeń, union 244. Pole unverified/conflicting = 0 dla czterech
lig w tym konkretnym raporcie; nie certyfikuje to brakujących pakietów.
GER dodatkowo jeden cel bez pełnego indeksu poprzedników (oba pola).
FRA nie ma widocznych celów; nie znaczy to kompletności sezonu.
POL pozostaje źródłowo zablokowane; ENG brak period evidence (A7).
Wykonano 0 wywołań dostawców, brak produkcji, fit/freeze i ENG TEST.

Rozwiązanie następcze, **bez powtarzania 15 deszyfracji**:
sprawdzić oryginalny raport i fingerprint metadanych, odczytać tylko
dokładnie przypięty ostatni indeks, związać istniejące A7 PRIVATE_COHORT
z COHORT_REPORT i pinem z A7_REPORT poprzez checked_cohort. Odliczać
wyłącznie zgodność scope/ID, obu drużyn, kickoff oraz zegarów przed
oryginalnym as-of. Nakładanie ID z konfliktem odłożyć do weryfikacji,
bez automatycznego zlecenia ponownego GET. Nie opublikować ID ani wartości.
Prywatny raport `r13-reuse.json` zawiera identyfikatory kandydatów
i agregaty do odbioru. Oryginał r13-report.json pozostaje bez zmian.
Nawet dokładne dopasowanie A7 nie jest automatycznym włączeniem
do nowego ledgera: wymaga odbioru dowodu źródłowego i zgodności kontraktu
przy przyszłym freeze. Nie certyfikuje pełnego indeksu.

25/25 testów syntetycznych łącznie (14 preflight, 11 odliczenie).
Przed próbami API: odbiór wyniku i aktualny kwalifikowany harmonogram.
Proponowany pułap oddzielnego uzupełnienia maks. 230 prób stats
pomniejszony o dokładne reuse; faktyczny budżet zależy od reszty,
aktualności okien i innych zweryfikowanych kopii. 14 przyszłych
rozliczeń nie pobierać w tym kroku; po upływie cutoff nie rekonstruować
prognoz. Powyższy pułap to nie zgoda. Nie zwiększać limitu Step17 ani
uruchamiać workflow. Żadnych nowych kont, haseł, shots ani kart.
