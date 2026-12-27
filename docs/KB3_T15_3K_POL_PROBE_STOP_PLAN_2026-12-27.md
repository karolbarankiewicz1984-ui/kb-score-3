# T15.3K — POL 2023/24: diagnostyka i plan odczytowy po J STOP

27.12.2026 21:09 CET: zrzut właściciela z UserLAnd — ponowny read-only audit J potwierdza INCOMPLETE_REVIEW_REQUIRED, 1 próba, 0 accepted probes/details/batches, HTTP0, no provider calls, global guards unchanged. W tej samej sesji DNS: OK, TCP: OK, TLS: OK, PROTOCOL: TLSv1.3 dla api.soccer-data.co, bez HTTP i bez klucza. Jest to chwilowy dowód rozwiązywania nazwy, połączenia do portu 443 i weryfikowanej sesji TLS, nie dowód odpowiedzi HTTP ani dostępnego quota; wcześniejszy transport nie logował typu/etapu wyjątku. Nie stwierdzać przyczyny definitywnie.

## Zakres K — zero nowych wywołań dostawcy

- Odtworzenie markerów J/H oraz C/D/F i źródłowych pinów, dokładnie jeden J quota-probe transport STOP (status0, digest empty, bez raw/observation/checkpoint/retry), 0 zaakceptowanych probe/detail, dokładnie siedem wcześniejszych reviewed rows + jeden nowy J failed probe. Ponieważ quota probe jest współdzielonym endpointem, dowód wiąże go z konkretnym attempt/receipt/approval; nie wykluczać innych historycznych poprawnych quota checks ani nie zmieniać ledgera.
- Weryfikacja rzeczywistego inwentarza przez J (0 accepted J) oraz H/G/F restore, dokładnie ten sam nietknięty suffix 284 targetów J; żadnego ponawiania H failed detail ani starych faz. Propozycja 11×25+9 szczegółów i 12 nowych quota probes = 296 prób. H/J 21+1=22 już zużyte, 22+296=318, o 1 ponad pierwotny 317; z niego pozostało 295. Nie przenosić automatycznie zgody: wymagana oddzielna zgoda właściciela na dokładny nowy plan SHA i podniesienie tego projektowego łącznego pułapu o 1. Globalne limity 800 UTC day / 30 rolling minute bez zmian; dostawca quota unknown/no fresh probe.
- K mode=ro/query_only + BEGIN, no HTTP/providers/private writes, no retry/guard changes/training/production/PIT. Weryfikacja numeric remaining day/first minute, account/pending/latest exact J failure, exact reviewed history; zwykły guard pozostaje False. Oczekiwany status przy zgodnych prerequisites `BLOCKED_SEPARATE_SCOPED_GUARD_AND_BUDGET_APPROVAL_REQUIRED`, inaczej STOP/other review. Żadna zgoda na L jeszcze nie udzielona.
- T15.3L dopiero po odczycie rzeczywistego SHA i nowej zgodzie: przyszły wykonawca ma wyizolować pierwszy świeży kontrolny probe z bezpieczną obserwowalnością etapów transportu (klasa wyjątku/etap, bez klucza/treści odpowiedzi), nie ponawiać nieudanego requestu, globalne zabezpieczenia bez zmian, dalsze partie tylko po poprawnym świeżym quota i ordinary guard z dokładnie ośmioma reviewed rows. Nie zakładać, że udany TLS gwarantuje HTTP. Brak zmian Step17, R13, T15.7 forward, T16.4 i championów.

## Implementacja, testy i odbiór

Planer commit `a5fa990c8f2144186ef5d9e4168155320088645d`, blob `b5655eb6457a8874c1f7d14635c03bd028a7239e`; tests commit `add9759f20d69b4fe7f64110918b1f37bf19d4ef`, blob `c403aeac1bfbe4a79495340bef61fbdb7411ecb8`. 211/211 testów offline (198 wcześniejszych + 13 nowych, 50.296 s, ResourceWarning jako błąd); syntetyczny rzeczywisty SQLite J STOP i weryfikacja budżetu, dokładnego suffixu, receipt drift, pending/unresolved, headroom, read-only oraz inwentarza. 33/33 przypięte zależności verified na GitHubie, bash syntax OK. Przypięty runner commit `a253779a2f95c75eae310ac9cd94b930dfb79189`, blob `8a7cdd6440d261cc5f220d87f091258a0b46d94a`. Na telefonie tylko 13 nowych testów; wcześniejsze 198 testów już przeszły offline i w poprzednich odbiorach na urządzeniu. Rzeczywista baza nie była jeszcze odczytana przez K.

```bash
(
  set -euo pipefail

  repo=karolbarankiewicz1984-ui/kb-score-3
  ref=a253779a2f95c75eae310ac9cd94b930dfb79189

  d=$(mktemp -d)
  trap 'rm -rf -- "$d"' EXIT

  f="$d/run_t15_3k_pol_probe_stop_plan.sh"

  gh api "repos/$repo/contents/research/t15/run_t15_3k_pol_probe_stop_plan.sh?ref=$ref" \
    --jq .content | base64 -d > "$f"

  test "$(git hash-object "$f")" = \
    "8a7cdd6440d261cc5f220d87f091258a0b46d94a"

  bash "$f" "$ref"
)
```

Oczekujemy 13 testów OK, H/J stop and prior inventory True, J 1/0/0, exact reviewed history 8, 284 targets, 12 probes, proposed cap 296, cumulative cap 318, extra +1, actual plan SHA256, ordinary guard False, scoped prerequisites state, authorized HTTP 0, prematch cert 0, read-only PASS. Odbiór właściciela oczekiwany. Nie wysyłać żadnych zapytań API w K.

## Odbiór właściciela 27.12.2026 21:53 CET — PLAN_VERIFIED / WAIT_SCOPED_GUARD_AND_BUDGET_APPROVAL

Zrzut terminala UserLAnd właściciela: 13/13 testów OK (156.639 s), H/J stop and prior inventory verified True, J 1 attempt, 0 accepted probes/details, reviewed history exact prior plus failures True, 8 reviewed exclusions, transport owner DNS/TCP/TLS OK HTTP not verified. Rzeczywisty SHA256 planu `118d998cba806318b5cd913c545b360e740af902aecb9b5cb6358281f664896a`. Inwentarz 631/918 native ID, 29 distinct, pairs fouls/yellow/red 227/623/631. 284 dokładnie te same wcześniej niezapytane details (11×25 + 9), 12 quota probes, proposed HTTP cap 296, previous attempts 22, original total cap 317, proposed cumulative cap 318 (+1). Potential additional pairs 0/282/284; 915/918 ceiling native ID jeśli wszystkie poprawne, nie gwarancja. Konto związane, pending attempts/probes 0/0, day reservations 339/800, rolling reservations 0/30, full plan day headroom True, first batch numeric headroom True. Latest attempt HTTP0, latest separate probe HTTP200, provider remaining UNKNOWN_NO_FRESH_PROBE. Ordinary history guard False, scoped recovery prerequisites True, authorized HTTP0, prematch cert0; status `BLOCKED_SEPARATE_SCOPED_GUARD_AND_BUDGET_APPROVAL_REQUIRED`, read-only PASS bez provider calls, private writes, retry, guard changes, training/PIT. T15.3K odebrany, żadne pobranie nie autoryzowane. L wymaga osobnego zatwierdzenia dokładnie SHA/cap 296, 318 łącznego budżetu (+1) i ograniczonego pierwszego nowego probe z obserwowalnością transport-stage mimo ostatniego HTTP0. Po tym probe dalsze partie tylko po poprawnym świeżym quota i ordinary guard z ośmioma reviewed rows. Nie ponawiać H/J ani ich failed requests, nie ruszać markerów ani limitów globalnych.
