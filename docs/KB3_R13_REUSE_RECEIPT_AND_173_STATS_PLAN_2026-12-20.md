# R13 — potwierdzenie odliczenia A7 i wniosek o uzupełnienie 173 stats (20.12.2026)

Odbiór zrzutu właściciela z UserLAnd: `R13_REUSE_PLAN_REVIEW_READY`,
`REUSE_PLAN_REVIEW_REQUIRED`, head `6aded23ea1d1ed5b643a86b248a14360f2535e18`.
Oryginały prywatne pozostają lokalne; nie odczytano ich w Cloud.

- Snapshot UTC: 2026-12-19T23:39:46.957505+00:00.
- SHA źródłowego raportu preflight: `7c97711be67221042d23bff262249395336c93f4cc9cfd7e212b0cf6caa01266`.
- Canonical SHA A7: `361855c828310808854042e92f7f93861d9ed85b7498990fd0652934806c7e26`.
- Deduplikacja dokładnego ID, obu drużyn, kickoff i zegarów A7: 57/230;
  konflikty/overlap do ręcznej weryfikacji: 0. Pozostałe: 173/230.

| Liga | Brak w Step17 | Odzysk z A7 | Brak w obu źródłach | Przyszłe rozliczenia poza zakresem |
|---|---:|---:|---:|---:|
| ESP | 94 | 21 | 73 | 6 |
| GER | 55 | 21 | 34 | 3 |
| ITA | 81 | 15 | 66 | 5 |
| FRA | 0 (bez widocznych celów) | 0 | 0 | 0 |
| Razem | 230 | 57 | 173 | 14 |

57 odczytów uniknięto (24,8% wyjściowego warunkowego zapotrzebowania).
A7 nadal research-only; przed freeze potrzebne wiązanie z nowym ledgerem
i kompletnym indeksem, nie traktować odzyskanych par jako automatycznego
dopuszczenia rynków. Jeden cel GER ma odrębną blokadę niepełnego indeksu.
POL i ENG pozostają zablokowane zgodnie z poprzednim protokołem.
Zero prób provider, żadnego fit/freeze, produkcji ani dostępu ENG TEST.

## Wniosek o odrębną zgodę: R13 uzupełnienie brakujących poprzedników

Zakres maksymalny to **173 próby HTTP w PitchAPI, wyłącznie GET stats**
dla 173 konkretnych dojrzałych meczów z lokalnego `r13-reuse.json`
(`uncovered_candidate_identities`, 73 ESP, 34 GER, 66 ITA).
Nie wykonywać odczytów dla 57 odzyskanych, FRA, POL, ENG, indeksu, shots,
kartek ani 14 przyszłych rozliczeń. Nie przekraczać zakresu nawet przy
błędzie; jedna próba na ID, bez retry i redirect. Przerwać przy pierwszym
HTTP non-200, błędzie transportu/identity/clock; zachować wynik częściowy.
Wstępnie tempo max 1 / 2 s, oddzielny koszt i budżet od Step17; bez zmiany
istniejącego limitu. Brak podanej kwoty kosztu dodatkowego; wcześniejsza
deklaracja właściciela, że 0 EUR nie jest warunkiem, nie rozszerza
automatycznie zakresu poprzedniego ENG. Za zgodą właściciela wykorzystać
istniejący GitHub secret i już skonfigurowany publiczny klucz odbiorcy,
osobną trwałą rezerwację R13, owner-only manual workflow i wyłącznie
zaszyfrowany artefakt z wynikami, timestampem, hashami i oryginalnym
dowodem okresów (All/FirstHalf/SecondHalf) do lokalnej walidacji.
Właściciel nie potrzebuje nowego konta ani klucza API.

Pierwszeństwo ma dokładny hash prywatnego planu i jego weryfikacja przed
wysłaniem jakiegokolwiek GET. Nie dopisywać ID i nie rozszerzać planu,
gdy zmienią się cele; w razie utraty świeżości terminarza, nową próbę
prognoz ustalić osobno. Dane dojrzałych poprzedników można zachować
dla przyszłych okien po walidacji; nie odtwarzać prognoz po cutoffie.
Nie uruchamiać workflow przed odrębnym odbiorem jego kodu/warunków
i zakresem zgody. R13 nadal nieaktywny, produkcja bez zmian.


Korekta transkrypcji 20.12, 08:39: znak `7` zamiast `9` w SHA A7 odczytanym z oryginalnego zrzutu UserLAnd 00:55; błąd spowodował bezpieczny stop R13_A7_SHA_MISMATCH. Nie zmieniono prywatnych danych ani warunku dokładnej zgodności trzech pinów (lokalna kohorta, poprzedni receipt i przypięty plan). Rzeczywista weryfikacja nadal wymagana lokalnie. Brak dispatch/provider calls.
