# KB3 — T15.3H: kontrolowane uzupełnienie sędziów POL 2023/24
**27.12.2026 (Europe/Warsaw). Status: STOP_TRANSPORT / PREFIX_AUDITED / WAIT_RECOVERY_PLAN.** Właściciel: „Zatwierdzam” w odpowiedzi na pytanie o maks. 317 prób Soccer Data Pro wyłącznie dla zweryfikowanego planu 2023/24 bez ponawiania nieudanych zapytań. [Odbiór T15.3G](KB3_T15_3G_POL_OLDEST_SEASON_PLAN_2026-12-27.md).

## Ścisły zakres zgody
- Exact plan SHA256 `757014c3254b73daa100da66fcbb28b1c800674a6e852207a18d2e6018503ede`, planner reference `baf2102194c8ac063fc80c1c4e518a983f25e8d1`. Approval SHA256 `f993fd7430f74a05d622aca61592573395d0e3a493664498ca36a6e82d858871`.
- 304 nowych native details, 13 fresh quota probes, 12 partii po 25+1 i ostatnia 4+1; cap 317 obejmuje wszystkie próby, włącznie z błędami. Kolejność całego kwalifikowanego sezonu, bez cache replay, stats, lineups, replacement, retries, innych sezonów i lig. Potencjalnie 0/302/304 nowych exact pairs (faule/żółte/czerwone); do 916/918 native ID (99,8%) oraz 227/906/916 par ogółem przy pełnej dostępności ID. Nie gwarancja dostępności ani poprawy modelu.
- Wykonawca ponownie wylicza G w spójnym snapshot i porównuje dokładny SHA, odtwarza F/D/C anchors, 317 receipt pins F, 286 D oraz 6 reviewed exclusions; shared lock, durable one-use marker, ledger reservations przed HTTP, append-only raw/receipts/checkpoints, binding istniejącego klucza. Przed każdą partią weryfikacja historycznego anchor, zaakceptowanego prefixu, pełnej inwentaryzacji z odtworzeniem stanu G i F (wyłącznie zaakceptowane targety H mogą różnić się od G), limitów 800 UTC day / 30 rolling min i fresh quota 1000/60 dostawcy. Pełny pozostały cap musi mieścić się w headroom. 65 s przerwy poza lock między partiami. Przerwanie, drift, brak quota, HTTP lub niezaakceptowana odpowiedź = STOP. Nie wznawiać tej samej zgody. Nie publikować ID, nazw, kluczy, raw payload. Local reservations 317 w chwili G, nie aktualna quota.
- Brak treningu, PIT/prematch certification, zmian guardów, R13/P0, T15.7 forward, T16.4, Step17, championów, ENG TEST. Sam historyczny profil nie stanowi dowodu jakości modelu.

## Gotowość wykonawcy (offline)
Runner commit `857332c04e50b809e4d67cb2d503e539aa477ccb`, blob `209681d7d762c85c3382224440933f7c1e00bca1`, 41/41 zależności verified. 170/170 testów lokalnych PASS (151 regresji + 19 nowych, 34.451 s, Python 3.12.16 z ostrzeżeniami ResourceWarning jako error; brak ostrzeżeń w tym uruchomieniu). Fake HTTP / SQLite ledger: pełne 317, last 5, stop HTTP, brak headroom, expiry, drift i one-use, read-only audit, name-only bez przypisania ID, odtworzenie G i F, niezmienione inne sezony. Początkowo dwie asercje testowe celowały w nowy sezon zamiast niezmienianego; skorygowano wyłącznie scenariusze testowe i pełna regresja PASS. 0 rzeczywistych HTTP do dostawcy w środowisku asystenta. Wcześniejsze pliki i zatwierdzone plany niezmienione.

## Uruchomienie właściciela
```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=857332c04e50b809e4d67cb2d503e539aa477ccb
  state="$HOME/KB3/private/soccer-data/t15-3h-pol-oldest-season-20261227"

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3h_pol_oldest_season_execute.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_3h_pol_oldest_season_execute.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = "209681d7d762c85c3382224440933f7c1e00bca1"

  if [[ -e "$state" || -L "$state" ]]; then
    bash "$f" "$ref" --audit
  else
    bash "$f" "$ref"
    bash "$f" "$ref" --audit
  fi
)
```
Pierwszy start wykonuje rzeczywiste wywołania tylko po walidacji planu i guardów. Kolejny start istniejącego markera wyłącznie read-only audit. Jeżeli pobranie kodu GitHub się nie powiedzie przed powstaniem markera można bezpiecznie ponowić komendę, ale NIE usuwać markera ani zmieniać zatwierdzonego planu. W razie STOP/interrupt z markerem potrzebny odczyt audit, nie retry. `T15_3H_EXEC_STATUS COMPLETE`, 317 attempts, 13 accepted probes, 13 completed batches, 304 accepted details, `FINAL_INVENTORY_EXACT True`, reviewed history exact True, actual shape/support i ostatnia quota; brak certyfikowanej prematch assignment. Nie uznawać za zakończone przed właścicielskim rzeczywistym terminal receipt. Po odbiorze ocenić całą historię i zaprojektować rolling multi-season z prerejestrowanym benchmarkiem kartek; nie powtarzać T15.5/6 bez nowego uzasadnienia. Nie dokładać 2 niedostępnych rekordów na siłę.


## Odbiór częściowy — 27.12.2026, 18:51 CET: STOP, wymagany audyt
Dowód: zrzut terminala właściciela (102322.jpg). **STOP_HTTP / WAIT_READ_ONLY_PREFIX_AUDIT; nie COMPLETE.** 170/170 tests OK (767.649 s), BOUND_PLAN_SHA256 zgodny, BOUND_HTTP_CAP 317, BATCH_START 1 13, następnie `T15_3H_EXEC_STOP HTTP_STOP`. Oznacza niezaakceptowany HTTP (w tym status 0 transportowy); dokładny status i liczba prób/probes/details nieznane, nie zgadywać. Marker one-use utworzony, nie usuwać i nie ponawiać tej samej zgody. Nie twierdzić, że zużyto cały cap lub że nic nie zapisano. Dotychczasowe dowody F/G pozostają, H ma status nierozstrzygniętego prefixu. Brak dowodu jakiegokolwiek nowego treningu/cert/zmian produkcji.

Szybszy odczyt: wyłącznie launcher audytu tego samego przypiętego kodu H, bez ponawiania 170 testów (już PASS na właścicielu), 26/26 runtime pins verified; `bash -n` i 2 lokalne testy syntetyczne STOP/partial/no restart PASS. Commit `bfcff430da9937655056c6164c5366c0d8678442`, blob `7b540fdba2891aad74688928dbad446fd090dcda`. No provider calls, no private writes, no retry. 
```bash
(
  set -euo pipefail
  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=bfcff430da9937655056c6164c5366c0d8678442
  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT
  f="$d/run_t15_3h_pol_stop_audit.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_3h_pol_stop_audit.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = "7b540fdba2891aad74688928dbad446fd090dcda"
  bash "$f"
)
```
Oczekiwane `T15_3H_EXEC_READ_ONLY_NO_PROVIDER_CALLS`, `STATUS INCOMPLETE_REVIEW_REQUIRED`, attempts/accepted probes/details, last HTTP i last accepted quota, reviewed history exact. Kod wyjścia 1 oczekiwany przy niekompletnym stanie. Nie wykonywać nowego planu do czasu odbioru audytu; możliwa tylko osobna decyzja po rozpoznaniu dokładnego statusu i wykorzystanego prefixu, bez retry starego endpointu. Nie zmieniać globalnych zabezpieczeń.


## Odbiór audytu — 27.12.2026, 19:22 CET
Dowód: zrzut właściciela (102323.jpg), `T15_3H_EXEC_READ_ONLY_NO_PROVIDER_CALLS`, `INCOMPLETE_REVIEW_REQUIRED`, SHA zgodny. **STOP_TRANSPORT / PREFIX_AUDITED / WAIT_RECOVERY_PLAN**.
- 21 prób: 1 zaakceptowany probe + 19/19 zaakceptowanych details z native referee ID (13 distinct, 0 missing/name-only) + 1 ostatnia niezaakceptowana próba; 0 zakończonych partii. New exact pairs 0 fouls/19 yellow/19 red (obie kartki 13 distinct, 5 >=2, 0 >=5/10). Łącznie arytmetycznie po 19 nowych ID 631/918, yellow 623, red 631, fouls 227; pełna inwentaryzacja wciąż do potwierdzenia po review.
- LAST_HTTP 0: transport nie zwrócił odpowiedzi HTTP; nie dowód wyczerpania quota ani konkretnego problemu sieciowego. Ostatnie *zaakceptowane* liczniki 663/day, 40/min, nie bieżące. REVIEWED_HISTORY_EXACT False i FINAL_INVENTORY_EXACT False — istnieje nowy nierozstrzygnięty wpis, audyt H nie certyfikuje pełnego inventory. GLOBAL_GUARDS_UNCHANGED True, 0 prematch cert, no retry/stats/lineups/training/PIT. Brak pełnego COMPLETE, marker nie usuwać.
- Proponowany T15.3I: odczytowy plan dokończenia wyłącznie wcześniej niezapytanej końcówki z oryginalnego H (304 - 19 accepted - 1 failed = 284 potencjalne details), 12 fresh quota probes, hipotetyczny cap 296 (21 + 296 = 317 pierwotnego budżetu arytmetycznie). Przed jakąkolwiek zgodą trzeba w spójnej bazie potwierdzić dokładnie jeden nowy unresolved transport receipt, brak innych driftów, pełny zaakceptowany prefix i dokładne oryginalne wykluczenia, endpoint failure trwale wykluczony bez retry, brak substitutions. Plan SHA i exact cap dopiero po read-only. Nie wznawiać H, nie uznawać pozostałego budżetu za automatyczną zgodę. Bez nowych provider calls i zmian guardów; ewentualne wykonanie pod osobną zgodą i nowym one-use markerem.
