# T06 / Step17 — decyzja właściciela o siedmiu tygodniach ISO (23.12.2026)

**Obowiązująca decyzja:** właściciel polecił zmienić minimum formalnego porównania Step17 z 8 do 7 niezależnych bloków ISO-week. Dotyczy wyłącznie warunku tygodni dla Step17, nie odrębnych protokołów R13/count, okien FIT/HOLDOUT, progów 90 min, GATE16 lub niezależności TEST. Decyzja podjęta po zaobserwowaniu 307 wspólnych meczów / 7 tygodni; ujawnić to przy interpretacji, nie przedstawiać nowego progu jako prerejestrowanego przed tą próbą. 7 klastrów i nierówne liczebności ograniczają precyzję; kolejny tydzień nadal wzmacnia dowód, nie jest już obowiązkowym minimum.

## Zmiana i weryfikacja
- `src/kb3_step17_engine_comparison.py`: MIN_BLOCKS=7; LEGACY_MIN_BLOCKS=8 wyłącznie do odtworzenia dawnych receiptów; allowlist polityk 7 i 8, 6 nadal blokowane. Bootstrap: 1200 replikatów, seed 20261029, losowanie całych tygodni, nie pojedynczych meczów. Nowy receipt jawnie zapisuje minimum.
- `src/kb3_step17_challenger_provenance.py`, `scripts/kb3_review_postfit_readonly.py`: dawny receipt bez oznaczenia polityki weryfikowany dokładnie ze starym minimum 8; dopiero potem ponowne liczenie z minimum 7 na identycznym input SHA, bez przepisywania źródłowych receiptów. Odmowa przy dryfie lub nieznanym progu.
- `src/kb3_step16_17_offline_controls.py`: wspólny próg zamiast osobnego hardcode 8.
- 18/18 lokalnych testów offline PASS, w tym 6/7 tygodni, legacy 8, identyczny SHA, brak automatycznego Championa; `KB3_HOLDOUT_READONLY_SELFTEST_PASS` (w tym odrzucenie fałszywego CI i weryfikacja starej polityki). Nie uruchomiono pełnego CI ani żadnego workflow; zmiana zapisana z instrukcją skip ci zgodnie z ograniczeniem bez dodatkowych workflow.

## Rzeczywisty audyt odczytowy (T06)
- Istniejący zaplanowany [run 51227123509](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/51227123509), artefakt 17618653086 (ZIP SHA256 f16428920fa33f4fe2ae188e848929978029ae02f944160daa2b63967e46bc01), niezależnie przeliczony i zgodny.
- [Receipt 23.12 02:22:48 UTC](../data/pit_sidecar/m0_720_eight/2026-12-23/settle-022246725597/RECEIPT.json), blob 35be2f724047be83a1a2b89b541ed517fe8e8a0d; SQLite z ZIP SHA256 7f88ede26c2fb4c64c025b8f0c0981fe7aa843332bd1c0ac822f0b1a8472b8da, zgodny z raportem T05. Otwarty mode=ro&immutable=1, query_only=ON. Bez nowych danych i zapisów w ledgerze.
- input SHA256 0baecad28fd37c10f0c5aa9153280c5ab944d32a005d5a30482e56975e3aa4f9; 307 identycznych 1X2 EARLY host-attested, 7 bloków. Stary receipt zweryfikowany przy minimum 8 i tych samych metrykach. Po zmianie wszystkie 9 CI rzeczywiście wyliczone: valid_paired_ci_evidence=true. Bloki: 2026-W45=74, 2026-W47=69, 2026-W48=24, 2026-W49=54, 2026-W50=23, 2026-W51=61, 2026-W52=2.

| Silnik | N | Brier sum3 | Log Loss | Top1 accuracy | Top1 ECE 5 bins |
|---|---:|---:|---:|---:|---:|
| CATBOOST_NO_XG | 307 | 0.58577933 | 0.98704029 | 0.55700326 | 0.05224903 |
| ELO_ONLY | 307 | 0.59305542 | 0.99284115 | 0.53094463 | 0.02254475 |
| M0_ELO_POISSON_720TRAIN | 307 | 0.59677799 | 1.00008142 | 0.53094463 | 0.08074603 |

### Przedziały 95% parowanych różnic (lewy minus prawy)
| Para | Metryka | Różnica | CI95 | Czy CI wyklucza 0 |
|---|---|---:|---|---|
| ELO_ONLY__vs__CATBOOST_NO_XG | brier_sum3 | 0.00727608 | [-0.00584184, 0.02892750] | NIE |
| ELO_ONLY__vs__CATBOOST_NO_XG | log_loss | 0.00580085 | [-0.01624003, 0.03717147] | NIE |
| ELO_ONLY__vs__CATBOOST_NO_XG | top1_accuracy | -0.02605863 | [-0.04868914, 0.00454545] | NIE |
| ELO_ONLY__vs__M0_ELO_POISSON_720TRAIN | brier_sum3 | -0.00372258 | [-0.00968772, 0.00459422] | NIE |
| ELO_ONLY__vs__M0_ELO_POISSON_720TRAIN | log_loss | -0.00724028 | [-0.01834691, 0.00781242] | NIE |
| ELO_ONLY__vs__M0_ELO_POISSON_720TRAIN | top1_accuracy | 0.00000000 | [-0.01144165, 0.02024291] | NIE |
| M0_ELO_POISSON_720TRAIN__vs__CATBOOST_NO_XG | brier_sum3 | 0.01099866 | [-0.00873683, 0.03474111] | NIE |
| M0_ELO_POISSON_720TRAIN__vs__CATBOOST_NO_XG | log_loss | 0.01304113 | [-0.01857020, 0.04904000] | NIE |
| M0_ELO_POISSON_720TRAIN__vs__CATBOOST_NO_XG | top1_accuracy | -0.02605863 | [-0.05284553, -0.00425532] | TAK (nominalnie) |

Wniosek: CatBoost ma najlepsze opisowe Brier/LL/top1, Elo najlepszy ECE (inna interpretacja niż raw accuracy). Wszystkie CI95 dla Brier i LL obejmują zero; M0 vs CatBoost top1 nominalnie wyklucza zero, ale bez korekty wielokrotnych porównań, z decyzją o progu po obserwacji danych, małą liczbą bloków i nierówną liczebnością (W52 tylko 2). Nie deklarować potwierdzonego zwycięzcy ani przewagi rynkowej. Nie wykonywać nowego fitu.

**T06: warunek 7 tygodni i rzeczywiste CI95 trzech silników spełniony.** Minimum 100 exact common jest spełnione, full-five=0, GATE16=PENDING, GATE17=PENDING_STEP16_AND_FULL_FAIR_BENCHMARK, produkcja bez zmian, formalny plan 15/29 bez zmian. Nie ingerowano w obie pętle lokalne, nie wykonano dodatkowych sport API, workflow dispatch ani odczytu ENG TEST.
