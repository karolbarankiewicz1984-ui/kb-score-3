# T03 — rozdzielenie ksiąg, świeży odczyt 23.12.2026

**T03_LEDGER_RECONCILIATION_COMPLETE_READ_ONLY (23.12, 11:53 CET).** Historyczne statusy częściowe w poniższym zapisie zachowane; aktualny odbiór na końcu. Ciągłość P0 i nierozliczone rynki pozostają otwarte. T04 zakończony jako odczytowy audyt, [odbiór](KB3_T04_A7_LOCAL_RECEIPT_DELTA_2026-12-23.md), nie awans modelu. Następny krok wg backlogu: uzgodnić tożsamość ksiąg, nie sumować ich. Dane poniżej to najnowsze opublikowane publiczne receipty widoczne w katalogach GitHub przy odczycie 23.12, nie live z telefonu. Bez ponawiania workflow, dostępu do klucza, sport API, treningu czy TEST.

| Księga | Dowód/UTC | Jednostka i wynik | Status |
|---|---|---|---|
| M0-720 8 lig | [settle receipt](../data/pit_sidecar/m0_720_eight/2026-12-23/settle-022246725597/RECEIPT.json), 02:22:48 UTC, blob 35be2f724047be83a1a2b89b541ed517fe8e8a0d; [forecast](../data/pit_sidecar/m0_720_eight/2026-12-23/forecast-025402007175/RECEIPT.json), 02:54:05 UTC, blob e64437c42e8a444cd66cd681e2b0f66fd81b40a1 | 503 poświadczone frozen / 489 settled / 14 pending, 0 nowych prognoz i 0 nowych rozliczeń w tych cyklach. Model M0_ELO_POISSON_RESEARCH_720TRAIN_V1, params SHA 55310f0e1dd3842e6d876069ef21b1380901b3a6cc6884cf6ec6ea351a5812d1; nie zmienia starej księgi 3 lig | VERIFIED odczyt receipt, nie nowy audyt host |
| M0 3 ligi (ESP ITA GER) | [postmatch receipt](../data/pit_sidecar/m0_postmatch/2026-12-23/run-025802259801/M0_POSTMATCH_AND_CALIBRATION_REVIEW.json), 02:58:04 UTC, blob 9ffce6fec239f6aa7561cddeea4723aca0a61353 | 198 rozliczonych, 0 pending, 0 nowych w cyklu, 198 scored; 198 dopasowanych istniejących hashy prognoz, ale brak niezależnego czasu pierwszej publikacji | P1_02 BLOCKED_UNTIL_INDEPENDENT_PUBLICATION_PROOF; nie wliczać do FIT100/holdout M0-720 |
| P0/A8/A9 | ostatni odczyt właściciela 22.12 23:33 CET, rejestr | 748 wierszy rynku / 676 settled / 72 pending, worker active, continuity insufficient observation | STALE dla bieżącej kontroli, potrzebny nowy odczyt 23.12 |
| R13 shadow | ostatni odczyt właściciela 22.12, rejestr | 26 wierszy rynku / 12 distinct meczów, settled 7, pending 19; 8 distinct mature missing | STALE, potrzebny nowy odczyt; nie sumować z P0 lub M0 |
| A7 RETRO | T04 23.12 11:26 CET | 7329 historycznych meczów EXACT_REUSE, +75 unikatowych DB_ONLY w snapshot | audyt źródła, nie prognozy forward ani settlement |

### M0-720: jawne przyczyny 14 nierozliczonych

- KICKOFF_CHANGED_REVIEW_REQUIRED: 4 (FRA 2, POL 1, NED 1; różnice czasu 105, 20, 30, 80640 min; wymagana weryfikacja ręczna, żaden automatyczny settlement).
- RESULT_MATURITY_3H_NOT_REACHED: 9.
- RESULT_NOT_FINISHED: 1.
- Dawna kwarantanna TUR nie występuje jako przyczyna w tym receipt; nie dowodzi to formalnego historycznego zamknięcia każdej sprawy.

### Warunki dalszej pracy (T05/T06 wstępnie, bez zamknięcia)

M0-720: 489 eligible settled unique, calibrator exists T=.7, holdout_review_exists=true, 342 post-fit newly-created settled verified; 50_future_after_fit_verified=false (flaga tego receipt, nie zakładać formalnego PASS). GATE16 PENDING, żadnego nowego fitu. Pooled descriptive scores Brier .596602, LL .999714, top1 52.56%, ECE .076373 (10 bins); nie utożsamiać pooled z niezależnym strict post-review. Gate17: 307 exact common 3-engine fixtures, 7 ISO week blocks, wszystkie CI null / INSUFFICIENT_INDEPENDENT_WEEKS; 0 full-five common, brak frozen xG/ensemble, brak formalnego gate16, PENDING_STEP16_AND_FULL_FAIR_BENCHMARK. Opisowe wspólne 307: CatBoost no-xG top1 55.70%, Brier .585779, LL .987040; Elo 53.09%, .593055, .992841; M0 53.09%, .596778, 1.000081. Bez wyboru zwycięzcy i zmiany produkcyjnej. 7<8 niezależnych tygodni w istniejącym kryterium; potrzebny naturalny przyrost, nie wymuszać ponawiania workflow.

### Odbiór telefonu — druga sesja UserLAnd

Użyć dokładnie dotychczasowych diagnostyk P0 i R13; obie pętle pozostawić uruchomione. Nie wykonywać nowego cyklu, nie resetować sesji ani lock.

```bash
(
cd "$HOME/KB3/code/settlement-p0" || exit 1
PYTHONDONTWRITEBYTECODE=1 "$HOME/KB3/venv/bin/python" \
  -m scripts.kb3_p2_native_owner_cycle \
  --config "$HOME/KB3/private/A89_P0_CONFIG.json" \
  --diagnose
)
(
set -o pipefail
private="$HOME/KB3/private"
ref="18ca93a830d8c5bee6511cdd9acbd3e14ce122a1"
cd "$private/r13-shadow-v1/cycle-code" || exit 1
git -C "$HOME/kb3-r11d" show "$ref:scripts/kb3_r13_step01_diagnose.py" |
  PYTHONDONTWRITEBYTECODE=1 "$private/laliga-venv-128/bin/python" -
)
```

Jeżeli `R13_DIAG_CYCLE_BUSY_RETRY_LATER`, poczekać do naturalnego zakończenia aktywnego cyklu, nie wysyłać Ctrl+C do pętli. T03 nadal czeka na lokalny odczyt; sam sukces T04 ani odczyt M0 nie zamyka GATE16/17, formalny 15/29 bez zmian.

## Odbiór właściciela 23.12.2026 11:47 CET — częściowy

- P0 `--diagnose`, status COMPLETE as-of 10:21:19 UTC; worker active IDLE heartbeat 10:41:26 UTC, synchronization_error=null, archive_only=false. Publikacja enabled, published_for_current_utc_day=true, last_published_day=2026-12-23, last_published_at_utc=07:35:19.466498Z. Frozen 748, settled 676, pending 72; 64 FINISHED_STATS_UNAVAILABLE, 4 FINISH_NOT_CONFIRMED, 4 FUTURE_FIXTURE. Markets aged 24h=64, 48h=56, 72h=0; matches aged 24h=16, 48h=14, 72h=0 (według liczników diagnostyki, nie sumować progów). Source artifact 17555504704, host 22.12 14:33:30 UTC, brak świeższego źródła w odczycie. Continuity complete_cycles=1, observed_seconds=0, last_complete/since 23.12 10:21:19.411242Z, INSUFFICIENT_OBSERVATION. Nie mylić pojedynczego COMPLETE z odbiorem ciągłości. P0 aktualny odczyt PASS w zakresie ledger/queue, ciągłość WAITING; nie restartować.
- R13 diagnostyka rozpoczęta 23.12 10:41:39.084058 UTC, `R13_LOOP_PROCESSES 1`, `R13_FROZEN_VERIFIED 26 MATCHES 12`, `R13_MATURE_MATCHES 12`, 18 zweryfikowanych archiwów, najnowszy artifact 17555504704, host 22.12 14:33:30 UTC, wiek 20.14h. Zrzut kończy się przed statusami rozliczeń i markerem R13_STEP01_DIAGNOSTIC_READY; nie potwierdzać aktualnej liczby settled z tego niepełnego wyjścia. Ostatni rzeczywisty pełny odczyt 22.12: 7 settled/19 pending. Oczekiwanie na końcówkę aktualnego odczytu, bez następnego uruchomienia i bez Ctrl+C do działającej pętli.
- GitHub read-only: obydwa workflow active (Step17 ID 401150822, Watchdog ID 443069774); lista ostatnich 30 runów schedule zawiera ostatni Step17 [51083292626](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51083292626) 22.12 14:32:20 UTC SUCCESS, Watchdog [51101039654](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51101039654) 22.12 15:50:26 UTC SUCCESS. Najnowszy widoczny scheduled run jakiegokolwiek workflow 23.12 09:51:24 UTC; w sprawdzonej liście brak nowych planowych Step17/Watchdog 23.12. Nie jest dowodem błędu harmonogramu ani wyczerpania limitu; nie ponawiać Step17/Recovery/Watchdog.
- Status T03 nadal PARTIAL_WAITING_R13_FINAL_OUTPUT. Odczyty M0 odrębne (503/489/14 i 198/0), P0 obecnie potwierdzony, R13 końcówka jeszcze potrzebna. Formalne bramki GATE16/17 i kryterium ciągłości P0 bez zmian; zero nowych provider calls, workflow dispatch i zmian produkcji.

## Odbiór końcowy 23.12.2026 11:53 CET

Zrzut właściciela kończy **ten sam** odczyt R13 rozpoczęty 10:41:39.084058 UTC, nie nowy cykl. P0 identyczny z odczytem 11:47 CET (748/676/72, publikacja 23.12 07:35:19.466498Z, worker active IDLE, ciągłość INSUFFICIENT_OBSERVATION). R13: 1 proces; 26 zweryfikowanych wierszy / 12 dojrzałych meczów; pierwsza maturity 20.12 16:00 UTC; 18 archiwów; artifact 17555504704 host 22.12 14:33:30 UTC, wiek 20.14 h; SETTLED=7, MISSING_RESULT_IN_CACHE=19, DISTINCT_MATURE_MISSING=8, STORED_SETTLEMENT_ROWS=7; R13_STEP01_DIAGNOSTIC_READY READ_ONLY NO_PROVIDER_CALLS NO_METRICS. Rozliczenia rzeczywiste zachowane, brak przyrostu wobec 22.12. Nie sumować zapisów rynków z liczbą meczów ani czterech ksiąg. Obie pętle pozostawić uruchomione. Brak nowych Step17/Watchdog w zweryfikowanej liście schedule nie dowodzi awarii ani braku budżetu.

**T03_LEDGER_RECONCILIATION_COMPLETE_READ_ONLY** — wszystkie cztery oddzielne księgi odebrane na podstawie receiptów i zrzutów lokalnych. Nie jest to zaliczenie ciągłości P0, zakończenie zaległości, formalny GATE16/17 ani promocja. Następny T05: wykorzystać istniejący raport post-FIT (nie trenować ponownie). Zero nowych zapytań sport API, dispatch i zmian modeli.
