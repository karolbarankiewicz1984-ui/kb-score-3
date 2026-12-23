# T03 — rozdzielenie ksiąg, świeży odczyt 23.12.2026

**T03_PARTIAL_WAITING_LOCAL_P0_R13.** T04 zakończony jako odczytowy audyt, [odbiór](KB3_T04_A7_LOCAL_RECEIPT_DELTA_2026-12-23.md), nie awans modelu. Następny krok wg backlogu: uzgodnić tożsamość ksiąg, nie sumować ich. Dane poniżej to najnowsze opublikowane publiczne receipty widoczne w katalogach GitHub przy odczycie 23.12, nie live z telefonu. Bez ponawiania workflow, dostępu do klucza, sport API, treningu czy TEST.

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
