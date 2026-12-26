# T15.3B STOP REVIEW — 26.12.2026

**READ-ONLY ONLY / OWNER HTTP_STOP / PARTIAL / APPROVAL USED / NO NEW HTTP AUTHORIZED.**

**26.12.2026 13:16 CET — T15.3B OWNER HTTP_STOP / PARTIAL / APPROVAL USED / STOP REVIEW OFFLINE PASS / REAL READ-ONLY AUDIT PENDING.** Zrzut terminala właściciela, ref `90c507ca0acd75fc7ef508e72068dc978792f8da`, runner blob `ef0e6cfe3c1032001c67b0157da60b11d1a6ee75`: 53/53 tests OK, BOUND_PLAN_SHA256 `d92c7f7f2fc252df99deab3dcf240cf8f92ca197f87145371b21e015b0d28784`, BOUND_HTTP_CAP 28, ATTEMPTS 18, STOP HTTP_STOP. NIE COMPLETE; kod HTTP, raw/checkpoint/receipt, liczba ID/profile pairs, faktyczna kwota dostawcy nieznane przed audytem. Z konstrukcji executor oczekiwany prefix 1 quota + 16 accepted details + 1 rejected detail, 10 pozostałych endpointów niewysłanych w ramach tej akceptacji; nie uznać za zweryfikowane bez odczytu. 18 to lokalne rezerwacje prób, nie dowód 18 rozliczonych przez dostawcę; stare approval jest zużyte i nie wolno go ponawiać ani uruchamiać suffix samodzielnie. T15.3B STOP REVIEW: wyłącznie mode=ro/query_only ten sam marker/read-only proof chain; sprawdzenie prefix i accepted SHA/receipt/quota/identity, status i czasy ostatniego failed receipt, digest format (raw nie zachowano, nie deklarować ponownej weryfikacji raw), Retry-After jeśli zapisany, dokładny stary 5 unresolved + nowy failure, niezapytany suffix i ewentualna inna historia; żadnego odczytu klucza ani provider calls. 0 nowych autorizowanych HTTP, guard pozostaje blokujący, zero retry/guard changes/training. 6 nowych testów, 196/196 łącznie offline PASS, runner 59 testów, realne bytes oczekują UserLAnd. Nie zatrzymywać P0/R13, nie ruszać ENG TEST/HOLDOUT50 ani T16.4. [Dokumentacja](KB3_T15_3B_STOP_REVIEW_2026-12-26.md).

## Kontrakt
- Nie uruchamiać ponownie T15.3B executor, nawet jeśli pierwotny cap nie został wyczerpany. Nie uznawać tej samej zgody za zgodę na inny plan.
- Odczyt transakcyjny SQLite mode=ro i query_only. Wymaga exact approval marker, plan SHA, dotychczasowe source history i list/coverage pins, exact attempts prefix, 16 wcześniej przyjętych detail przy 18 attempts (jeśli niezgodne STOP), weryfikuje zachowane pokwitowania i raw SHA przyjętych szczegółów. Ostatnie rejection: HTTP_STOP status !=200, status 0 oznacza transport bez HTTP response; receipt identity/digest format/clock, nie ma raw do ponownego hash. Retry_not_before jeżeli zapisany. Nigdy nie wypisywać endpointów, ID sędziego, raw, kluczy.
- Raport rozdziela 10 potencjalnych endpointów suffix w ramach starego approval od tych, które mają historię gdzie indziej. Nie powstaje nowy plan wykonawczy niedopuszczony do zatwierdzenia; obecna kwota UNKNOWN_NO_FRESH_PROBE. Last accepted quota jest historyczna. Nowy i wcześniejsze unresolved pozostają dokładnie w ledgerze bez modyfikacji.
- Kolejna decyzja dopiero po odczycie kodu HTTP i dostępności: status 0/429/5xx/401/403/404 itp. wymaga właściwej recenzji, nie automatycznego retry. Żaden przypadek nie waivuje guardów. Nie wolno zamaskować błędnego wiersza lub usunąć spent attempts.

## Piny offline

- `research/t15/kb3_t15_3b_stop_review.py` blob `7887afd05e2816766040389eb9e49d26e1f01077`.
- `tests/test_t15_3b_stop_review.py` blob `76cc0dda5afe41de53e694cdb03b7759fe81f29d`.
- `research/t15/run_t15_3b_stop_review_readonly.sh` blob `e0602c1b2f84d3c49ec728d99c533893dbb09a77`.
- 6 nowych testów: fake 429/0/503 stop, no network/bytes unchanged, dodatkowa historia suffix, drift failed receipt i wrong prefix. 196/196 łącznie offline PASS, runner 59 testów. Rzeczywiste prywatne bajty oczekują odczytu właściciela.

