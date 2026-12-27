# KB3 — T15.3F: kontrolowane uzupełnienie sędziów POL 2024/25
**27.12.2026 (Europe/Warsaw). Status: APPROVED_BOUND_EXECUTOR_READY / WAIT_OWNER_EXECUTION_RECEIPT.** Właściciel: „Zatwierdzam” w odpowiedzi na pytanie o maks. 317 prób Soccer Data Pro wyłącznie dla zweryfikowanego planu 2024/25 bez ponawiania nieudanych zapytań. [Odbiór T15.3E](KB3_T15_3E_POL_OLDER_SEASON_PLAN_2026-12-27.md).

## Ścisły zakres zgody
- Exact plan SHA256 `aa59e8d0ac66a8abcba1ef35c39fb8622c7204194c00e42e76cfe57eea40c950`, planner reference `7474a4155087deabf55cce88440b97adafc6d6e8`. Approval SHA256 `9fae865dc48917d3c442bbb34a226ffcbb73318fbfb10bed5cc6274e5f2236df`.
- 304 nowych native details, 13 fresh quota probes, 12 partii po 25+1 i ostatnia 4+1; cap 317 obejmuje wszystkie próby, włącznie z błędami. Kolejność całego kwalifikowanego sezonu, bez cache replay, stats, lineups, replacement, retries, innych sezonów i lig. Potencjalnie 1/299/304 nowych exact pairs (faule/żółte/czerwone); nie gwarancja dostępności ID ani poprawy modelu.
- Wykonawca ponownie wylicza plan E w spójnym snapshot i porównuje dokładny SHA, odtwarza D/C anchor, 286 receipt pins D i 6 reviewed exclusions; stosuje shared lock, durable one-use marker, ledger reservations przed HTTP, append-only raw/receipts/checkpoints, binding istniejącego klucza. Przed każdą partią weryfikacja historycznego anchor, zaakceptowanego prefixu, pełnej inwentaryzacji z odtworzeniem stanu E (wyłącznie zaobserwowane zaakceptowane targety mogą różnić się od E), limitów lokalnych 800 UTC day / 30 rolling min i fresh quota 1000/60 dostawcy. Pełny pozostały cap musi mieścić się w headroom. 65 s przerwy poza lock między partiami. Przerwanie, drift, brak quota, HTTP lub niezaakceptowana odpowiedź = STOP. Nie wznawiać tej samej zgody; marker zabezpiecza przed powtórzeniem. Po ostatniej partii read-only audyt, w tym final inventory restored hash. Nie publikować ID, nazw, kluczy, raw payload.
- Brak treningu, PIT/prematch certification, zmian guardów, R13/P0, T15.7 forward, T16.4, Step17, championów, ENG TEST. Sam historyczny profil nie stanowi dowodu jakości modelu.

## Gotowość wykonawcy (offline)
Runner commit `759efcf9ef82ad4faa0cffcebaf1054c88f334a8`, blob `58ceed15bb50c1221fc986fe60275b7ced7da423`, 37/37 zależności verified. 133/133 testów lokalnych PASS (116 regresji + 17 nowych, 17.688 s, Python 3.12.16 z ostrzeżeniami ResourceWarning jako error; brak ostrzeżeń w tym uruchomieniu). Fake HTTP / SQLite ledger: pełne 317, prawidłowe ostatnie 5, błędy HTTP, stop przy brakującym headroom, expiry, drift, próba restartu, read-only audit, name-only bez przypisania ID, final inventory i drift między batchami. Nie wykonano żadnych rzeczywistych HTTP do dostawcy w środowisku asystenta. Dwie poprawki tylko w testach D/E, jawne closing(SQLite) — `1040526ba945760b18e609b1e393adfda44305a8` i `1687128b32e572ba304ea370c9b0f7b4a543559b`; wcześniej przypięty kod i plan E niezmienione.

## Uruchomienie właściciela
```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=759efcf9ef82ad4faa0cffcebaf1054c88f334a8
  state="$HOME/KB3/private/soccer-data/t15-3f-pol-older-season-20261227"

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3f_pol_older_season_execute.sh"
  gh api "repos/$repo/contents/research/t15/run_t15_3f_pol_older_season_execute.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"
  test "$(git hash-object "$f")" = "58ceed15bb50c1221fc986fe60275b7ced7da423"

  if [[ -e "$state" || -L "$state" ]]; then
    bash "$f" "$ref" --audit
  else
    bash "$f" "$ref"
    bash "$f" "$ref" --audit
  fi
)
```
Pierwszy start wykonuje rzeczywiste wywołania tylko po walidacji planu i guardów. Kolejny start istniejącego markera wyłącznie read-only audit. Jeżeli pobranie kodu GitHub się nie powiedzie przed powstaniem markera można bezpiecznie ponowić komendę, ale NIE usuwać markera ani zmieniać zatwierdzonego planu. W razie STOP/interrupt z markerem potrzebny odczyt audit, nie retry. `T15_3F_EXEC_STATUS COMPLETE`, 317 attempts, 13 accepted probes, 13 completed batches, 304 accepted details, `FINAL_INVENTORY_EXACT True`, reviewed history exact True, actual shape/support i ostatnia quota; brak certyfikowanej prematch assignment. Nie uznawać za zakończone przed właścicielskim rzeczywistym terminal receipt. Po odbiorze ocenić pokrycie i sens dalszego rozszerzenia 2023/24 (oddzielny plan i zgoda) oraz przygotować benchmark kartek; nie powtarzać T15.5/6 bez nowego prerejestrowanego protokołu.
