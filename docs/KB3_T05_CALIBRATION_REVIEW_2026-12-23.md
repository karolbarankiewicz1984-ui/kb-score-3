# T05 — M0-720: odczyt niezależnych prognoz po pierwszym HOLDOUT50, 23.12.2026

**T05_REVIEW_COMPLETE_READ_ONLY_NO_PROMOTION.** Odbiór istniejącego zaplanowanego raportu, nie nowy fit ani powtórzenie workflow. T03 odbiór odczytowy zakończony; ciągłość P0, braki R13 i formalne bramki osobno.

## Dowody
- [Run 51239808930](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51239808930), schedule 03:40:22 UTC, SUCCESS; job 158273219461, regresja KB3_HOLDOUT_READONLY_SELFTEST_PASS; audyt 03:40:52 UTC; head 57488e5026aa4138d7569a20fdbe673548efc943.
- Artefakt KB3_HOLDOUT50_WEEKLY_RESEARCH ID 17623247639, ZIP 28664 bytes, pobrany przez GitHub connector, SHA-256 niezależnie przeliczony i zgodny z metadanymi: 323ad139461f515524c965a34c32d3c38ec441039a5ac1a540c94b296a749210. Odczyt KB3_HOLDOUT50_WEEKLY.json. Nie zapisano surowego archiwum do repo.
- Snapshot rozliczeń 23.12 02:22:48.199790 UTC; 503 host proof rows, STORED_ATTESTATION_HASH_SCOPE_AND_CLOCK; receipt blob 35be2f724047be83a1a2b89b541ed517fe8e8a0d; sqlite blob 65a1a894080afd1cfd043c673a76488d319eeb40; ledger unchanged after settle.
- Calibrator SHA cb9f836130bd08241f9aa41c06438278d72320df0e6be55ea8eb570c77fee6c2; holdout review SHA 1848541813f14d0c8bf1064d61c37f3d01ae9af6c7cf0b6402e39a4c11544e55. FIT100 T=0.7. Pierwszy review 23.11 02:47:33.184434 UTC. Oryginalny HOLDOUT50 leakage_checks PASS, report_saved_immutably=true. 342 po FIT = 50 pierwotnych + 292 pozostałych (68 do czasu pierwszego review + 224 strictly new po review); nie sumować z całym M0 n=489. Strict scope STRICT_NEW_FORECASTS_CREATED_AFTER_FIRST_HOLDOUT_REVIEW, 224 unique matches. holdout50_reused_as_training=false, new_calibrator_trained=false, temperature_reused_without_refit=0.7.

## Wynik porównawczy (identyczne mecze; niższy Brier sum3, LL, top1 ECE lepiej)
| Próba | N | Brier raw | Brier T | LL raw | LL T | ECE raw | ECE T | Top1 obie wersje |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Pierwszy HOLDOUT50 | 50 | .566954 | .550816 | .955404 | .931633 | .171068 | .045293 | 58.00% |
| Strict new after review | 224 | .607183 | .603747 | 1.015213 | 1.011366 | .053076 | .037106 | 50.45% (113/224) |

Strict delta T-raw Brier -0.0034362275354552, LL -0.0038474769171464, top1 ECE -0.01597029835661763 (1.597 pkt proc). Poprawa opisowa niewielka dla Brier (~0.57%) i LL (~0.38%). Top1 bez zmian, T nie zmienia kolejności prawdopodobieństw. Nie jest to dowód statystycznej istotności ani zyskowności.

| Liga | N | Delta Brier (T-raw) | Delta LL (T-raw) |
|---|---:|---:|---:|
| BEL | 21 | +.012223 | +.021868 |
| ESP | 37 | -.014929 | -.019370 |
| FRA | 20 | +.004466 | +.003317 |
| GER | 29 | -.012437 | -.020914 |
| ITA | 34 | +.006831 | +.010682 |
| NED | 27 | -.003990 | -.006476 |
| POL | 23 | -.006009 | -.008529 |
| TUR | 33 | -.005727 | -.001708 |

Obie metryki poprawiają się w 5 z 8 lig, pogarszają w BEL/FRA/ITA. Próbki ligowe 20–37 nie uzasadniają osobnego FIT. Per ISO week: W48 N20 obie lepsze; W49 N67 obie gorsze; W50 N74 i W51 N61 obie lepsze; W52 N2 obie gorsze, bardzo mała próba. 3/5 obserwowanych bloków poprawa obu, nie zakładać niezależności per mecz. Pooled top1 ECE nie jest prostą średnią ECE lig. Pooled n489 top1 52.56%, Brier .596602, LL .999714; inny zakres, nie utożsamiać ze strict224.

## Decyzja i następne kroki
- Raport RESEARCH_CONTINUE_NO_PROMOTION, research_only=true, production_approved=false, protected_eng_test_read=false. GATE14/16 PENDING, GATE17 PENDING_STEP16_AND_FULL_FAIR_BENCHMARK. Formalne 15/29 bez zmian. Zachować T=0.7 i raw osobno, bez refitu/wyboru zwycięzcy i bez zmian modeli.
- T06 dotychczasowe dowody 307 common, 7 tygodni, formal CI95 not ready, CONDITIONAL_ACCEPTANCE tylko wstępna, minimum istniejącego formalnego CI 8 tygodni; full-five 0 w odczycie T03. Brak automatycznej promocji. Następnie odczyt T06 istniejących danych, w tym dokładna tożsamość wspólnej kohorty; nie powtarzać benchmarku, nie odblokowywać TEST ENG.
- Nie wykonywano dodatkowych zapytań do sport API, nie wywołano workflow ani treningu; tylko log i gotowy artefakt z zaplanowanego runu oraz dokumentacja.
