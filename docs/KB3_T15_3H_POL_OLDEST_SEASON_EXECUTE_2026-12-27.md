# KB3 — T15.3H: kontrolowane uzupełnienie sędziów POL 2023/24
**27.12.2026 (Europe/Warsaw). Status: APPROVED_BOUND_EXECUTOR_READY / WAIT_OWNER_EXECUTION_RECEIPT.** Właściciel: „Zatwierdzam” w odpowiedzi na pytanie o maks. 317 prób Soccer Data Pro wyłącznie dla zweryfikowanego planu 2023/24 bez ponawiania nieudanych zapytań. [Odbiór T15.3G](KB3_T15_3G_POL_OLDEST_SEASON_PLAN_2026-12-27.md).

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
