# T15.3J — POL 2023/24: jednorazowe dokończenie nietkniętego sufiksu

27.12.2026 Europe/Warsaw. Zgoda właściciela: „Zatwierdzam T15.3J z limitem 296 zapytań oraz ograniczoną procedurą wznowienia po błędzie transportowym.” Dotyczy wyłącznie odebranego T15.3I SHA256 `2305298fb6025429ef72a2c00289a9beb8d492f28db472463b365f75d57557e4`, 284 wcześniej niezapytane szczegóły (11 × 25 + 9), 12 quota probes, hard cap 296, razem z H 317. H zakończony STOP: zachować 19 zaakceptowanych szczegółów i jedno niepotwierdzone transportowo zapytanie (wykluczenie bez retry). Zgoda nie dotyczy innych endpointów, sezonów, statystyk, składów, treningu ani PIT.

## Wykonanie

- Etap J nie uruchamia H od nowa i nie kasuje H ani siedmiu reviewed exclusions. Odtwarza dokładny plan I, porównuje SHA, źródłowe pokwitowania C/D/F/H, listy i inwentarz. Rzeczywista baza telefonu nadal wymaga weryfikacji przy starcie.
- Jednorazowy trwały marker `~/KB3/private/soccer-data/t15-3j-pol-oldest-suffix-20261227/approval.json` i istniejący współdzielony lock. Związanie istniejącego klucza z kontem, brak pending attempts/probes. Pierwsza wyjątkowa rezerwacja to tylko jeden nowy GET quota probe, gdy najnowsza próba globalna jest dokładnie wykluczoną H HTTP0; pełny dzienny headroom i numeryczny rolling headroom pierwszej partii. Brak zmian globalnego guardu lub usuwania wykluczeń. Po zaakceptowaniu probe dalsze rezerwacje wyłącznie zwykłym per-account guardem z dokładną listą siedmiu wykluczeń. Lokalnie 800/dobę UTC, 30/kroczące 60 s; dostawca 1000/dobę i 60/min z potwierdzonego świeżego pokwitowania. Pełny remaining-day headroom wymagany po każdym probe, świeży probe w każdej partii, 65 s przerwy poza lockiem.
- Rezerwacja w transakcji przed HTTP, walidacja źródeł i konkretnego endpointu, no redirect/no retry. STOP po dowolnym błędzie transportowym, HTTP, quota, clock, account lub drift; nie ponawiać ani tego samego requestu, ani J po markerze. Nieudana próba pozostaje w ledgerze. Audyt read-only z osobnym `--audit`, bez wywołań dostawcy; weryfikacja ostatniego prefixu i pełnego inwentarza przy COMPLETE, bez danych osobowych na stdout. Prywatne dane i klucz tylko na telefonie.
- Brak treningu i zmian modeli/produkcji, PIT cert 0, bez ingerencji w Step17, R13, T15.7 forward, T16.4.

## Dowody offline

198/198 testów (184 wcześniejsze + 14 nowych, 46.456 s; Python 3.12.16; ResourceWarning jako błąd). Nowe testy: pełny syntetyczny przebieg 296, 12 probes i audyt read-only, stop przy HTTP0 w pierwszym i drugim probe i detail, quota headroom, ordinary guard po probe, brak retry, drift starego pokwitowania/nietkniętego suffixu/pozostałego inwentarza, SHA i scope oraz okna czasowe. 31/31 zależności przypiętych zweryfikowane na GitHubie, bash syntax OK. Na urządzeniu tylko 14 nowych testów (poprzednia regresja już odebrana); przy samym audycie brak powtórki testów. Nie wykonano żadnych zapytań do Soccer Data Pro podczas przygotowania.

Executor commit `1d220f027c9ed3cbe21d7da4f817c434456ebce1` blob `a89363bed7898e50c19fdc9fb46d8df618c2ffd0`; tests commit `30974aa51eddf254b4b824e390deb268949a2b59` blob `ca042c21f5eb308f7e0d0c90bc795572ef303e9d`. Runner pin commit `298f168960e4acc9ac400b36ec7721da8b46bd3b`, blob `b15a771799dc1d7e251bbfab960d08bcc13bf831`.

## Polecenie właściciela

```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=298f168960e4acc9ac400b36ec7721da8b46bd3b
  state="$HOME/KB3/private/soccer-data/t15-3j-pol-oldest-suffix-20261227"

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3j_pol_oldest_suffix_execute.sh"

  gh api "repos/$repo/contents/research/t15/run_t15_3j_pol_oldest_suffix_execute.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"

  test "$(git hash-object "$f")" = \
    "b15a771799dc1d7e251bbfab960d08bcc13bf831"

  if [[ -e "$state" || -L "$state" ]]; then
    bash "$f" "$ref" --audit
  else
    bash "$f" "$ref"
    bash "$f" "$ref" --audit
  fi
)
```

Powtórne wywołanie powyższego bloku przy istnieniu markera uruchamia tylko audyt. Nie usuwać markera. Jeśli pobieranie plików GitHub przerwie się przed wykonaniem, stan nadal niepowstały i ponowne pobranie nie jest retry dostawcy. Jeśli J zacznie się i przerwie, tylko audyt; nie uruchamiać executora ponownie. Status obecnie EXECUTOR_READY_WAIT_OWNER_RUN; oczekujemy zrzutu realnego wyniku, COMPLETE dopiero po 296 próbach, 12 zaakceptowanych probes, 284 przyjętych szczegółach, exact history/inventory i zero naruszeń. Potencjalnie 915/918 z ID, nie jest to gwarancja. Brak nowych API calls z naszej sesji.

## Odbiór właściciela 27.12.2026 21:02 CET — STOP_TRANSPORT / REVIEW_REQUIRED

Zrzut terminala: 14/14 testów OK (188.700 s), bound plan SHA256 `2305298fb6025429ef72a2c00289a9beb8d492f28db472463b365f75d57557e4`, bound cap 296, batch 1/12 STOP HTTP_STOP. Oddzielny audyt read-only: INCOMPLETE_REVIEW_REQUIRED, 1 próba (pierwszy quota probe), 0 accepted probes, 0 completed batches, 0 accepted details, 0 new IDs. LAST_HTTP 0; quota day/min UNKNOWN; reviewed history exact False, final inventory exact False, original failed detail retried False, global guards unchanged True, prematch cert 0, no retry/stats/lineups/training/PIT. Brak dowodu poprawnego połączenia HTTP; kod transportu zamienia OSError/http.client.HTTPException na (0, [], b"") i nie zachowuje szczegółu wyjątku. Nie oznacza to potwierdzonego HTTP 429 ani 401, ani wyczerpania limitu. Brak nowych szczegółów — ostatni potwierdzony inwentarz I pozostaje 631/918, nie certyfikować go na podstawie J. Zachować marker i wszystkie ledger rows; ponowne polecenie to wyłącznie audit, nie retry. H 21 + J 1 = 22 z 317 pierwotnego pułapu; arytmetycznie 295 prób pozostało, natomiast nadal 284 details + 12 świeżych probes = 296, więc nie przenosić automatycznie zgody ani nie obchodzić budżetu; nowy plan i odrębna decyzja po rozpoznaniu przyczyny. Następny krok: diagnostyka DNS/TCP 443/TLS z właściwego UserLAnd, bez HTTP, klucza, zmian bazy i odblokowywania guardów. Następnie odczytowy audyt dokładnego nowego pokwitowania STOP i plan dalszego działania, ewentualnie poprawa obserwowalności błędu bez zmiany polityki. Do tego czasu zero kolejnych wywołań API.

27.12.2026 21:09 CET — ponowny audyt bez wywołań dostawcy nie zmienił wyniku. Diagnostyka właściciela: DNS/TCP/TLS OK TLSv1.3 (bez HTTP), nie potwierdza historycznej przyczyny. Dalsza procedura wyłącznie [T15.3K odczytowy plan i oddzielna zgoda](KB3_T15_3K_POL_PROBE_STOP_PLAN_2026-12-27.md). Zachować J STOP i marker.
