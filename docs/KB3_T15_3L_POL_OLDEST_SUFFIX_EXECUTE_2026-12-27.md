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

## Odbiór właściciela 27.12.2026 22:42 CET — COMPLETE / INDEPENDENT READ_ONLY_AUDIT_PASS / APPROVAL_USED

Zrzut UserLAnd właściciela, w tym osobne `T15_3L_EXEC_READ_ONLY_NO_PROVIDER_CALLS`, `T15_3L_EXEC_STATUS COMPLETE`, exact SHA `118d998cba806318b5cd913c545b360e740af902aecb9b5cb6358281f664896a`. 296/296 prób, 12/12 accepted probes i completed batches, 284/284 accepted details/native referee IDs, 0 missing, 0 name/text-only, 19 distinct; nowe exact pairs fouls/yellow/red 0/282/284, yellow/red 19 distinct, 19 >=2, 19 >=5, 14 >=10. Cumulative attempts H/J/L 318/318. Pełny inwentarz: 2023/24 304/306 native ID, 19 distinct, pairs 0/302/304; 2024/25 306/306 ID, 26 distinct, pairs 2/301/306; 2025/26 305/306 ID, 23 distinct, pairs 225/302/305. TOTAL 915/918 ID (99.67%), 29 distinct, pairs 227/905/915. Total support (pairs/distinct/≥2/≥5/≥10): fouls 227/22/21/16/13, yellow 905/29/25/21/19, red 915/29/25/21/20. Ostatnie receipt provider day 367/minute 50 (historyczne, nie świeża quota), last HTTP 200; reviewed history exact True, final inventory exact True, transport diagnostic NONE NONE NONE, original failed detail retried False, global guards unchanged True, prematch cert0, no retry/stats/lineups/training/PIT certification True. Brak nowej awarii transportowej. Na zrzucie nie widać wcześniejszego podsumowania 18 testów urządzenia; COMPLETE i pinned launcher świadczą o przejściu bramki uruchomienia, nie podawać nieznanego runtime. Etap T15.3 historyczny POL kwalifikowany zamknięty; nie ponawiać endpointów, 3 pozostałe bez ID nie są zgodą na dodatkowe GET. Wciąż brak certified prematch assignment, zatem 915 ID nie oznacza PIT ani przewagi prognostycznej. Następny proponowany odrębny etap aktualizacji istniejącego T15.4 po backfill (roboczo T15.4B), read-only, bez provider calls, zachować split/cutoff/maturity, odrębne EVENT_PROXY i OBSERVED_HISTORY; dopiero potem prerejestrowany sparowany benchmark żółtych kartek, red osobno, wcześniejszy T15.6 NO-GO nadal wiążący. T15.8 nadal panel real freeze; T15.7 forward czeka na terminy i zgody. Zero nowych zgód po L.
