# T15.3L — POL 2023/24: jednorazowe dokończenie suffixu z diagnostyką transportu

27.12.2026 Europe/Warsaw. Zgoda właściciela: „Zatwierdzam T15.3L, maksymalnie 296 nowych zapytań, łączny budżet 318 prób oraz ograniczoną procedurę diagnostycznego wznowienia.” Związana z odebranym T15.3K SHA256 `118d998cba806318b5cd913c545b360e740af902aecb9b5cb6358281f664896a`, 284 dokładnie wcześniej niezapytane szczegóły (11×25+9), 12 quota probes, hard cap 296, poprzednie H/J 22, łączny 318 (+1 nad pierwotny projektowy 317). Globalne limity niezmienione.

## Wykonanie

- Ponownie obliczyć plan K i zweryfikować dokładny SHA, C/D/F/H/J receipt anchors, exact 8 reviewed exclusions, zachowane źródła i inwentarz. H/J nie uruchamiać ponownie i nie usuwać ich markerów lub pokwitowań; J failed probe pozostaje historyczny. L zapisuje prywatny marker `~/KB3/private/soccer-data/t15-3l-pol-oldest-suffix-20261227/approval.json` przed HTTP. No retry, one-use. Shared account LOCK, bound existing key, pending 0/0, local 800 UTC day / 30 rolling 60s, provider 1000/day/60 minute fresh receipt; full remaining-day headroom. 
- Dokładnie pierwszy nowy quota GET jest dopuszczony mimo ostatniego exact J HTTP0, tylko pod warunkiem zgodnego K scope i globalnych numeric guardów; nie usuwać żadnego unresolved row. Po poprawnym probe zwykły per-account guard z dokładnie ośmioma reviewed rows. Każda partia świeży probe i 65 s między partiami poza lockiem. STOP na transport/HTTP/quota/clock/source/account/drift. Każda rezerwacja w transakcji przed wysłaniem, weryfikacja źródeł, nie więcej niż 296. Bez zmiany polityki ogólnej i bez ponawiania poprzednich failed details.
- Nowy lokalny transport używa tego samego hosta, metody GET, nagłówków, timeout 20 s, cap odczytu, SNI i standardowego sprawdzania certyfikatu TLS, bez redirect/implicit reconnect lub retry. Jeśli transport rzuci OSError albo HTTPException, wypisuje tylko allowlisted etap (CONNECTION_SETUP, DNS, DNS_TCP_CONNECT, TLS_HANDSHAKE, REQUEST_SEND, RESPONSE_HEADERS, RESPONSE_BODY), klasę wyjątku i ograniczony numeryczny errno, nigdy tekst wyjątku, endpoint ID, klucz lub zawartość odpowiedzi. Zwraca jak stary transport status0/empty body, zapisuje normalny failed receipt, następnie prywatny trwały `transport-stop.json` związany z approval/attempt/receipt. Odczytowy audyt weryfikuje powiązanie i allowlist, pokazuje obserwację. Jeżeli proces zostanie przerwany przed zapisaniem sidecar, diagnostyka może być niedostępna; nie oznacza to poprawnego HTTP ani uprawnienia do retry.
- Odczytowy audyt COMPLETE weryfikuje pełną nową listę pokwitowań i odtwarza K/J/H/G/F inwentarz; incomplete nie certyfikuje całości. Brak treningu, PIT, zmian produkcyjnych, statystyk/składów, Step17/R13/T15.7 forward/T16.4. 

## Dowody offline

229/229 testów (211 wcześniejszych + 18 nowych, 57.451 s; Python 3.12.16; ResourceWarning jako błąd). Nowe testy: synthetic SQLite exact 296/12/284, cumulative 318, pierwsza i kolejna przerwana partia, diagnostic sidecar i tamper, brak retry, normalny guard po probe, day/minute/expiry, drift plan/inwentarza/ledger, no secret, distinct stages, standard verified TLS context/SNI. Transport testowany przez mock, nie wywołano dostawcy. 35/35 pins zweryfikowane, bash syntax OK. Na telefonie tylko 18 nowych testów; wcześniejsze 211 już przeszły. Sam read-only audit bez powtarzania testów. 
Executor commit `135d71bbd5bc0b136a673ff473e3fde765f5d54f`, blob `9aa1daea2f4c869e7859057e996fcad0f19b1be4`; tests commit `34a66fc4addbcec2346922214c90b70d6c8695b1`, blob `921f0c935a8f07759671bbb3ccd9c2ccc2284b60`. Runner pin commit `f09fc66d278ec98aacf9b17b32acb8a0da3a3dc9`, blob `fac35407f85510481b4a415c92a8ce8f261e4c35`.

## Polecenie właściciela

```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=f09fc66d278ec98aacf9b17b32acb8a0da3a3dc9
  state="$HOME/KB3/private/soccer-data/t15-3l-pol-oldest-suffix-20261227"

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3l_pol_oldest_suffix_execute.sh"

  gh api "repos/$repo/contents/research/t15/run_t15_3l_pol_oldest_suffix_execute.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"

  test "$(git hash-object "$f")" = \
    "fac35407f85510481b4a415c92a8ce8f261e4c35"

  if [[ -e "$state" || -L "$state" ]]; then
    bash "$f" "$ref" --audit
  else
    bash "$f" "$ref"
    bash "$f" "$ref" --audit
  fi
)
```

Jeśli pobranie GitHub przerwie się przed markerem, można powtórzyć blok (bez retry do dostawcy); po powstaniu markera ponowny blok wyłącznie read-only audit. Nie kasować stanu. Jeżeli STOP transportowy, prześlij także linię T15_3L_EXEC_TRANSPORT_STOP_STAGE / audyt T15_3L_EXEC_TRANSPORT_DIAGNOSTIC. Oczekiwane COMPLETE po 296 próbach, 12 zaakceptowanych probes, 284 details, cumulative attempts 318, history/inventory exact True, global guards unchanged, PIT cert0. Potencjalnie 915/918 native ID, nie gwarancja. W trakcie przygotowania zero nowych provider calls. EXECUTOR_READY_WAIT_OWNER_RUN.
