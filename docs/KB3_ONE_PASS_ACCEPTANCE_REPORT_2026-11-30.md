# Odbiór KB Score 3.0 P0–P4 · 30.11.2026

| Etap | Odbiór techniczny | Zależność od rzeczywistych danych |
| --- | --- | --- |
| P0 | DONE · odczyt spójnej migawki, kontrola późniejszych dopisań i audyt na danych | Następny naturalny HOLDOUT po wdrożeniu `NIEPOTWIERDZONY` |
| P1 | DONE · niezależne kohorty M0 i parowany benchmark | GATE16 i GATE17 `PENDING` |
| P2 | DONE · kontrakt, audyt offline, porównanie i osobny ledger | BLOCKED · odbiór semantyki 8 targetów, oryginalne zamrożenia i rozliczenia |
| P3 | DONE · osobny xG challenger i ensemble | BLOCKED · komplet last5, zatwierdzone piny i niezależne publikacje |
| P4 | DONE · pełna regresja, weryfikacja `main` i rejestr odbioru | GATE14 strict, prywatny magazyn i trzy shifted pozostają w kolejce dowodowej |

## P0 · spójność HOLDOUT50

Stary audyt na `73295d95040561ec2479c9b5a20f2a9376572f6d` zgłaszał `PENDING_DB_VS_RECEIPT_DRIFT`. Rewizja rozliczenia `2f5d8262f63a7ba512c40906b0f4823bd8330a56` miała dokładnie 60 oczekujących ID w bazie i w receipcie. W rewizji zgłaszającej błąd baza zawierała 76 oczekujących ID. Różnica zbiorów wyniosła 16 ID tylko po stronie nowszej SQLite i 0 tylko po stronie receiptu. Wszystkie 16 dopisał forecast `7c0ce755b1e7c6a0f70162a14192fc30810eefa8` po rozliczeniu. SHA-256 kanonicznej, posortowanej listy dopisanych identyfikatorów prognoz wynosi `307f1d47bdce532acea1a80b88d37c56e9bcb601802280992d4e4cf0e3513cfe`. Ten sam błąd potwierdził drugi naturalny audyt. [Run 46222636159, job 141220570594](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46222636159/job/141220570594) · [run 46353857406, job 141633265118](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46353857406/job/141633265118)

Nowy audyt przeszedł na obu rewizjach wejściowych. Audyt przy `main` `dcdc62ae71200c9f45dad37730c93e6426e79244` odczytał migawkę `49877ed28e91dc085edc95ee6b1e058c31e4fb9c` z 03:29:06.663783 UTC. Potwierdził 346 zapisanych dowodów hosta, 285 rozliczeń i 61 oczekujących. Sprawdził osobno 10 późniejszych rekordów na podstawie receiptu `3a855f7a5172e40e586355d91f80d68c4e0b5e65`. Kolejny host proof wymaga rzeczywistego rozliczenia. Różnica względem ostatniego commitu zmieniającego ledger wyniosła 824,336 s. Przed i po odczycie skróty plików źródłowych były identyczne. SHA-256 SQLite migawki `93f88a195bdeb93d65e5717e523e8847e5c1c61ea43535f474c4dc67487747c3`, SHA-256 settle receiptu `ef47bac9c17a92417e57152f0d3ff606305d7d57746d62b8c99c0452168685d8`. [Settle receipt](../data/pit_sidecar/m0_720_eight/2026-11-30/settle-032905190112/RECEIPT.json) · [forecast receipt](../data/pit_sidecar/m0_720_eight/2026-11-30/forecast-034245232104/RECEIPT.json)

## P1 · kohorty M0 i GATE17

Każda para poniżej zestawia raw z zamrożoną temperaturą 0,7 na tych samych meczach. Benchmark i diagnostyki per liga, ISO tydzień i przedział reliability są w artefakcie JSON. Granicą ścisłej kohorty jest `2026-11-23T02:47:33.184434Z`.

| Kohorta | Unikalne mecze | Brier sum3 raw → T | Log loss raw → T | ECE10 raw → T | Accuracy raw → T |
| --- | ---: | ---: | ---: | ---: | ---: |
| FIT, próba dopasowania | 100 | 0,573565 → 0,553685 | 0,965702 → 0,936989 | 0,157499 → 0,066956 | 57% → 57% |
| Zablokowany HOLDOUT | 50 | 0,566954 → 0,550816 | 0,955404 → 0,931633 | 0,171068 → 0,045293 | 58% → 58% |
| Wszystkie post-fit | 138 | 0,594583 → 0,587187 | 0,996148 → 0,985735 | 0,049734 → 0,047594 | 52,17% → 52,17% |
| Post-fit do granicy review, poza HOLDOUT | 68 | 0,632356 → 0,637788 | 1,052301 → 1,062754 | 0,056504 → 0,070464 | 45,59% → 45,59% |
| Strict post-review | 20 | 0,535226 → 0,506074 | 0,907091 → 0,859127 | 0,123007 → 0,126863 | 60% → 60% |

Ścisła kohorta pochodzi z `2026-W48`, po 3 mecze BEL i ESP, po 2 FRA, GER, ITA, NED i POL oraz 4 TUR. Liczności raw według pasm 30–40%, 40–50%, 50–60% i 60–70% wyniosły 2, 11, 6 i 1. `GATE16=PENDING` czeka na większą niezależną próbę. Osobny ledger legacy z 105 rozliczeniami obejmuje ESP, ITA i GER. [Legacy receipt](../data/pit_sidecar/m0_postmatch/2026-11-30/run-034504431459/M0_POSTMATCH_AND_CALIBRATION_REVIEW.json)

GATE17 porównał 167 identycznych meczów M0, Elo-only i CatBoost no-xG w tygodniach `2026-W45` (74), `2026-W47` (69) i `2026-W48` (24). Benchmark SHA-256 `d953c38e9f19373147ad9f9776aad29798bc7b2b392e3ccca1183eb4c5f272a4`. Brier sum3 i log loss odpowiednio 0,57119/0,96306, 0,56458/0,95249 i 0,56803/0,96395. Bootstrap parowany losuje całe ISO-tygodnie. Przy 3/8 blokach rzeczywiste CI95 pozostaje `null` i `GATE17=PENDING`. Test syntetyczny potwierdza obliczenie po uzyskaniu ośmiu bloków.

## P2 · kontrakt i rynki licznikowe

Audyt #190 odtworzył bajt w bajt agregat `77cc9d2e3a4b5cdeab8178cb370c4c3507a2d76ff2952824d486233c2817a1e3`. Potwierdził 210 szyfrogramów, 1434 sprawdzenia kartek, 86 konfliktów, 0 znaczników pierwszej publikacji i osiem `UNKNOWN`. Zmiany badawcze porównują Poissona i rozkład ujemny dwumianowy w chronologicznym podziale na identycznych meczach. Osobny SQLite wiąże definicję operatora, linię, stronę i 90 min z poświadczonym zamrożeniem, wynikiem i metrykami. Aktywacja wymaga zatwierdzonych definicji i oryginalnych dowodów operatora i dostawcy per rewizja. ROI wymaga poświadczonych rzeczywistych kursów. [Issue #190](https://github.com/karolbarankiewicz1984-ui/kb-score-3/issues/190) · [PR #194](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/194)

Lokalnie przeszło 51 testów P2, w tym 24 źródłowe, 18 prototypu oraz 9 istniejących pokrycia. GitHub CI wykonał 42 testy i audyt na head `b01fe31875dbcf4885355b45930dd8f657203931` i po merge do `main` `1cca6495958afd79903697c22afdd2da05da289d`. Sprawdzono zgodność plików z odebranym head. [PR run 46492876888, job 142109867146](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46492876888/job/142109867146) · [artefakt PR 15412748513](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46492876888/artifacts/15412748513) · [main run 46493101890, job 142110672285](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493101890/job/142110672285) · [artefakt main 15413296441](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493101890/artifacts/15413296441)

## P3 · xG i ensemble

Naturalny run V3-R potwierdził 4555 przykładów TRAIN, 0 nowych prognoz, 196 istniejących wierszy oczekujących na dowód per prognoza i 0 wywołań dostawcy. Poprzednia ablacja 1457/625 opisała zmianę accuracy o −0,8 p.p., Brier o −0,0010465 i log loss o −0,0012949. Audyt xG miał 132 zweryfikowane obserwacje i 0/17 przyszłych meczów z kompletem obu last5. Prototyp pozostaje `research-only` z aktywacją zablokowaną do czasu dostępności kompletnego, zatwierdzonego as-of last5, przypiętych danych TRAIN i niezależnie poświadczonych zamrożonych bazowych prognoz dla ensemble. [Run 46333762518, job 141569624885](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46333762518/job/141569624885) · [zapis V3-R](../data/v3r_shadow/reports/2026-11-30/run-46333762518.json) · [dotychczasowa ablacja](../data/audits/step17_xg5_ablation/STEP17_XG5_ABLATION_46336040548_1.json) · [receipt xG](../data/pit_sidecar/step17_native_xg_eight/2026-11-29/XG_READINESS_RECEIPT.json) · [protokół P3](KB3_P3_FORWARD_RESEARCH_PROTOCOL.md)

## CI i rewizje `main`

Pełna lokalna regresja na Pythonie 3.12 wykonała 250 testów oraz osobny HOLDOUT self-test. Odczyty wykonano z blokadą połączeń w procesie testów. Odbiór realnej migawki zweryfikowano oddzielnie. P2 jest w `main` od `1cca6495958afd79903697c22afdd2da05da289d`. P0, P1 i P3 są w `main` od `12af399f5072c9f86dbbd3188cd11cc981679eb1`. [PR #194](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/194) · [PR #198](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/198)

| Check GitHub Actions | Rewizja | Run / job | Wynik |
| --- | --- | --- | --- |
| HOLDOUT PR | `fdf77b87be130cc56fc40eede0392ca968e4002c` | [46493359636 / 142111570278](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493359636/job/142111570278) | 13 snapshot, 5 P1, 8 benchmark, 3 shifted, self-test i rzeczywisty audyt PASS · [artefakt 15413670616](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493359636/artifacts/15413670616) |
| Macierz PR 3.11 / 3.12 | `fdf77b87be130cc56fc40eede0392ca968e4002c` | 46493359613 / [142111570660](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493359613/job/142111570660), [142111569901](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493359613/job/142111569901) | 250 testów PASS na każdej wersji |
| Step16 PR | `ce3d0fd6311828bcabbe9c225f3350b923e156cf` · rewizja scalająca GitHub | [46493359530 / 142111569806](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493359530/job/142111569806) | 70 testów PASS, live pominięty |
| HOLDOUT `main` | `12af399f5072c9f86dbbd3188cd11cc981679eb1` | [46493638633 / 142112556846](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493638633/job/142112556846) | 29 testów jednostkowych, self-test i rzeczywisty audyt PASS · [artefakt 15411859821](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493638633/artifacts/15411859821) |
| Macierz `main` 3.11 / 3.12 | `12af399f5072c9f86dbbd3188cd11cc981679eb1` | 46493639524 / [142112562095](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493639524/job/142112562095), [142112564025](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493639524/job/142112564025) | 250 testów PASS na każdej wersji |
| Step16 `main` | `12af399f5072c9f86dbbd3188cd11cc981679eb1` | 46493638419 / [142112554603](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493638419/job/142112554603), [142113168229](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46493638419/job/142113168229) | 70 testów PASS, `CODE_PUSH_NEVER_STARTS_PROVIDER_REQUESTS` |

Pliki po obu scaleniach były zgodne z przetestowanym kodem. Zachowano 18 harmonogramowanych workflow i 23 wpisy cron. Zmieniono odczyt HOLDOUT oraz dodano dwa workflow offline. Historyczny, zagregowany raport P2 był jedynym plikiem dodanym w `data/` przez te PR. Zachowano naturalny równoległy zapis `c712f2eb`. W pracach odbiorczych wykonano 0 wywołań dostawcy. Chroniony ENG TEST pozostał poza zakresem odczytu. [Porównanie #194](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/194/files) · [porównanie #198](https://github.com/karolbarankiewicz1984-ui/kb-score-3/pull/198/files)

## Zmienione pliki

| PR | Pliki |
| --- | --- |
| #194 | `.github/workflows/kb3-p2-source-contract.yml`, `data/audits/KB3_P2_02_SOURCE_CONTRACT_AUDIT_2026-11-27.json`, `docs/KB3_P2_02_SOURCE_AUDIT_AND_NEXT_STEPS_2026-11-27.md`, `docs/ZMIANY.md`, `scripts/kb3_p2_source_audit.py`, `src/kb3_p2_count_ledger.py`, `src/kb3_p2_count_research.py`, `src/kb3_p2_source_contract.py`, `tests/test_kb3_p2_count_research.py`, `tests/test_kb3_p2_source_audit.py`, `tests/test_kb3_p2_source_contract.py` |
| #198 | `.github/workflows/kb3-holdout50-weekly-research.yml`, `.github/workflows/kb3-one-pass-offline.yml`, `docs/KB3_P3_FORWARD_RESEARCH_PROTOCOL.md`, `scripts/kb3_review_postfit_readonly.py`, `scripts/kb3_review_shifted_kickoff_source.py`, `scripts/kb3_settle_snapshot.py`, `src/kb3_step17_challenger_provenance.py`, `src/kb3_xg_forward_research.py`, `tests/test_kb3_review_postfit_readonly.py`, `tests/test_kb3_review_shifted_kickoff_source.py`, `tests/test_kb3_settle_snapshot.py`, `tests/test_kb3_xg_forward_research.py`, `tests/test_step17_challenger_provenance.py` |
| Dokumentacja odbioru | `docs/KB3_ACTIVE_STATUS_AND_NEXT_ACTIONS_2026-11-24.md`, `docs/KB3_ONE_PASS_ACCEPTANCE_REPORT_2026-11-30.md`, `docs/ZMIANY.md` |

## Najnowsze autentyczne runy bazowe

| Cykl | Run / job | Checkout → zapis | Artefakt |
| --- | --- | --- | --- |
| M0 settle, harmonogram | [46347170051 / 141612459271](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46347170051/job/141612459271) | `ebcd876c` → `49877ed2` | `15344252910` |
| Watchdog, harmonogram | [46348584981 / 141616613541](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46348584981/job/141616613541) | `49877ed2` → dispatch zaakceptowany przez GitHub | — |
| M0 forecast, dispatch watchdog | [46348622944 / 141616971430](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46348622944/job/141616971430) | `49877ed2` → `3a855f7a` | `15345093986` |
| Legacy settle, harmonogram | [46348946180 / 141617855813](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46348946180/job/141617855813) | `3a855f7a` → `c2c8ea09` | `15345502211` |
| V3-R, harmonogram | [46333762518 / 141569624885](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46333762518/job/141569624885) | `aa996e66` → `fbd2e46f` | `15338797924` |
| Legacy kolektor, harmonogram podczas odbioru | [46492273034 / 142107718527](https://github.com/karolbarankiewicz1984-ui/kb-score-3/actions/runs/46492273034/job/142107718527) | zapis `c712f2eb`, zachowany przy merge #194 | — |

## Odtworzenie offline

W pełnym klonie repozytorium na `main` uruchomić poniższe polecenia przy użyciu Pythona 3.12. Każde uruchomienie tworzy nowy katalog raportu.

```bash
git fetch origin main
python -m pip install -r config/step16_ci_requirements.txt
audit_dir=$(mktemp -d)
python scripts/kb3_review_postfit_readonly.py --self-test
python scripts/kb3_review_postfit_readonly.py \
  --main-revision dcdc62ae71200c9f45dad37730c93e6426e79244 \
  --output "$audit_dir/holdout.json"
python -m unittest discover -s tests -p 'test_kb3_settle_snapshot.py' -v
python -m unittest discover -s tests -p 'test_kb3_review_postfit_readonly.py' -v
python -m unittest discover -s tests -p 'test_kb3_xg_forward_research.py' -v
python -m unittest discover -s tests -p 'test_kb3_p2_source_*.py' -v
python -m unittest discover -s tests -p 'test_kb3_p2_count_research.py' -v
python -m scripts.kb3_p2_source_audit --out "$audit_dir/p2.json"
```

Do odtworzenia dwóch incydentów użyć tego samego polecenia audytu z `--main-revision` równym `73295d95040561ec2479c9b5a20f2a9376572f6d` lub `36bdf540adbd8f074bf83cce12447ec59707b935` i nową ścieżką wyjściową. Lista pokrewnych testów jest w workflow pełnej regresji. [Workflow](../.github/workflows/kb3-one-pass-offline.yml)

## Decyzje wymagające danych lub uprawnień

- Dla `m_1ronn6`, `m_264TKg` i `m_4dpQ5H` zweryfikowano oryginalne zamrożone tożsamości natywne oraz powiązanie ze źródłami na poziomie manifestów/szyfrogramów. Do rozliczenia potrzebne jest lokalne dopasowanie obu nazwanych stron do oficjalnego wyniku po 90 min. `KICKOFF_CHANGED_REVIEW_REQUIRED` pozostaje. [Dowód publiczny](../data/audits/KB3_SHIFTED_KICKOFF_EXTERNAL_CROSSCHECK_2026-11-24.json)
- Prywatny magazyn wymaga potwierdzenia konfiguracji i praw dostawcy. GATE14 strict oczekuje dowodu prawdziwej pierwszej publikacji. GATE17 oczekuje pięciu dalszych tygodni z identycznymi poświadczonymi meczami.
